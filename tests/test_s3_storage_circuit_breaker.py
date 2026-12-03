"""Contract tests for the s3-storage circuit breaker module (feature 005).

Static checks, reading files as text/JSON: the module's exported surface, the
test script that runs its suite, and that no npm dependency was added.
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
S3 = ROOT / "s3-storage"

DEPENDENCIES = {"@aws-sdk/client-s3": "3.699.0", "express": "^5.0.0-beta.1"}
DEV_DEPENDENCIES = {
    "@types/express": "4.17.21",
    "@types/node": "18.19.33",
    "nodemon": "^2.0.18",
    "typescript": "5.4.5",
}


def test_sources_and_package_contract():
    source = (S3 / "src" / "circuit-breaker.ts").read_text()
    assert 'export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";' in source
    assert "module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure };" in source
    assert (S3 / "src" / "circuit-breaker.test.ts").exists()

    pkg = json.loads((S3 / "package.json").read_text())
    assert pkg["scripts"]["test"] == "npm run build && node --test dist/index.test.js dist/circuit-breaker.test.js"
    assert pkg["dependencies"] == DEPENDENCIES
    assert pkg["devDependencies"] == DEV_DEPENDENCIES

    lock = json.loads((S3 / "package-lock.json").read_text())
    assert lock["packages"][""]["dependencies"] == DEPENDENCIES
    assert lock["packages"][""]["devDependencies"] == DEV_DEPENDENCIES
