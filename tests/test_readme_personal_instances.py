"""README: the Personal gco instances section documents the LiteLLM route (LiteLLM console, piece 1)."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def personal_instances_section() -> str:
    text = read(REPO_ROOT / "README.md")
    return text.split("## Personal gco instances", 1)[1].split("\n## ", 1)[0]


def test_readme_personal_instances_documents_litellm_route():
    section = personal_instances_section()
    for part in ("`llm`", "`litellm`", "deploys the LiteLLM gateway", "`scripts/litellm-up.sh`",
                 "http://litellm.llm.svc.cluster.local:4000/health/liveliness", "`LITELLM_MASTER_KEY`",
                 "`LITELLM_OLLAMA_API_KEY`"):
        assert part in section, part


def test_readme_states_the_workflow_default_route():
    assert "`litellm` (default)" in personal_instances_section()
