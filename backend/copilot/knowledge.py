"""Turn the Markdown knowledge base into chunks ready for knowledge_documents."""

import hashlib
import re
from pathlib import Path

from copilot.config import DATA_DIR

KNOWLEDGE_DIR = DATA_DIR / "knowledge"
SECTION = re.compile(r"^## (.+)$", re.MULTILINE)


def parse_header(raw: str) -> tuple[dict, str]:
    """Split the `---` header (key: value lines) from the Markdown body."""
    _, header, body = raw.split("---\n", 2)
    meta = dict(line.split(": ", 1) for line in header.strip().splitlines())
    return meta, body


def chunk_file(path: Path, tenant_id: str) -> list[dict]:
    """One `## ` section = one chunk. `_id` is stable so re-seeding upserts."""
    meta, body = parse_header(path.read_text(encoding="utf-8"))
    parts = SECTION.split(body)  # ["", title1, text1, title2, text2, ...]
    chunks = []
    for section, text in zip(parts[1::2], parts[2::2]):
        text = text.strip()
        chunks.append(
            {
                "_id": f"{path.stem}#{slug(section)}",
                "tenantId": tenant_id,
                "source": meta["title"],
                "section": section.strip(),
                "region": meta["region"],
                "topic": meta["topic"],
                "docType": meta["docType"],
                "locale": "en",
                "text": text,
                "contentHash": hashlib.sha256(text.encode()).hexdigest(),
            }
        )
    return chunks


def load_chunks(tenant_id: str, folder: Path = KNOWLEDGE_DIR) -> list[dict]:
    files = sorted(p for p in folder.glob("*.md") if p.name != "README.md")
    return [chunk for path in files for chunk in chunk_file(path, tenant_id)]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def embedding_input(chunk: dict) -> str:
    """Text that is embedded: title and section give the vector more context."""
    return f"{chunk['source']} - {chunk['section']}\n{chunk['text']}"
