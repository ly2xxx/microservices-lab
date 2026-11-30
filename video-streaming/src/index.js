const express = require("express");
const http = require("http");
const mongodb = require("mongodb");

//
// Creates the Express app for the microservice.
//
// `db` is the MongoDB database object holding the videos collection, and
// `videoStorageHost`/`videoStoragePort` point at the video storage
// microservice. Exported so the app can be exercised without starting the
// process and without any global state (see index.test.js).
//

function createApp(db, videoStorageHost, videoStoragePort) {
    const videosCollection = db.collection("videos");
    const app = express();

    app.get("/video", async (req, res) => {
        const videoId = new mongodb.ObjectId(req.query.id);
        const videoRecord = await videosCollection.findOne({ _id: videoId });
        if (!videoRecord) {
            // The video was not found.
            res.sendStatus(404);
            return;
        }

        console.log(`Translated id ${videoId} to path ${videoRecord.videoPath}.`);

        const forwardRequest = http.request( // Forward the request to the video storage microservice.
            {
                host: videoStorageHost,
                port: videoStoragePort,
                path: `/video?path=${videoRecord.videoPath}`, // Video path now retrieved from the database.
                method: "GET",
                headers: req.headers
            },
            forwardResponse => {
                res.writeHead(forwardResponse.statusCode, forwardResponse.headers);
                forwardResponse.pipe(res);
            }
        );

        req.pipe(forwardRequest);
    });

    return app;
}

//
// Starts the HTTP server and resolves once it is listening, with the server,
// the port it bound to and a close() helper.
//

function startMicroservice(db, videoStorageHost, videoStoragePort, port) {
    const app = createApp(db, videoStorageHost, videoStoragePort);

    return new Promise(resolve => {
        const server = app.listen(port, () => {
            resolve({
                server,
                port: server.address().port,
                close: () => new Promise((resolveClose, rejectClose) =>
                    server.close(err => err ? rejectClose(err) : resolveClose())),
            });
        });
    });
}

//
// Runs the microservice as a standalone process (this is what the container
// runs). Throws if any required environment variable is missing.
//

async function main() {

    if (!process.env.PORT) {
        throw new Error("Please specify the port number for the HTTP server with the environment variable PORT.");
    }

    if (!process.env.VIDEO_STORAGE_HOST) {
        throw new Error("Please specify the host name for the video storage microservice in variable VIDEO_STORAGE_HOST.");
    }

    if (!process.env.VIDEO_STORAGE_PORT) {
        throw new Error("Please specify the port number for the video storage microservice in variable VIDEO_STORAGE_PORT.");
    }

    if (!process.env.DBHOST) {
        throw new Error("Please specify the databse host using environment variable DBHOST.");
    }

    if (!process.env.DBNAME) {
        throw new Error("Please specify the name of the database using environment variable DBNAME");
    }

    const PORT = parseInt(process.env.PORT);
    const VIDEO_STORAGE_HOST = process.env.VIDEO_STORAGE_HOST;
    const VIDEO_STORAGE_PORT = parseInt(process.env.VIDEO_STORAGE_PORT);
    const DBHOST = process.env.DBHOST;
    const DBNAME = process.env.DBNAME;

    console.log(`Forwarding video requests to ${VIDEO_STORAGE_HOST}:${VIDEO_STORAGE_PORT}.`);

    const client = await mongodb.MongoClient.connect(DBHOST); // Connects to the database.
    const db = client.db(DBNAME);

    await startMicroservice(db, VIDEO_STORAGE_HOST, VIDEO_STORAGE_PORT, PORT);

    console.log(`Microservice listening, please load the data file db-fixture/videos.json into your database before testing this microservice.`);
}

if (require.main === module) {
    main()
        .catch(err => {
            console.error("Microservice failed to start.");
            console.error(err && err.stack || err);
        });
}

module.exports = { createApp, startMicroservice };
