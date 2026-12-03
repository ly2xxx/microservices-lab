"""Contract tests for the s3-storage standalone entrypoint (phase 2).

Static checks that the CommonJS export shape and the standalone entry guard
(environment-variable contract) are preserved in the TypeScript source.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = ROOT / "s3-storage" / "src" / "index.ts"


def test_commonjs_export_and_entry_guard_are_preserved():
    text = SOURCE.read_text()
    assert "module.exports = { startMicroservice };" in text
    assert "require.main === module" in text


def test_entry_guard_environment_contract():
    text = SOURCE.read_text()
    assert "Please specify the port number for the HTTP server with the environment variable PORT." in text
    assert "Please specify the AWS region of the S3 bucket in environment variable AWS_REGION." in text
    assert "Please specify the S3 bucket name in environment variable S3_BUCKET." in text
    assert 'host: "0.0.0.0"' in text
    assert "port: Number(PORT)" in text
    assert "bucket: S3_BUCKET" in text
    assert "keyPrefix: S3_KEY_PREFIX" in text
    assert "region: AWS_REGION" in text
    assert "maxAttempts: 1" in text
    assert "connectionTimeout: S3_CONNECTION_TIMEOUT_MS" in text
    assert "requestTimeout: S3_REQUEST_TIMEOUT_MS" in text
    assert 'readPositiveIntegerEnv("CB_FAILURE_THRESHOLD", 5)' in text
    assert 'readPositiveIntegerEnv("CB_RESET_TIMEOUT_MS", 15000)' in text
    assert 'readPositiveIntegerEnv("S3_CONNECTION_TIMEOUT_MS", 1000)' in text
    assert 'readPositiveIntegerEnv("S3_REQUEST_TIMEOUT_MS", 3000)' in text
    assert "Please specify a positive integer in environment variable ${name}." in text
    assert "Circuit breaker ${from} -> ${to}." in text
