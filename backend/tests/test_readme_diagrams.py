"""README diagrams: committed SVGs match the generator, have a fixed size and show no word readers must not see."""

import importlib.util
import re

import pytest

from copilot.config import REPO_ROOT

TOOLS = REPO_ROOT / "docs" / "tools"
ASSETS = REPO_ROOT / "docs" / "assets"
THEMES = ("light", "dark")
NAMES = ("agent-flow", "vector-search", "sharding")
WORDS_READERS_MUST_NOT_SEE = re.compile(r"challenge|banca|pitch|valter|ravis|twilio|\b20\d\d\b", re.IGNORECASE)


def generator():
    spec = importlib.util.spec_from_file_location("build_readme_diagrams", TOOLS / "build_readme_diagrams.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def committed(name: str, theme: str) -> str:
    return (ASSETS / f"{name}-{theme}.svg").read_text(encoding="utf-8")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("name", NAMES)
def test_committed_svg_is_what_the_generator_builds(name, theme):
    module = generator()
    assert committed(name, theme) == module.DIAGRAMS[name](module.theme(theme))


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("name", NAMES)
def test_svg_has_a_fixed_size_so_github_draws_it_full_width(name, theme):
    root = committed(name, theme).split(">", 1)[0]
    assert re.search(r'width="\d+"', root) and re.search(r'height="\d+"', root)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("name", NAMES)
def test_svg_shows_no_word_readers_must_not_see(name, theme):
    visible = " ".join(re.findall(r">([^<]+)<", committed(name, theme)))
    assert WORDS_READERS_MUST_NOT_SEE.findall(visible) == []


def test_the_sharding_diagram_says_it_is_not_implemented():
    assert "NOT IMPLEMENTED" in committed("sharding", "light")
