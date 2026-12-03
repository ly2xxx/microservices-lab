//
// Unit tests for the "s3-storage" microservice, modelled on
// video-streaming/src/index.test.js.
//
// The S3 client is replaced with an in-process fake, so the suite runs without
// network access, AWS credentials or a live bucket.
//
import { test, before, after, beforeEach } from "node:test";
import assert from "node:assert";
import { Readable, PassThrough } from "node:stream";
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

//
// Circuit breaker tests: each starts a second server with its own fake S3 and
// a breaker whose clock is injected, so nothing waits for real time.
//

const { CircuitBreaker } = require("./circuit-breaker");

type FakeS3 = {
    sent: GetObjectCommand[];
    next: () => Promise<GetObjectCommandOutput>;
    send(command: GetObjectCommand): Promise<GetObjectCommandOutput>;
};

function makeFakeS3(): FakeS3 {
    const fake: FakeS3 = {
        sent: [],
        next: async () => { throw timeoutError(); },
        async send(command: GetObjectCommand) {
            fake.sent.push(command);
            return fake.next();
        },
    };
    return fake;
}

function timeoutError(): Error {
    return Object.assign(new Error("timeout"), { name: "TimeoutError" });
}

function videoObject(stream: NodeJS.ReadableStream, length: number): GetObjectCommandOutput {
    return {
        Body: stream,
        ContentLength: length,
        ContentType: "video/mp4",
        AcceptRanges: "bytes",
        $metadata: { httpStatusCode: 200 },
    } as unknown as GetObjectCommandOutput;
}

//
// Runs fn with console.log/console.error captured (and silenced).
//
async function captureConsole<T>(fn: () => Promise<T>): Promise<{ result: T; logs: string[]; errors: unknown[][] }> {
    const originalLog = console.log;
    const originalError = console.error;
    const logs: string[] = [];
    const errors: unknown[][] = [];
    console.log = (...args: unknown[]) => { logs.push(args.join(" ")); };
    console.error = (...args: unknown[]) => { errors.push(args); };
    try {
        const result = await fn();
        return { result, logs, errors };
    } finally {
        console.log = originalLog;
        console.error = originalError;
    }
}

async function openBreakerWithTimeouts(url: string, fake: FakeS3): Promise<void> {
    fake.next = async () => { throw timeoutError(); };
    await captureConsole(async () => {
        for (let i = 0; i < 5; i += 1) {
            const response = await fetch(`${url}/video?path=open.mp4`);
            assert.equal(response.status, 500);
            await response.arrayBuffer();
        }
    });
}

test("OPEN breaker rejects /video without calling S3 and health mirrors the open status", async () => {
    let clockNow = 0;
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: () => clockNow });
    const fake = makeFakeS3();
    const server = await startMicroservice({ s3: fake, bucket: "bucket", breaker });
    const url = `http://127.0.0.1:${server.port}`;
    try {
        await openBreakerWithTimeouts(url, fake);
        assert.equal(breaker.status().state, "OPEN");
        assert.equal(breaker.status().consecutiveFailures, 5);
        assert.equal(fake.sent.length, 5);

        const { result: response, logs } = await captureConsole(async () => {
            const res = await fetch(`${url}/video?path=open.mp4`);
            await res.arrayBuffer();
            return res;
        });
        assert.equal(response.status, 503);
        assert.equal(response.headers.get("retry-after"), "15");
        assert.equal(fake.sent.length, 5);
        assert.ok(logs.includes("Circuit breaker is OPEN: not calling S3 for open.mp4."), logs.join("\n"));

        const health = await fetch(`${url}/health/circuit`);
        assert.equal(health.status, 200);
        assert.deepStrictEqual(JSON.parse(await health.text()), breaker.status());
    } finally {
        await server.close();
    }
});

test("HALF_OPEN recovery after 15 s closes the breaker and health mirrors it", async () => {
    let clockNow = 0;
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: () => clockNow });
    const fake = makeFakeS3();
    const server = await startMicroservice({ s3: fake, bucket: "bucket", breaker });
    const url = `http://127.0.0.1:${server.port}`;
    try {
        await openBreakerWithTimeouts(url, fake);
        assert.equal(breaker.status().state, "OPEN");

        fake.next = async () => videoObject(Readable.from(["video"]), 5);
        clockNow = 15000;
        const response = await fetch(`${url}/video?path=recovered.mp4`);
        assert.equal(response.status, 200);
        assert.equal(await response.text(), "video");
        assert.equal(fake.sent.length, 6);
        assert.equal(fake.sent[5].input.Key, "recovered.mp4");
        assert.equal(breaker.status().state, "CLOSED");

        const health = await fetch(`${url}/health/circuit`);
        assert.equal(health.status, 200);
        assert.deepStrictEqual(JSON.parse(await health.text()), breaker.status());
    } finally {
        await server.close();
    }
});

test("body stream error logs and leaves the server answering", async () => {
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: () => 0 });
    const fake = makeFakeS3();
    const server = await startMicroservice({ s3: fake, bucket: "bucket", breaker });
    const url = `http://127.0.0.1:${server.port}`;
    try {
        const stream = new PassThrough();
        stream.write("part"); // the response headers go out with the first chunk
        const streamError = new Error("stream failed");
        fake.next = async () => videoObject(stream, 100);

        const { errors } = await captureConsole(async () => {
            const response = await fetch(`${url}/video?path=broken.mp4`);
            assert.equal(response.status, 200);
            stream.destroy(streamError);
            await assert.rejects(response.text());
        });
        assert.ok(
            errors.some((args) => args[0] === "Video stream from S3 failed." && args[1] === streamError),
            `console.error calls: ${JSON.stringify(errors.map((args) => String(args[0])))}`,
        );

        fake.next = async () => videoObject(Readable.from(["video"]), 5);
        const next = await fetch(`${url}/video?path=ok.mp4`);
        assert.equal(next.status, 200);
        assert.equal(await next.text(), "video");
    } finally {
        await server.close();
    }
});

test("404 and non-404 4xx errors leave the breaker closed", async () => {
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: () => 0 });
    const fake = makeFakeS3();
    const server = await startMicroservice({ s3: fake, bucket: "bucket", breaker });
    const url = `http://127.0.0.1:${server.port}`;
    try {
        const cases: Array<[Error, number]> = [
            [Object.assign(new Error("missing"), { name: "NoSuchKey", $metadata: { httpStatusCode: 404 } }), 404],
            [Object.assign(new Error("forbidden"), { $metadata: { httpStatusCode: 403 } }), 500],
            [Object.assign(new Error("bad range"), { $metadata: { httpStatusCode: 416 } }), 500],
        ];
        for (const [error, expected] of cases) {
            fake.next = async () => { throw error; };
            const { result: status } = await captureConsole(async () => {
                const response = await fetch(`${url}/video?path=x.mp4`);
                await response.arrayBuffer();
                return response.status;
            });
            assert.equal(status, expected);
            assert.equal(breaker.status().state, "CLOSED");
            assert.equal(breaker.status().consecutiveFailures, 0);
        }
    } finally {
        await server.close();
    }
});

test("standalone entry rejects invalid positive-integer environment variables", () => {
    const entry = join(__dirname, "index.js");
    for (const name of ["CB_FAILURE_THRESHOLD", "CB_RESET_TIMEOUT_MS", "S3_CONNECTION_TIMEOUT_MS", "S3_REQUEST_TIMEOUT_MS"]) {
        const result = spawnSync(process.execPath, [entry], {
            env: {
                ...process.env,
                PORT: "0",
                AWS_REGION: "us-east-1",
                S3_BUCKET: "test-bucket",
                CB_FAILURE_THRESHOLD: "5",
                CB_RESET_TIMEOUT_MS: "15000",
                S3_CONNECTION_TIMEOUT_MS: "1000",
                S3_REQUEST_TIMEOUT_MS: "3000",
                [name]: "abc",
            },
            encoding: "utf8",
        });
        assert.notEqual(result.status, 0, `${name}: exit status`);
        assert.ok(
            result.stderr.includes(`Please specify a positive integer in environment variable ${name}.`),
            `${name}: ${result.stderr}`,
        );
    }
});
