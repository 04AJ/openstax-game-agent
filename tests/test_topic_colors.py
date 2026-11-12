"""The topic colors (core/topic_colors.py): a color for each of a section's topics, the same in every game."""

import json
import re
from pathlib import Path

from core.topic_colors import HINTS, PALETTE, topic_colors

ROOT = Path(__file__).resolve().parents[1]
KIT_CSS = (ROOT / "web/engine-host/kit.css").read_text(encoding="utf-8")
KIT_TSX = (ROOT / "web/engine-host/kit.tsx").read_text(encoding="utf-8")


def concepts(section):
    return json.loads((ROOT / f"packs/concepts/bio2e-{section}.concepts.json").read_text(encoding="utf-8"))["concepts"]


def test_every_topic_of_a_section_gets_its_own_color():
    for section in ("10-2", "12-2"):
        colors = topic_colors(concepts(section))
        assert list(colors) == [c["id"] for c in concepts(section)]  # in concept map order
        assert len({v["color"] for v in colors.values()}) == len(colors) <= len(PALETTE)  # all different
        assert all(v["color"] in PALETTE and v["name"] for v in colors.values())
        assert topic_colors(concepts(section)) == colors  # the same every time


def test_hints_suit_colors_to_topics_and_the_rest_take_free_colors():
    topics = [
        {"id": "a", "name": "Leaves and photosynthesis"},
        {"id": "b", "name": "Making ATP"},
        {"id": "c", "name": "Plant roots"},  # forest is taken: the next free color
        {"id": "d", "name": "Something else"},
    ]
    colors = {k: v["color"] for k, v in topic_colors(topics).items()}
    assert colors["a"] == "forest" and colors["b"] == "gold" and colors["c"] == "amber" and colors["d"] == "teal"
    assert set(HINTS) <= set(PALETTE)


def test_more_topics_than_colors_reuse_them_in_order():
    many = [{"id": f"t{i}", "name": f"Topic {i}"} for i in range(len(PALETTE) + 2)]
    colors = [v["color"] for v in topic_colors(many).values()]
    assert colors[: len(PALETTE)] == list(PALETTE) and colors[len(PALETTE):] == list(PALETTE[:2])


def test_the_kit_has_every_palette_color_in_light_and_dark_mode():
    light = re.search(r":root\s*\{(.*?)\n\}", KIT_CSS, re.S).group(1)
    dark = re.search(r"prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{(.*?)\}", KIT_CSS, re.S).group(1)
    for block in (light, dark):
        assert re.findall(r"--topic-([a-z]+):", block) == list(PALETTE)
    assert 'export const PALETTE = [' + ", ".join(f'"{c}"' for c in PALETTE) + "] as const;" in KIT_TSX
