"""Resilient EKS, piece 3: plan before approval (plan job, apply of the saved plan), Terraform 1.10.5, S3 locking."""
from pathlib import Path
import json
import os
import re
import subprocess

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_terraform_version_is_pinned_to_1_10_5():
    versions = re.findall(r"terraform_version:\s*([^\s]+)", read(".github/workflows/deploy.yaml"))
    assert len(versions) >= 2 and set(versions) == {"1.10.5"}


def test_backend_hcl_enables_s3_lockfile():
    text = read("terraform/backend.hcl")
    assert re.search(r"^use_lockfile\s*=\s*true$", text, re.M)
    for key in ("bucket", "key", "region", "encrypt"):
        assert re.search(rf"^{key}\s*=", text, re.M)
