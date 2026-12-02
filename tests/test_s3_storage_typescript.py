"""Contract tests for the s3-storage TypeScript conversion (phase 1).

These are static checks over the converted sources and package metadata; they
need no network, AWS credentials or a live bucket.
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
S3 = ROOT / "s3-storage"


def test_source_files_are_typescript_only():
    assert (S3 / "src" / "index.ts").exists()
    assert (S3 / "src" / "index.test.ts").exists()
    assert not (S3 / "src" / "index.js").exists()
    assert not (S3 / "src" / "index.test.js").exists()


def test_tsconfig_contract():
    config = json.loads((S3 / "tsconfig.json").read_text())
    opts = config["compilerOptions"]
    assert opts["target"] == "ES2020"
    assert opts["module"] == "commonjs"
    assert opts["moduleResolution"] == "node"
    assert opts["outDir"] == "dist"
    assert opts["rootDir"] == "src"
    assert opts["strict"] is True
    assert opts["esModuleInterop"] is True
    assert opts["skipLibCheck"] is True
    assert opts["forceConsistentCasingInFileNames"] is True
    assert config["include"] == ["src"]


def test_package_metadata_and_scripts():
    pkg = json.loads((S3 / "package.json").read_text())
    assert pkg["main"] == "./dist/index.js"
    assert pkg["scripts"]["build"] == "tsc"
    assert pkg["scripts"]["start"] == "node ./dist/index.js"
    assert "nodemon" in pkg["scripts"]["start:dev"]
    assert "npm run build" in pkg["scripts"]["start:dev"]
    assert "node --test" in pkg["scripts"]["test"]
    assert pkg["devDependencies"]["typescript"].startswith("5.")
    assert pkg["devDependencies"]["@types/node"].startswith("18.")
    assert "@types/express" in pkg["devDependencies"]
    assert "nodemon" in pkg["devDependencies"]


def test_lockfile_has_consistent_dev_dependencies():
    pkg = json.loads((S3 / "package.json").read_text())
    lock = json.loads((S3 / "package-lock.json").read_text())
    assert lock["packages"][""]["devDependencies"] == pkg["devDependencies"]
    for entry in (
        "node_modules/typescript",
        "node_modules/@types/node",
        "node_modules/@types/express",
        "node_modules/nodemon",
    ):
        assert entry in lock["packages"]
