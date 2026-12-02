"""Contract tests for the s3-storage Docker build path and ignored dist (phase 3).

Static checks that the Dockerfile builds TypeScript inside the image and prunes
dev dependencies before running the compiled output, and that dist/ is ignored.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCKERFILE = ROOT / "s3-storage" / "Dockerfile"
GITIGNORE = ROOT / ".gitignore"


def test_dockerfile_builds_typescript_and_prunes_dev_dependencies():
    lines = [l.strip() for l in DOCKERFILE.read_text().splitlines() if l.strip()]
    assert lines[0] == "FROM node:18.5.0-alpine"
    assert "WORKDIR /usr/src/app" in lines
    copy_pkg = lines.index("COPY package*.json ./")
    run_ci = lines.index("RUN npm ci")
    assert copy_pkg < run_ci
    assert "--omit=dev" not in lines[run_ci]
    copy_tsconfig = lines.index("COPY tsconfig.json ./")
    copy_src = lines.index("COPY ./src ./src")
    run_build = lines.index("RUN npm run build")
    assert copy_tsconfig < run_build
    assert copy_src < run_build
    run_prune = lines.index("RUN npm prune --omit=dev")
    assert run_build < run_prune
    assert lines[-1] == "CMD npm start"


def test_gitignore_ignores_s3_storage_dist():
    lines = [l.strip() for l in GITIGNORE.read_text().splitlines()]
    assert lines.count("s3-storage/dist/") == 1
