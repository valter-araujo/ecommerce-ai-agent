"""Documentation on GitHub: describes the MyOnlineRetail demo only, with no person, private address or evaluation."""

import re

import pytest

from copilot.config import REPO_ROOT

PUBLIC_DOCS = [
    REPO_ROOT / "README.md",
    REPO_ROOT / "brand" / "README.md",
    REPO_ROOT / "frontend" / "README.md",
    REPO_ROOT / "atlas" / "triggers" / "README.md",
    *sorted((REPO_ROOT / "docs").rglob("*.md")),
]
# "hub.challenge" is a field of Meta's webhook check, not a word about the project.
PROTOCOL_TERMS = re.compile(r"hub\.challenge")
WORDS_READERS_MUST_NOT_SEE = re.compile(
    r"challenge|banca|avaliador|entrevista|processo seletivo|role play|valter|ravis|brvieira|logusconsultoria|/Users/|189\.11\.",
    re.IGNORECASE,
)


@pytest.mark.parametrize("path", PUBLIC_DOCS, ids=lambda path: str(path.relative_to(REPO_ROOT)))
def test_public_docs_describe_only_the_demo(path):
    text = PROTOCOL_TERMS.sub("", path.read_text(encoding="utf-8"))
    assert WORDS_READERS_MUST_NOT_SEE.findall(text) == []
