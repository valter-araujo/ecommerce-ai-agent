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
EVALUATION = ["challenge", "banca", "avaliador", "entrevista", "processo seletivo", "role play"]
PEOPLE_AND_OTHER_PROJECTS = ["valter", "ravis", "brvieira"]
PRIVATE_ADDRESSES = ["logusconsultoria", "/Users/", r"189\.11\."]
PROJECT_HISTORY = ["twilio", r"\b\d{1,2}/12\b", r"\b(DIF|PUB|TRG|FIM)-\d{2}\b"]
WORDS_READERS_MUST_NOT_SEE = re.compile(
    "|".join(EVALUATION + PEOPLE_AND_OTHER_PROJECTS + PRIVATE_ADDRESSES + PROJECT_HISTORY), re.IGNORECASE
)


@pytest.mark.parametrize("path", PUBLIC_DOCS, ids=lambda path: str(path.relative_to(REPO_ROOT)))
def test_public_docs_describe_only_the_demo(path):
    text = PROTOCOL_TERMS.sub("", path.read_text(encoding="utf-8"))
    assert WORDS_READERS_MUST_NOT_SEE.findall(text) == []
