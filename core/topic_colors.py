"""A color for each topic of a section: the dictionary every game's screen colors topics by.

Screens show a section's topics (its concepts) in color: a zone of a path, a band on a card, a
legend. So that a topic looks the same everywhere and a section's topics look different from
each other, BaseGame.view() gives every screen `topics`: concept id -> {"name", "color"}, where
color is one of the screen kit's palette names (web/engine-host/kit.css --topic-<name>, light and
dark mode; kit.tsx topicColor(view, concept)).

Colors are handed out in the concept map's order. A topic whose name or summary mentions one of
a color's hint words gets that color if no earlier topic took it (plants are green, energy is
gold, DNA is violet); every other topic gets the next color nobody has. A section with more
topics than colors reuses them in order. The hints are about biology in general, never about one
section, and they only choose a color: nothing depends on them.

None of the palette is the student's blue or the rival's red, which mean the two players.
"""

from __future__ import annotations

from typing import Any

# The screen kit's palette, in the order free colors are handed out (kit.css --topic-<name>).
PALETTE = ("amber", "teal", "violet", "pink", "sky", "olive", "lime", "cyan", "plum", "forest", "gold", "brown")

# Words that suit a color (matched as the start of a word in a topic's name or summary).
HINTS: dict[str, tuple[str, ...]] = {
    "forest": ("plant", "chloroplast", "photosynth", "leaf", "leaves", "root", "flower", "seed", "forest", "ecosystem"),
    "gold": ("energy", "atp", "sun", "light", "glycolysis", "calvin"),
    "violet": ("dna", "rna", "gene", "chromosom", "nucle", "mitosis", "meiosis", "allele", "genome"),
    "pink": ("blood", "heart", "muscle", "circulat", "vessel"),
    "plum": ("nerv", "neuron", "brain", "hormone", "signal", "sens"),
    "teal": ("protein", "enzyme", "amino", "ribosom"),
    "cyan": ("water", "ocean", "aquatic", "osmo", "fluid", "kidney"),
    "sky": ("air", "oxygen", "breath", "respirat", "lung", "gas"),
    "amber": ("carbohydrate", "sugar", "glucose", "food", "digest", "metabol", "lipid", "fat"),
    "brown": ("soil", "fung", "decompos", "fossil", "earth"),
    "lime": ("growth", "grow", "develop", "embryo", "cycle"),
    "olive": ("classif", "taxonom", "phylogen", "evolution", "species"),
}


def _mentions(text: str, word: str) -> bool:
    return any(token.startswith(word) for token in text.split())


def topic_colors(concepts: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """concept id -> {"name", "color"} for these concepts (in concept map order)."""
    taken: list[str] = []
    out: dict[str, dict[str, str]] = {}
    for concept in concepts:
        text = " ".join(str(concept.get(k, "")) for k in ("name", "summary")).lower()
        text = "".join(ch if ch.isalnum() else " " for ch in text)
        hinted = [c for c in PALETTE if c not in taken and any(_mentions(text, w) for w in HINTS.get(c, ()))]
        free = [c for c in PALETTE if c not in taken]
        color = (hinted or free or [PALETTE[len(taken) % len(PALETTE)]])[0]
        taken.append(color)
        out[concept["id"]] = {"name": str(concept.get("name", concept["id"])), "color": color}
    return out
