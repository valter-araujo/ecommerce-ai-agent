"""Architecture diagram: committed SVGs match the generator and show only what the audience should see."""

import importlib.util
import re

import pytest

from copilot.config import REPO_ROOT

TOOLS = REPO_ROOT / "docs" / "tools"
ASSETS = REPO_ROOT / "docs" / "assets"
THEMES = ("light", "dark")
TASK_ID = re.compile(r"\b[A-Z]{2,5}-\d{2}\b")
WORDS_THE_AUDIENCE_MUST_NOT_SEE = re.compile(
    r"M30|challenge|banca|pitch|valter|ravis|logusconsultoria|twilio|\b20\d\d\b", re.IGNORECASE
)


def visible_text(name: str) -> str:
    """Text between tags (labels, title, description), without path data such as d="M30,1526"."""
    svg = (ASSETS / f"architecture-{name}.svg").read_text(encoding="utf-8")
    return " ".join(re.findall(r">([^<]+)<", svg))


def generator():
    spec = importlib.util.spec_from_file_location("build_architecture", TOOLS / "build_architecture.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", THEMES)
def test_committed_svg_is_what_the_generator_builds(name):
    module = generator()
    committed = (ASSETS / f"architecture-{name}.svg").read_text(encoding="utf-8")
    assert committed == module.draw(module.theme(name))


@pytest.mark.parametrize("name", THEMES)
def test_svg_shows_no_task_id(name):
    assert TASK_ID.findall(visible_text(name)) == []


@pytest.mark.parametrize("name", THEMES)
def test_svg_shows_no_cluster_that_will_not_run(name):
    assert WORDS_THE_AUDIENCE_MUST_NOT_SEE.findall(visible_text(name)) == []
