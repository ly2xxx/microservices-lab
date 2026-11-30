//
// Unit tests for the "video-streaming" microservice, adapted from
// chapter-9/example-3/src/index.test.js.
//
// The chapter-9 test connects to a real MongoDB and downloads real videos. To
// keep the suite runnable in CI with no external services, this version
// replaces the database with an in-memory stub and the video storage
// microservice with a small local HTTP server.
//

const { test, before, after } = require("node:test");
const assert = require("node:assert");
const http = require("http");
const mongodb = require("mongodb");

const { startMicroservice } = require("./index");

//
// Database fixture: two videos, keyed by id.
//

const id1 = new mongodb.ObjectId();
const id2 = new mongodb.ObjectId();
const videoPath1 = "my-video-1.mp4";
const videoPath2 = "my-video-2.mp4";

const videos = new Map([
    [id1.toString(), { _id: id1, videoPath: videoPath1 }],
    [id2.toString(), { _id: id2, videoPath: videoPath2 }],
]);

const db = {
    collection: () => ({
        findOne: async ({ _id }) => videos.get(_id.toString()),
    }),
};

let storageRequests; // Paths forwarded to the fake video storage service.
let videoStorage;    // The fake video storage HTTP server.
let microservice;    // The microservice under test.
let baseUrl;         // Base URL of the microservice under test.

before(async () => {
    //
    // Fake video storage microservice: records each forwarded request and
    // replies with a small payload.
    //
    storageRequests = [];
    videoStorage = http.createServer((req, res) => {
        storageRequests.push(req.url);
        res.writeHead(200, { "Content-Type": "video/mp4" });
        res.end("FAKE-VIDEO-BYTES");
    });
    await new Promise(resolve => videoStorage.listen(0, "127.0.0.1", resolve));

    //
    // Start the microservice on an ephemeral port, pointing it at the fake.
    //
    microservice = await startMicroservice(db, "127.0.0.1", videoStorage.address().port, 0);
    baseUrl = `http://127.0.0.1:${microservice.port}`;
});

after(async () => {
    await microservice.close();
    await new Promise(resolve => videoStorage.close(resolve));
});

//
// Tests go here.
//

test("/video route translates the id to a path via the videos collection", async () => {
    storageRequests = [];

    const response = await fetch(`${baseUrl}/video?id=${id1}`);

    assert.equal(response.status, 200);
    assert.equal(await response.text(), "FAKE-VIDEO-BYTES");
    assert.deepEqual(storageRequests, [`/video?path=${videoPath1}`]);
});

test("/video route returns 404 when the video is not in the database", async () => {
    storageRequests = [];

    const response = await fetch(`${baseUrl}/video?id=${new mongodb.ObjectId()}`);

    assert.equal(response.status, 404);
    assert.deepEqual(storageRequests, []);
});
