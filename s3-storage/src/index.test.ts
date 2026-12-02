//
// Unit tests for the "s3-storage" microservice, modelled on
// video-streaming/src/index.test.js.
//
// The S3 client is replaced with an in-process fake, so the suite runs without
// network access, AWS credentials or a live bucket.
//
import { test, before, after, beforeEach } from "node:test";
import assert from "node:assert";
import { Readable } from "node:stream";
import { spawn, spawnSync } from "node:child_process";
import { join } from "node:path";
import type { GetObjectCommand, GetObjectCommandOutput } from "@aws-sdk/client-s3";

const { startMicroservice } = require("./index");

const existingKey = "my-video-1.mp4";
const body = Buffer.from("FAKE-VIDEO-BYTES");
let sentCommands: GetObjectCommand[] = [];
let microservice: { port: number; close: () => Promise<void> } | undefined;
let baseUrl = "";
let nextObject: Partial<GetObjectCommandOutput> | null = null;
let nextError: (Error & { $metadata?: { httpStatusCode?: number } }) | null = null;

const s3 = {
    async send(command: GetObjectCommand): Promise<GetObjectCommandOutput> {
        sentCommands.push(command);
        if (nextError) {
            const err = nextError;
            nextError = null;
            throw err;
        }
        const defaultObject = {
            Body: Readable.from([body]) as unknown as GetObjectCommandOutput["Body"],
            ContentLength: body.length,
            ContentType: "video/mp4",
            AcceptRanges: "bytes",
            $metadata: { httpStatusCode: 200 },
        };
        if (nextObject) {
            return { ...defaultObject, ...nextObject } as GetObjectCommandOutput;
        }
        if (command.input.Key === existingKey) {
            return defaultObject;
        }
        const err = new Error("NoSuchKey") as Error & { $metadata?: { httpStatusCode?: number } };
        err.name = "NoSuchKey";
        err.$metadata = { httpStatusCode: 404 };
        throw err;
    },
};

before(async () => {
    microservice = await startMicroservice({
        s3,
        bucket: "test-bucket",
        keyPrefix: "",
        host: "127.0.0.1",
        port: 0,
    });
    baseUrl = `http://127.0.0.1:${microservice!.port}`;
});

after(async () => {
    await microservice?.close();
});

beforeEach(() => {
    sentCommands = [];
    nextObject = null;
    nextError = null;
});

//
// Tests go here.
//

test("/video streams an existing S3 object with status 200 and body bytes", async () => {
    const response = await fetch(`${baseUrl}/video?path=${existingKey}`);

    assert.equal(response.status, 200);
    assert.equal(await response.text(), "FAKE-VIDEO-BYTES");
    assert.equal(sentCommands.length, 1);
    assert.equal(sentCommands[0].input.Bucket, "test-bucket");
    assert.equal(sentCommands[0].input.Key, existingKey);
});

test("/video returns the existing 404 response when the S3 object is missing", async () => {
    const response = await fetch(`${baseUrl}/video?path=missing.mp4`);

    assert.equal(response.status, 404);
    assert.equal(await response.text(), "Not Found");
    assert.equal(sentCommands[0].input.Key, "missing.mp4");
});

test("/video returns the existing 404 response when no path is supplied", async () => {
    const response = await fetch(`${baseUrl}/video`);

    assert.equal(response.status, 404);
    assert.equal(await response.text(), "Not Found");
    assert.equal(sentCommands[0].input.Key, "undefined");
});

test("/video forwards the Range header to the S3 GetObjectCommand", async () => {
    const response = await fetch(`${baseUrl}/video?path=${existingKey}`, { headers: { Range: "bytes=0-3" } });

    assert.equal(response.status, 200);
    assert.equal(sentCommands.length, 1);
    assert.equal(sentCommands[0].input.Range, "bytes=0-3");
});

test("/video copies S3 metadata into response headers", async () => {
    nextObject = { ContentRange: "bytes 0-3/10", $metadata: { httpStatusCode: 206 } };

    const response = await fetch(`${baseUrl}/video?path=${existingKey}`);

    assert.equal(response.status, 206);
    assert.equal(response.headers.get("content-length"), String(body.length));
    assert.equal(response.headers.get("content-type"), "video/mp4");
    assert.equal(response.headers.get("accept-ranges"), "bytes");
    assert.equal(response.headers.get("content-range"), "bytes 0-3/10");
});

test("/video applies default headers and status 200 when optional S3 fields are absent", async () => {
    nextObject = { ContentType: undefined, AcceptRanges: undefined, ContentRange: undefined, $metadata: {} };

    const response = await fetch(`${baseUrl}/video?path=${existingKey}`);

    assert.equal(response.status, 200);
    assert.equal(response.headers.get("content-type"), "video/mp4");
    assert.equal(response.headers.get("accept-ranges"), "bytes");
    assert.equal(response.headers.get("content-range"), null);
});

test("/video prefixes the S3 key with keyPrefix", async () => {
    nextObject = {};
    const prefixed = await startMicroservice({ s3, bucket: "test-bucket", keyPrefix: "videos/", host: "127.0.0.1", port: 0 });
    try {
        const response = await fetch(`http://127.0.0.1:${prefixed.port}/video?path=${existingKey}`);

        assert.equal(response.status, 200);
        assert.equal(sentCommands[0].input.Key, `videos/${existingKey}`);
    } finally {
        await prefixed.close();
    }
});

test("/video treats an S3 error with $metadata.httpStatusCode 404 as Not Found", async () => {
    nextError = Object.assign(new Error("Other"), { name: "Other", $metadata: { httpStatusCode: 404 } });

    const response = await fetch(`${baseUrl}/video?path=missing.mp4`);

    assert.equal(response.status, 404);
    assert.equal(await response.text(), "Not Found");
    assert.equal(sentCommands.length, 1);
    assert.equal(sentCommands[0].input.Key, "missing.mp4");
});

test("/video logs and returns 500 for non-404 S3 errors", async () => {
    nextError = Object.assign(new Error("Boom"), { name: "Boom", $metadata: { httpStatusCode: 500 } });
    const originalConsoleError = console.error;
    let errorCalls = 0;
    console.error = () => { errorCalls += 1; };
    try {
        const response = await fetch(`${baseUrl}/video?path=missing.mp4`);

        assert.equal(response.status, 500);
        assert.equal(errorCalls, 2);
    } finally {
        console.error = originalConsoleError;
    }
});

test("standalone entry throws the existing missing-environment errors", () => {
    const entry = join(__dirname, "index.js");
    const baseEnv = { ...process.env, PORT: "0", AWS_REGION: "us-east-1", S3_BUCKET: "test-bucket" };
    const cases: Array<[string, string]> = [
        ["PORT", "Please specify the port number for the HTTP server with the environment variable PORT."],
        ["AWS_REGION", "Please specify the AWS region of the S3 bucket in environment variable AWS_REGION."],
        ["S3_BUCKET", "Please specify the S3 bucket name in environment variable S3_BUCKET."],
    ];
    for (const [key, message] of cases) {
        const env: NodeJS.ProcessEnv = { ...baseEnv };
        delete env[key];
        const result = spawnSync(process.execPath, [entry], { env, encoding: "utf8" });
        assert.notEqual(result.status, 0);
        assert.ok(result.stderr.includes(message), `stderr should mention ${key}: ${result.stderr}`);
    }
});

test("standalone entry starts with the configured environment", async () => {
    const entry = join(__dirname, "index.js");
    const child = spawn(process.execPath, [entry], {
        env: { ...process.env, PORT: "0", AWS_REGION: "test-region", S3_BUCKET: "test-bucket", S3_KEY_PREFIX: "videos/" },
        stdio: ["ignore", "pipe", "pipe"],
    });
    try {
        let output = "";
        child.stdout!.setEncoding("utf8");
        await new Promise<void>((resolve, reject) => {
            const timer = setTimeout(() => reject(new Error("timed out; output: " + output)), 5000);
            child.stdout!.on("data", (chunk) => {
                output += chunk;
                if (output.includes("Microservice online")) {
                    clearTimeout(timer);
                    resolve();
                }
            });
            child.on("error", (err) => { clearTimeout(timer); reject(err); });
        });
        assert.ok(/Serving videos from S3 bucket test-bucket in region test-region\./.test(output), output);
    } finally {
        if (child.exitCode === null) {
            child.kill("SIGTERM");
            await new Promise<void>((resolve) => child.once("exit", () => resolve()));
        }
    }
});
