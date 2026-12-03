//
// Unit tests for the circuit breaker in circuit-breaker.ts.
//
// All time comes from an injected fake clock: no setTimeout, no real waiting,
// no network, no AWS credentials and no servers.
//
import { test } from "node:test";
import assert from "node:assert";

const { CircuitBreaker, CircuitOpenError, isCircuitFailure } = require("./circuit-breaker");

type HttpError = Error & { $metadata?: { httpStatusCode?: number } };

function httpError(status: number, message = `status ${status}`): HttpError {
    return Object.assign(new Error(message), { $metadata: { httpStatusCode: status } });
}

async function failWith(breaker: { exec(fn: () => Promise<unknown>): Promise<unknown> }, err: unknown): Promise<void> {
    await assert.rejects(breaker.exec(async () => { throw err; }));
}

test("isCircuitFailure counts only non-4xx errors", () => {
    for (const status of [400, 403, 404, 416, 499]) {
        assert.equal(isCircuitFailure({ $metadata: { httpStatusCode: status } }), false, `status ${status}`);
    }
    for (const err of [
        {},
        { $metadata: {} },
        { $metadata: { httpStatusCode: "404" } },
        { $metadata: { httpStatusCode: 399 } },
        { $metadata: { httpStatusCode: 500 } },
        null,
        undefined,
        "boom",
        42,
    ]) {
        assert.equal(isCircuitFailure(err), true, JSON.stringify(err));
    }
});

test("breaker stays CLOSED after four counted failures and opens on the fifth", async () => {
    let now = 1000;
    const clock = () => now;
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: clock });

    for (let n = 1; n <= 4; n += 1) {
        await assert.rejects(breaker.exec(async () => { throw new Error("boom"); }));
        assert.deepStrictEqual(breaker.status(), { state: "CLOSED", consecutiveFailures: n, openedAt: null, nextAttemptAt: null });
    }

    now = 2000;
    await assert.rejects(breaker.exec(async () => { throw new Error("boom"); }));
    assert.deepStrictEqual(breaker.status(), { state: "OPEN", consecutiveFailures: 5, openedAt: 2000, nextAttemptAt: 17000 });
});

test("exec rethrows the same error from the wrapped operation", async () => {
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: () => 0 });
    const err = Object.assign(new Error("boom"), { $metadata: { httpStatusCode: 500 } });

    let received: unknown;
    try {
        await breaker.exec(async () => { throw err; });
    } catch (caught) {
        received = caught;
    }

    assert.strictEqual(received, err);
});

test("OPEN before nextAttemptAt rejects with CircuitOpenError without invoking the operation and reports retryAfterSeconds", async () => {
    let now = 1000;
    const breaker = new CircuitBreaker({ failureThreshold: 1, resetTimeoutMs: 15000, now: () => now });
    await failWith(breaker, httpError(500));

    now = 11000;
    let called = false;
    let rejection: unknown;
    try {
        await breaker.exec(async () => { called = true; return "x"; });
    } catch (caught) {
        rejection = caught;
    }
    assert.ok(rejection instanceof CircuitOpenError);
    assert.equal((rejection as Error).name, "CircuitOpenError");
    assert.equal((rejection as { retryAfterSeconds: number }).retryAfterSeconds, 5);
    assert.equal(called, false);

    now = 15999;
    await assert.rejects(
        breaker.exec(async () => { called = true; return "x"; }),
        (err: unknown) => err instanceof CircuitOpenError && (err as { retryAfterSeconds: number }).retryAfterSeconds === 1,
    );
    assert.equal(called, false);
});

test("uncounted 404 and 403 rejections reset consecutiveFailures and never open", async () => {
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: () => 0 });

    for (let i = 0; i < 3; i += 1) {
        await failWith(breaker, httpError(500));
    }
    assert.equal(breaker.status().consecutiveFailures, 3);

    await failWith(breaker, Object.assign(new Error("not found"), { $metadata: { httpStatusCode: 404 } }));
    assert.equal(breaker.status().consecutiveFailures, 0);
    assert.equal(breaker.status().state, "CLOSED");

    for (let i = 0; i < 3; i += 1) {
        await failWith(breaker, httpError(500));
    }
    await failWith(breaker, httpError(403, "forbidden"));
    assert.equal(breaker.status().consecutiveFailures, 0);
    assert.equal(breaker.status().state, "CLOSED");

    const sensitive = new CircuitBreaker({ failureThreshold: 1, resetTimeoutMs: 15000, now: () => 0 });
    for (let i = 0; i < 3; i += 1) {
        await failWith(sensitive, httpError(403, "forbidden"));
    }
    assert.equal(sensitive.status().state, "CLOSED");
    assert.equal(sensitive.status().consecutiveFailures, 0);
});

test("success and custom predicate reset consecutiveFailures", async () => {
    const breaker = new CircuitBreaker({
        failureThreshold: 5,
        resetTimeoutMs: 15000,
        now: () => 0,
        isFailure: (err: unknown) => (err as { code?: string }).code === "COUNT",
    });
    const counted = () => Object.assign(new Error("counted"), { code: "COUNT" });

    await failWith(breaker, counted());
    await failWith(breaker, counted());
    assert.equal(breaker.status().consecutiveFailures, 2);

    assert.equal(await breaker.exec(async () => "ok"), "ok");
    assert.equal(breaker.status().consecutiveFailures, 0);
    assert.equal(breaker.status().state, "CLOSED");

    await failWith(breaker, counted());
    await failWith(breaker, counted());
    await failWith(breaker, Object.assign(new Error("ignored"), { code: "IGNORE" }));
    assert.equal(breaker.status().consecutiveFailures, 0);
    assert.equal(breaker.status().state, "CLOSED");
});

test("status returns the documented shape for CLOSED and OPEN and does not change state", async () => {
    let now = 0;
    const breaker = new CircuitBreaker({ failureThreshold: 1, resetTimeoutMs: 5000, now: () => now });

    const closed = { state: "CLOSED", consecutiveFailures: 0, openedAt: null, nextAttemptAt: null };
    assert.deepStrictEqual(breaker.status(), closed);
    assert.deepStrictEqual(breaker.status(), closed);

    now = 1234;
    await failWith(breaker, httpError(500));
    const open = { state: "OPEN", consecutiveFailures: 1, openedAt: 1234, nextAttemptAt: 6234 };
    assert.deepStrictEqual(breaker.status(), open);
    assert.deepStrictEqual(breaker.status(), open);
});

test("OPEN at reset timeout starts exactly one HALF_OPEN trial and rejects concurrent calls with retryAfterSeconds 1", async () => {
    let now = 1000;
    const breaker = new CircuitBreaker({ failureThreshold: 1, resetTimeoutMs: 1000, now: () => now });
    await failWith(breaker, httpError(500));

    now = 2000;
    let resolveTrial!: (value: string) => void;
    const trialPromise = new Promise<string>((resolve) => { resolveTrial = resolve; });
    let trialCalls = 0;
    const first = breaker.exec(() => { trialCalls += 1; return trialPromise; });
    try {
        assert.deepStrictEqual(breaker.status(), { state: "HALF_OPEN", consecutiveFailures: 1, openedAt: 1000, nextAttemptAt: null });
        assert.equal(trialCalls, 1);

        let concurrentCalled = false;
        await assert.rejects(
            breaker.exec(async () => { concurrentCalled = true; }),
            (err: unknown) => err instanceof CircuitOpenError && (err as { retryAfterSeconds: number }).retryAfterSeconds === 1,
        );
        assert.equal(concurrentCalled, false);
    } finally {
        resolveTrial("ok");
    }

    assert.equal(await first, "ok");
    assert.equal(trialCalls, 1);
    assert.equal(breaker.status().state, "CLOSED");
    assert.equal(breaker.status().consecutiveFailures, 0);
});

test("HALF_OPEN trial success closes and resets", async () => {
    let now = 1000;
    const breaker = new CircuitBreaker({ failureThreshold: 1, resetTimeoutMs: 1000, now: () => now });
    await failWith(breaker, httpError(500));

    now = 2000;
    assert.equal(await breaker.exec(async () => "ok"), "ok");
    assert.deepStrictEqual(breaker.status(), { state: "CLOSED", consecutiveFailures: 0, openedAt: null, nextAttemptAt: null });
});

test("HALF_OPEN trial uncounted 404 closes and resets", async () => {
    let now = 1000;
    const breaker = new CircuitBreaker({ failureThreshold: 1, resetTimeoutMs: 1000, now: () => now });
    await failWith(breaker, httpError(500));

    now = 2000;
    const notFound = Object.assign(new Error("not found"), { $metadata: { httpStatusCode: 404 } });
    await assert.rejects(breaker.exec(async () => { throw notFound; }), (err: unknown) => err === notFound);
    assert.deepStrictEqual(breaker.status(), { state: "CLOSED", consecutiveFailures: 0, openedAt: null, nextAttemptAt: null });
});

test("HALF_OPEN trial counted failure reopens with new openedAt", async () => {
    let now = 1000;
    const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 1000, now: () => now });
    for (let i = 0; i < 5; i += 1) {
        await failWith(breaker, httpError(500));
    }
    assert.equal(breaker.status().state, "OPEN");

    now = 2500;
    const serverError = httpError(500);
    await assert.rejects(breaker.exec(async () => { throw serverError; }), (err: unknown) => err === serverError);
    assert.deepStrictEqual(breaker.status(), { state: "OPEN", consecutiveFailures: 5, openedAt: 2500, nextAttemptAt: 3500 });
});

test("onStateChange fires in order for CLOSED→OPEN→HALF_OPEN→CLOSED", async () => {
    let now = 1000;
    const events: Array<[string, string]> = [];
    const breaker = new CircuitBreaker({
        failureThreshold: 1,
        resetTimeoutMs: 1000,
        now: () => now,
        onStateChange: (from: string, to: string) => events.push([from, to]),
    });

    await failWith(breaker, httpError(500));
    now = 2000;
    await breaker.exec(async () => "ok");

    assert.deepStrictEqual(events, [["CLOSED", "OPEN"], ["OPEN", "HALF_OPEN"], ["HALF_OPEN", "CLOSED"]]);
});
