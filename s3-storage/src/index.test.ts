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
import type { GetObjectCommand, GetObjectCommandOutput } from "@aws-sdk/client-s3";

const { startMicroservice } = require("./index");

const existingKey = "my-video-1.mp4";
const body = Buffer.from("FAKE-VIDEO-BYTES");
let sentCommands: GetObjectCommand[] = [];
let microservice: { port: number; close: () => Promise<void> } | undefined;
let baseUrl = "";

const s3 = {
    async send(command: GetObjectCommand): Promise<GetObjectCommandOutput> {
        sentCommands.push(command);
        if (command.input.Key === existingKey) {
            return {
                Body: Readable.from([body]) as unknown as GetObjectCommandOutput["Body"],
                ContentLength: body.length,
                ContentType: "video/mp4",
                AcceptRanges: "bytes",
                $metadata: { httpStatusCode: 200 },
            };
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
