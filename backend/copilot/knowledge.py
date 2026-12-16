"""Turn the Markdown knowledge base into chunks ready for knowledge_documents.

English files live in data/knowledge/. Each one may have a Brazilian Portuguese
translation with the same file name in data/knowledge/pt-BR/, with the same
sections in the same order. A translated chunk keeps the English section slug in
its `_id`, so both languages of one rule share a key: `returns-eu#return-window`
and `pt-BR/returns-eu#return-window`.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from copilot.config import DATA_DIR

KNOWLEDGE_DIR = DATA_DIR / "knowledge"
DEFAULT_LOCALE = "en"
TRANSLATION_LOCALES = ("pt-BR",)  # each one is a sub-folder of KNOWLEDGE_DIR
SECTION = re.compile(r"^## (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class SourceFile:
    path: Path
    tenant_id: str
    locale: str


def load_chunks(tenant_id: str, folder: Path = KNOWLEDGE_DIR) -> list[dict]:
    """Every chunk of every language: English first, then each translation."""
    chunks = []
    for path in english_files(folder):
        english = chunk_file(path, tenant_id, DEFAULT_LOCALE)
        chunks.extend(english)
        for locale in TRANSLATION_LOCALES:
            chunks.extend(translated_chunks(folder / locale / path.name, english, locale))
    return chunks


def english_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.md") if p.name != "README.md")


def translated_chunks(path: Path, english: list[dict], locale: str) -> list[dict]:
    """A missing translation is allowed (the test reports it); a partial one is an error."""
    if not path.exists():
        return []
    translated = chunk_file(path, english[0]["tenantId"], locale)
    if len(translated) != len(english):
        raise ValueError(f"{path}: {len(translated)} sections, the English file has {len(english)}")
    for chunk, original in zip(translated, english):
        chunk["_id"] = f"{locale}/{original['_id']}"
    return translated


def chunk_file(path: Path, tenant_id: str, locale: str) -> list[dict]:
    """One `## ` section = one chunk. `_id` is stable so re-seeding upserts."""
    source = SourceFile(path, tenant_id, locale)
    meta, body = parse_header(path.read_text(encoding="utf-8"))
    parts = SECTION.split(body)  # ["", title1, text1, title2, text2, ...]
    return [build_chunk(source, meta, section.strip(), text.strip()) for section, text in zip(parts[1::2], parts[2::2])]


def build_chunk(source: SourceFile, meta: dict, section: str, text: str) -> dict:
    chunk = {
        "_id": f"{source.path.stem}#{slug(section)}",
        "tenantId": source.tenant_id,
        "source": meta["title"],
        "section": section,
        "region": meta["region"],
        "topic": meta["topic"],
        "docType": meta["docType"],
        "locale": source.locale,
        "text": text,
        "contentHash": hashlib.sha256(text.encode()).hexdigest(),
    }
    if "inspiredBy" in meta:  # public page that inspired the rule; the text is ours
        chunk["inspiredBy"] = meta["inspiredBy"]
    return chunk


def parse_header(raw: str) -> tuple[dict, str]:
    """Split the `---` header (key: value lines) from the Markdown body."""
    _, header, body = raw.split("---\n", 2)
    meta = dict(line.split(": ", 1) for line in header.strip().splitlines())
    return meta, body


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def embedding_input(chunk: dict) -> str:
    """Text that is embedded: title and section give the vector more context."""
    return f"{chunk['source']} - {chunk['section']}\n{chunk['text']}"
