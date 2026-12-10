"""AWS assist tutor, piece 3: the curated notes and the corpus (aws-assist-ui/corpus.py): loading, chunking at `## `
headings, and BM25 search. Offline; reads the working tree and tmp_path only.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

import corpus  # noqa: E402
from corpus import Chunk, load, search  # noqa: E402

NOTES = ["cost.md", "ecr-and-images.md", "eks-and-iam.md", "load-balancing.md", "resilience.md", "storage-ebs-s3.md",
         "vpc-networking.md", "well-architected.md"]
DOMAINS = {"secure", "resilient", "performant", "cost"}


def _write(root: Path, relative: str, text: str) -> None:
    path = root.joinpath(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_notes_are_the_eight_curated_files():
    notes = ROOT / "aws-assist-ui" / "notes"
    assert sorted(p.name for p in notes.glob("*.md")) == NOTES
    for name in NOTES:
        lines = (notes / name).read_text(encoding="utf-8").splitlines()
        assert lines[0].startswith("# "), name
        domains = [line.split(":", 1)[1].strip() for line in lines if line.startswith("Domain: ")]
        assert len(domains) == 1 and domains[0] in DOMAINS, name
        headings = [line for line in lines if line.startswith("## ")]
        assert len(headings) >= 2 and "## This Cluster" in headings, name
        sections = (notes / name).read_text(encoding="utf-8").split("\n## ")[1:]
        assert all(len(section.split("\n", 1)[1].strip()) > 80 for section in sections), name  # prose under each


def test_load_reads_only_existing_corpus_paths(tmp_path):
    _write(tmp_path, "aws-assist-ui/notes/vpc-networking.md", "# VPC\n\nDomain: secure\n\n## Subnets\n\nText.\n")
    _write(tmp_path, "docs/guide.md", "# Guide\n\n## Start\n\nMore text.\n")
    _write(tmp_path, "other/README.md", "## Ignored\n\nNot in the corpus.\n")
    _write(tmp_path, "docs/nested/deep.md", "## Ignored\n\nNot matched by docs/*.md.\n")
    chunks = load(tmp_path)
    assert {c.source for c in chunks} == {"aws-assist-ui/notes/vpc-networking.md", "docs/guide.md"}
    assert [c.source for c in chunks] == sorted(c.source for c in chunks)


def test_load_splits_chunks_on_h2_and_slugs_ids(tmp_path):
    _write(tmp_path, "aws-assist-ui/notes/vpc-networking.md",
           "# VPC\n\nDomain: secure\n\nIntro, not in a chunk.\n\n## First Heading\n\nOne.\n\n## Second: Heading?\n\nTwo.\n")
    chunks = load(tmp_path)
    assert [c.chunk_id for c in chunks] == ["aws-assist-ui/notes/vpc-networking.md#first-heading",
                                            "aws-assist-ui/notes/vpc-networking.md#second-heading"]
    assert chunks[0].text.startswith("## First Heading") and "Two." not in chunks[0].text
    assert chunks[1].text.startswith("## Second: Heading?") and chunks[1].text.endswith("Two.")


def test_load_reads_the_repository_corpus():
    chunks = load(ROOT)
    sources = {c.source for c in chunks}
    assert {f"aws-assist-ui/notes/{name}" for name in NOTES} <= sources
    assert {"README.md", "aws-assist-ui/README.md", "pod-inspector/README.md", "docs/settings.md"} <= sources
    assert len({c.chunk_id for c in chunks}) > 50


def test_search_returns_bm25_ranked_results():
    chunks = [Chunk("a#vpc", "a", "## VPC\n\nA VPC has a subnet in each AZ. Subnet routes go to an internet gateway."),
              Chunk("b#lb", "b", "## Load balancers\n\nAn NLB sits in a public subnet."),
              Chunk("c#s3", "c", "## S3\n\nBuckets hold objects.")]
    results = search(chunks, "vpc subnet", k=2)
    assert len(results) == 2
    assert all(set(r) == {"chunk_id", "source", "text", "score"} for r in results)
    assert results[0]["chunk_id"] == "a#vpc" and results[0]["score"] >= results[1]["score"] > 0
    assert search(chunks, "VPC", k=6)[0]["chunk_id"] == "a#vpc"  # case-insensitive


def test_search_omits_zero_score_chunks():
    chunks = [Chunk("a#x", "a", "## X\n\nalpha beta")]
    assert search(chunks, "!!! ???") == []
    assert search(chunks, "gamma") == []
    assert search([], "alpha") == []


def test_search_on_the_real_corpus_finds_the_curated_note():
    results = search(load(ROOT), "NAT gateway private subnet internet", k=6)
    assert results and any(r["source"] == "aws-assist-ui/notes/vpc-networking.md" for r in results)
    assert corpus.K1 == 1.2 and corpus.B == 0.75
