//
// A small, dependency-free circuit breaker for calls to an external service.
//
//   CLOSED    - calls go through; consecutive counted failures are tracked.
//   OPEN      - calls are rejected at once with CircuitOpenError, without
//               calling the service, until the reset timeout has passed.
//   HALF_OPEN - one trial call is let through. Success (or an uncounted error)
//               closes the breaker; a counted failure opens it again.
//
// Time comes from an injectable `now()` so tests never wait for real.
//

export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";

type CircuitBreakerOptions = {
    failureThreshold: number;
    resetTimeoutMs: number;
    isFailure?: (err: unknown) => boolean;
    now?: () => number;
    onStateChange?: (from: CircuitState, to: CircuitState) => void;
};

type CircuitStatus = {
    state: CircuitState;
    consecutiveFailures: number;
    openedAt: number | null;
    nextAttemptAt: number | null;
};

//
// Thrown instead of calling the service while the breaker is open (or while
// the single half-open trial is in flight).
//
class CircuitOpenError extends Error {
    name: "CircuitOpenError";
    retryAfterSeconds: number;

    constructor(retryAfterSeconds: number) {
        super("Circuit is open");
        this.name = "CircuitOpenError";
        this.retryAfterSeconds = retryAfterSeconds;
        Object.setPrototypeOf(this, CircuitOpenError.prototype);
    }
}

//
// True when the error should count towards opening the breaker: everything
// except an error whose `$metadata.httpStatusCode` is 400-499 (the service
// answered; the request itself was at fault).
//
function isCircuitFailure(err: unknown): boolean {
    if (typeof err !== "object" || err === null) {
        return true;
    }
    const metadata = (err as { $metadata?: unknown }).$metadata;
    if (typeof metadata !== "object" || metadata === null) {
        return true;
    }
    const status = (metadata as { httpStatusCode?: unknown }).httpStatusCode;
    if (typeof status !== "number") {
        return true;
    }
    return !(status >= 400 && status <= 499);
}

class CircuitBreaker {
    private state: CircuitState = "CLOSED";
    private consecutiveFailures: number = 0;
    private openedAt: number | null = null;
    private nextAttemptAt: number | null = null;
    private readonly failureThreshold: number;
    private readonly resetTimeoutMs: number;
    private readonly isFailure: (err: unknown) => boolean;
    private readonly now: () => number;
    private readonly onStateChange?: (from: CircuitState, to: CircuitState) => void;

    constructor(options: CircuitBreakerOptions) {
        this.failureThreshold = options.failureThreshold;
        this.resetTimeoutMs = options.resetTimeoutMs;
        this.isFailure = options.isFailure ?? isCircuitFailure;
        this.now = options.now ?? Date.now;
        this.onStateChange = options.onStateChange;
    }

    status(): CircuitStatus {
        return {
            state: this.state,
            consecutiveFailures: this.consecutiveFailures,
            openedAt: this.openedAt,
            nextAttemptAt: this.nextAttemptAt,
        };
    }

    async exec<T>(fn: () => Promise<T>): Promise<T> {
        if (this.state === "OPEN") {
            if (this.nextAttemptAt !== null && this.now() < this.nextAttemptAt) {
                throw new CircuitOpenError(Math.max(1, Math.ceil((this.nextAttemptAt - this.now()) / 1000)));
            }
            this.nextAttemptAt = null;
            this.transition("HALF_OPEN");
            return this.runTrial(fn);
        }

        if (this.state === "HALF_OPEN") {
            // The single trial is already in flight.
            throw new CircuitOpenError(1);
        }

        try {
            const result = await fn();
            if (this.state === "CLOSED") {
                this.consecutiveFailures = 0;
            }
            return result;
        } catch (err) {
            // Only count results while still CLOSED: a call that started before
            // the breaker opened must not change the open/half-open bookkeeping.
            if (this.state === "CLOSED") {
                if (this.isFailure(err)) {
                    this.consecutiveFailures += 1;
                    if (this.consecutiveFailures >= this.failureThreshold) {
                        this.open();
                    }
                } else {
                    this.consecutiveFailures = 0;
                }
            }
            throw err;
        }
    }

    private async runTrial<T>(fn: () => Promise<T>): Promise<T> {
        try {
            const result = await fn();
            this.close();
            return result;
        } catch (err) {
            if (this.isFailure(err)) {
                this.consecutiveFailures = this.failureThreshold;
                this.open();
            } else {
                this.close();
            }
            throw err;
        }
    }

    private open(): void {
        this.openedAt = this.now();
        this.nextAttemptAt = this.openedAt + this.resetTimeoutMs;
        this.transition("OPEN");
    }

    private close(): void {
        this.consecutiveFailures = 0;
        this.openedAt = null;
        this.nextAttemptAt = null;
        this.transition("CLOSED");
    }

    private transition(to: CircuitState): void {
        const from = this.state;
        if (from === to) {
            return;
        }
        this.state = to;
        this.onStateChange?.(from, to);
    }
}

module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure };
