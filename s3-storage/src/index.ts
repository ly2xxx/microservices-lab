import express = require("express");
import type { Express, Request, Response } from "express";
import { S3Client, GetObjectCommand } from "@aws-sdk/client-s3";
import type { GetObjectCommandOutput } from "@aws-sdk/client-s3";
import type { AddressInfo } from "node:net";
import type { CircuitState } from "./circuit-breaker";

//
// A minimal structural type for the circuit breaker (see circuit-breaker.ts):
// the route only needs exec() and status().
//
type CircuitBreaker = {
    exec<T>(fn: () => Promise<T>): Promise<T>;
    status(): {
        state: CircuitState;
        consecutiveFailures: number;
        openedAt: number | null;
        nextAttemptAt: number | null;
    };
};

const { CircuitBreaker: CircuitBreakerClass, CircuitOpenError } = require("./circuit-breaker") as {
    CircuitBreaker: new (options: {
        failureThreshold: number;
        resetTimeoutMs: number;
        isFailure?: (err: unknown) => boolean;
        now?: () => number;
        onStateChange?: (from: CircuitState, to: CircuitState) => void;
    }) => CircuitBreaker;
    CircuitOpenError: new (retryAfterSeconds: number) => Error & {
        name: "CircuitOpenError";
        retryAfterSeconds: number;
    };
};

//
// A minimal structural type for the S3 client: the real S3Client in production,
// a fake in tests. `send` takes a GetObjectCommand and resolves with its output.
//
type S3ClientLike = {
    send(command: GetObjectCommand): Promise<GetObjectCommandOutput>;
};

type StartMicroserviceOptions = {
    s3: S3ClientLike;
    bucket: string;
    keyPrefix?: string;
    host?: string;
    port?: number;
    breaker?: CircuitBreaker;
};

type Microservice = {
    port: number;
    close: () => Promise<void>;
};

//
// True when the error is S3 "NoSuchKey" (by name) or carries a 404 status in
// its `$metadata`.
//
function isNotFoundError(err: unknown): boolean {
    if (typeof err !== "object" || err === null) {
        return false;
    }
    const e = err as { name?: string; $metadata?: { httpStatusCode?: number } };
    return e.name === "NoSuchKey" || e.$metadata?.httpStatusCode === 404;
}

//
// Creates the Express app for the microservice.
//
function createApp({ s3, bucket, keyPrefix = "", breaker }: {
    s3: S3ClientLike;
    bucket: string;
    keyPrefix?: string;
    breaker?: CircuitBreaker;
}): Express {
    const app = express();

    //
    // Every S3 call goes through the circuit breaker, so that while S3 is down
    // requests are refused at once instead of each waiting for a timeout.
    //
    const activeBreaker = breaker ?? new CircuitBreakerClass({ failureThreshold: 5, resetTimeoutMs: 15000 });

    //
    // Registers a HTTP GET route to retrieve videos from S3.
    //
    app.get("/video", async (req: Request, res: Response) => {

        const key = `${keyPrefix}${String(req.query.path)}`;
        console.log(`Streaming video from S3 object ${key}.`);

        const command = new GetObjectCommand({
            Bucket: bucket,
            Key: key,
            Range: req.headers.range, // Supports seeking when the client requests a byte range.
        });

        try {
            const object = await activeBreaker.exec(() => s3.send(command));

            const headers: Record<string, string | number | undefined> = {
                "Content-Length": object.ContentLength,
                "Content-Type": object.ContentType || "video/mp4",
                "Accept-Ranges": object.AcceptRanges || "bytes",
            };
            if (object.ContentRange) {
                headers["Content-Range"] = object.ContentRange;
            }

            //
            // Writes HTTP headers to the response.
            //
            res.writeHead(object.$metadata.httpStatusCode || 200, headers);

            //
            // A stream that fails after the headers were sent (e.g. S3 stalls
            // mid-download) must not crash the process: log it and drop the
            // response.
            //
            const body = object.Body as NodeJS.ReadableStream;
            body.on("error", (err: unknown) => {
                console.error("Video stream from S3 failed.", err);
                res.destroy();
            });
            body.pipe(res);
        } catch (err) {
            if (err instanceof CircuitOpenError) {
                console.log(`Circuit breaker is OPEN: not calling S3 for ${key}.`);
                res.set("Retry-After", String((err as { retryAfterSeconds: number }).retryAfterSeconds));
                res.sendStatus(503);
                return;
            }
            if (isNotFoundError(err)) {
                res.sendStatus(404);
                return;
            }
            console.error(`Failed to stream video from S3.`);
            console.error(err);
            res.sendStatus(500);
        }
    });

    //
    // Reports the circuit breaker's current state.
    //
    app.get("/health/circuit", (_req: Request, res: Response) => {
        res.status(200).json(activeBreaker.status());
    });

    return app;
}

//
// Starts the HTTP server and resolves once it is listening, with the port it
// bound to and a close() helper.
//
async function startMicroservice({
    s3,
    bucket,
    keyPrefix = "",
    host = "127.0.0.1",
    port = 0,
    breaker,
}: StartMicroserviceOptions): Promise<Microservice> {
    const app = createApp({ s3, bucket, keyPrefix, breaker });

    return new Promise<Microservice>((resolve) => {
        const server = app.listen(port, host, () => {
            const address = server.address() as AddressInfo;
            resolve({
                port: address.port,
                close: () => new Promise<void>((resolveClose, rejectClose) =>
                    server.close((err) => err ? rejectClose(err) : resolveClose())),
            });
        });
    });
}

//
// Runs the microservice as a standalone process (this is what the container
// runs). Throws if any required environment variable is missing.
//
if (require.main === module) {

    if (!process.env.PORT) {
        throw new Error("Please specify the port number for the HTTP server with the environment variable PORT.");
    }

    if (!process.env.AWS_REGION) {
        throw new Error("Please specify the AWS region of the S3 bucket in environment variable AWS_REGION.");
    }

    if (!process.env.S3_BUCKET) {
        throw new Error("Please specify the S3 bucket name in environment variable S3_BUCKET.");
    }

    const PORT = process.env.PORT;
    const AWS_REGION = process.env.AWS_REGION;
    const S3_BUCKET = process.env.S3_BUCKET;
    const S3_KEY_PREFIX = process.env.S3_KEY_PREFIX || "";

    console.log(`Serving videos from S3 bucket ${S3_BUCKET} in region ${AWS_REGION}.`);

    //
    // Create the S3 client. Credentials are loaded from the standard AWS
    // environment variables (AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY).
    //
    const s3 = new S3Client({ region: AWS_REGION });

    startMicroservice({ s3, bucket: S3_BUCKET, keyPrefix: S3_KEY_PREFIX, host: "0.0.0.0", port: Number(PORT) })
        .then(() => console.log(`Microservice online`))
        .catch(err => {
            console.error("Microservice failed to start.");
            console.error(err && err.stack || err);
        });
}

module.exports = { startMicroservice };
