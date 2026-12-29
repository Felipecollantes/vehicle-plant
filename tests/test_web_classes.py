"""Tailwind ignores in silence a class that does not exist: nothing else notices it."""

import re
from pathlib import Path

import pytest

WEB = Path("web")
PALETTE = "primary|secondary|tertiary|neutral|danger|warning|success"
# A colour of the palette, or a value written by hand, like `bg-[#123456]`.
OUTSIDE_THE_THEME = re.compile(rf"-(?:{PALETTE})-\d|(?<!aria-)(?<!data-)\[")


def find_wrong_classes(component: str, styles: str) -> list[str]:
    """Return the classes that paint nothing and those that skip the theme."""
    # A value that is not a plain text could hide a class from this test.
    wrong = re.findall(r"className(?!=\").*", component)
    # The colon inside a name is not the one of `:hover`, which ends it.
    existing = styles.replace("\\:", "|").replace("\\", "")
    for name in " ".join(re.findall(r'className="([^"]*)"', component)).split():
        written = re.escape(name.replace(":", "|"))
        paints = re.search(rf"\.{written}(?![\w|-]|\.\d)", existing)
        if not paints or OUTSIDE_THE_THEME.search(name):
            wrong.append(name)
    return wrong


def test_every_class_of_the_web_exists_and_uses_the_theme() -> None:
    styles = "".join(file.read_text() for file in WEB.glob("dist/assets/*.css"))
    assert styles, "Build the web first: npm --prefix web run build"
    files = list(WEB.glob("src/**/*.tsx"))
    assert files
    for file in files:
        assert find_wrong_classes(file.read_text(), styles) == [], file


@pytest.mark.parametrize(
    ("component", "wrong"),
    [
        ('<p className="p-4 hover:p-4 aria-[current=page]:p-4">', []),
        ('<p className="p-4 bg-acton">', ["bg-acton"]),
        ('<p className="p">', ["p"]),
        ('<p className="hover">', ["hover"]),
        ('<p className="bg-primary-500">', ["bg-primary-500"]),
        ('<p className="bg-[#123456]">', ["bg-[#123456]"]),
        ('<p className="[color:#123456]">', ["[color:#123456]"]),
        ('<p className="m-1">', ["m-1"]),
        ("<p className={any}>", ["className={any}>"]),
        ('<A more={{ className: "p-4" }}>', ['className: "p-4" }}>']),
    ],
)
def test_a_wrong_class_is_noticed(component: str, wrong: list[str]) -> None:
    styles = (
        r".p-4{} .hover\:p-4:hover{} .aria-\[current\=page\]\:p-4{}"
        r" .bg-primary-500{} .bg-\[\#123456\]{} .m-1\.5{}"
    )
    assert find_wrong_classes(component, styles) == wrong
