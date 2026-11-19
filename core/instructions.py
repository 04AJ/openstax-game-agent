"""How to play: the instructions every engine carries in its manifest, checked and filled in.

    "how_to_play": [{"title": "Your goal", "body": "Answer more cards right than the rival in {rounds} rounds."},
                    {"title": "Controls", "body": "Click a card, pick an answer, then click Answer."}]
    "tips":        {"answer": "Answer checks your choice: right scores +{correct_points}.",
                    "pass": "Pass this round skips your turn.", "rival": "The rival then claims a card."}
    "move_names":  {"answer": "Answer", "pass": "Pass this round"}
    "gameplay_loop": "Each round you ... The rival ... Right answers score +{correct_points}."
    "win_condition": "After {rounds} rounds, the higher score wins."

Students learn a game from two kinds of short pop-ups (demo feedback: long instructions went unread):

- `how_to_play` is the startup tutorial, 2 or 3 steps: the goal in one sentence, then the basic
  controls (what to click). Titles up to 40 characters, bodies up to 140.
- `tips` explain the rest while the student plays, each shown once: one per student move type
  (keyed by the type, shown the first time the student makes that move, naming it by its
  button), and optionally one per moment in MOMENTS: `start` (the first turn), `rival` (the
  rival's first turn), `wrong` (the student's first wrong answer: a student event whose data has
  `"correct": false`, as the reference engines log), and `end` (the game is over). Up to 140
  characters each.

Numbers that are rules are placeholders (`{rounds}`), filled from the game's own rules, so a
settings preset that changes them shows the right number. `move_names` names each student move
type the way the screen does. The text describes rules, never content: no textbook answer,
quote, or stage order. A claim-evidence-reasoning step is added when a game's settings turn it
on (`fill`), so engines don't write one.

`gameplay_loop` (two or three sentences: what the student does each round, what the rival does,
how points are scored) and `win_condition` (one sentence: how the game ends and who wins, with
any early end) describe the engine for instructors on the run page. They follow the same rules:
placeholders for RULES numbers, no answers, no out-of-scope terms.

`shape_problems` checks the manifest alone (approval uses it). `instruction_problems` is the full
check the sandbox gates run, with the rules and move types a simulated game showed, and the
example pack's facts. `outdated` tells instructions in the older, longer format (3 to 6 steps of
up to 400 characters, no tips) from none at all: they still play, but a new version needs the
short format.
"""

from __future__ import annotations

import re
from typing import Any

MIN_STEPS, MAX_STEPS = 2, 3
TITLE_MAX, BODY_MAX = 40, 140
TIP_MAX = 140
MOMENTS = ("start", "rival", "wrong", "end")  # optional tips for moments of a game, beside one per move type
LOOP_MAX, WIN_MAX = 600, 300  # characters of gameplay_loop and win_condition
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w])")
QUOTE_WINDOW = 6  # words: a step may not repeat this many consecutive words of a textbook quote
LONG_VALUE = 12  # characters: a fact field value at least this long (a definition, not a term) may not appear


def shape_problems(manifest: dict[str, Any]) -> list[str]:
    """Problems with the manifest's instructions on their own."""
    steps = manifest.get("how_to_play")
    if not isinstance(steps, list) or not steps:
        return [f"the manifest has no how_to_play: write {MIN_STEPS} or {MAX_STEPS} short steps ({{title, body}}): the goal, then the basic controls"]
    problems = []
    if not MIN_STEPS <= len(steps) <= MAX_STEPS:
        problems.append(f"how_to_play has {len(steps)} steps; write {MIN_STEPS} or {MAX_STEPS} (the goal, then the basic controls) and explain the rest in tips")
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict) or not isinstance(step.get("title"), str) or not isinstance(step.get("body"), str):
            problems.append(f"how_to_play step {i} must be an object with a title and a body (strings)")
            continue
        if not step["title"].strip() or len(step["title"]) > TITLE_MAX:
            problems.append(f"how_to_play step {i}: the title must be 1 to {TITLE_MAX} characters")
        if not step["body"].strip() or len(step["body"]) > BODY_MAX:
            problems.append(f"how_to_play step {i}: the body must be 1 to {BODY_MAX} characters (one or two short sentences)")
    names = manifest.get("move_names")
    if not isinstance(names, dict) or not names or not all(isinstance(k, str) and isinstance(v, str) and v.strip() for k, v in names.items()):
        problems.append('the manifest needs move_names: each student move type -> the name the screen gives it, e.g. {"pass": "Pass this round"}')
        names = {}
    tips = manifest.get("tips")
    if not isinstance(tips, dict) or not tips:
        problems.append("the manifest needs tips: one short tip per student move type (keyed by the type), shown the first time the student makes it")
    else:
        for key, text in tips.items():
            if key not in names and key not in MOMENTS:
                problems.append(f"tips has {key!r}, which is neither a move type in move_names nor a moment ({', '.join(MOMENTS)})")
            if not isinstance(text, str) or not text.strip() or len(text) > TIP_MAX:
                problems.append(f"tips[{key!r}] must be 1 to {TIP_MAX} characters (one or two short sentences)")
        for move in names:
            if move not in tips:
                problems.append(f"tips has no tip for the move {move!r}")
    for key, most, what in (
        ("gameplay_loop", LOOP_MAX, "two or three sentences on what happens each round: what the student does, what the rival does, how points are scored"),
        ("win_condition", WIN_MAX, "one sentence on how the game ends and who wins, including any early end"),
    ):
        value = manifest.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"the manifest needs {key}: {what}")
        elif len(value) > most:
            problems.append(f"{key} must be at most {most} characters")
    return problems


def outdated(manifest: dict[str, Any]) -> bool:
    """Instructions in the older format (long steps, no tips): they still play, but approving a
    new version needs the short format (Add instructions rewrites them)."""
    return bool(manifest.get("how_to_play")) and bool(shape_problems(manifest))


def _texts(manifest: dict[str, Any]) -> list[tuple[str, str]]:
    """(where, text) for every piece of instruction text."""
    out = []
    for i, step in enumerate(manifest["how_to_play"], 1):
        out += [(f"how_to_play step {i}", step["title"]), (f"how_to_play step {i}", step["body"])]
    out += [(f"tips[{key!r}]", text) for key, text in (manifest.get("tips") or {}).items()]
    return out + [("gameplay_loop", manifest["gameplay_loop"]), ("win_condition", manifest["win_condition"])]


def instruction_problems(
    manifest: dict[str, Any],
    rules: dict[str, Any],
    move_types: set[str] | list[str],
    concepts: dict[str, Any] | None = None,
    pack: dict[str, Any] | None = None,
) -> list[str]:
    """Every problem with an engine's instructions, given its rules, the student move types its
    games offer, and (to catch answers) the concept map and the example pack."""
    problems = shape_problems(manifest)
    if problems:
        return problems
    names = manifest["move_names"]
    tips = manifest["tips"]
    numbers = {_number(v): k for k, v in rules.items() if _is_number(v) and _number(v) >= 2}

    for where, text in _texts(manifest):
        for key in PLACEHOLDER.findall(text):
            if key not in rules:
                problems.append(f"{where}: {{{key}}} is not a RULES key (RULES has {sorted(rules)})")
        for found in NUMBER.findall(PLACEHOLDER.sub("", text)):
            key = numbers.get(_number(found))
            if key is not None:
                problems.append(f"{where} says {found}, which is RULES[{key!r}]: write {{{key}}} so a settings preset can change it")

    for move in sorted(move_types):
        if move not in names:
            problems.append(f"move_names has no name for the student move {move!r}")
        elif names[move].lower() not in tips.get(move, "").lower():
            problems.append(f"the tip for the move {move!r} doesn't name it by its button, {names[move]!r}")

    if concepts is not None:
        everything = " ".join(t for _, t in _texts(manifest)).lower()
        problems += _answer_problems(everything, concepts, pack)
        from core.validation.validate import scope_pattern

        for term in sorted({m.group(0) for m in scope_pattern(concepts).finditer(everything)}):
            problems.append(f"the instructions mention {term!r}, which is outside this section")
    return list(dict.fromkeys(problems))


def fill_text(text: str, rules: dict[str, Any]) -> str:
    """Placeholders in one text replaced by the rules (unknown ones are left as they are)."""
    return PLACEHOLDER.sub(lambda m: _show(rules[m.group(1)]) if m.group(1) in rules else m.group(0), text)


def fill(steps: list[dict[str, Any]] | None, rules: dict[str, Any], cer: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """The startup steps for one game: placeholders replaced by its rules, plus a short
    claim-evidence-reasoning step when its settings turn that on."""
    def put(text: str) -> str:
        return fill_text(text, rules)

    out = [{"title": put(s["title"]), "body": put(s["body"])} for s in steps or []]
    mode = (cer or {}).get("mode", "off")
    if out and mode != "off":
        least = f"{cer.get('min_chars', 15)}+ characters each"
        if mode == "mandatory":
            body = f"Each answer needs your claim, evidence, and reasoning ({least})."
        else:
            body = f"Add your claim, evidence, and reasoning ({least}) for +{_show(cer.get('bonus', 1))} bonus."
        out.append({"title": "Explain your thinking", "body": body})
    return out


def fill_tips(tips: dict[str, Any] | None, rules: dict[str, Any]) -> dict[str, str]:
    """The tips for one game, placeholders replaced by its rules."""
    return {key: fill_text(text, rules) for key, text in (tips or {}).items() if isinstance(text, str)}


def _answer_problems(text: str, concepts: dict[str, Any], pack: dict[str, Any] | None) -> list[str]:
    facts = concepts.get("facts", [])
    if pack is not None:
        from core.pipeline.builders.base import used_facts

        used = used_facts(pack)
        facts = [f for f in facts if f["id"] in used]
    problems = []
    words = re.findall(r"[a-z0-9']+", text)
    joined = " " + " ".join(words) + " "
    for fact in facts:
        quote = re.findall(r"[a-z0-9']+", fact.get("quote", "").lower())
        for start in range(0, max(0, len(quote) - QUOTE_WINDOW + 1)):
            if f" {' '.join(quote[start:start + QUOTE_WINDOW])} " in joined:
                problems.append(f"the instructions repeat the textbook's words from fact {fact['id']!r}: describe the rules, not the content")
                break
        for value in fact.get("fields", {}).values():
            if isinstance(value, str) and len(value) >= LONG_VALUE and value.lower() in text:
                problems.append(f"the instructions give away an answer from fact {fact['id']!r} ({value!r})")
        items = fact.get("fields", {}).get("items")
        if fact.get("kind") == "ordering" and isinstance(items, list) and _in_order(text, items):
            problems.append(f"the instructions give away the order in fact {fact['id']!r}")
    for name, steps in _sequences(facts).items():
        if _in_order(text, steps):
            problems.append(f"the instructions give away the order of {name!r}")
    return problems


def _sequences(facts: list[dict[str, Any]]) -> dict[str, list[str]]:
    seqs: dict[str, list[tuple[int, str]]] = {}
    for f in facts:
        fields = f.get("fields", {})
        if f.get("kind") == "sequence" and isinstance(fields.get("item"), str):
            seqs.setdefault(fields.get("sequence", ""), []).append((fields.get("position", 0), fields["item"]))
    return {name: [item for _, item in sorted(items)] for name, items in seqs.items()}


def _in_order(text: str, items: list[Any]) -> bool:
    """Two consecutive items of an order appear in that order in the text."""
    names = [str(i).lower() for i in items if len(str(i)) >= 3]
    for a, b in zip(names, names[1:]):
        i = text.find(a)
        if i >= 0 and text.find(b, i + len(a)) >= 0:
            return True
    return False


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return hasattr(value, "numerator") and hasattr(value, "denominator")


def _number(value: Any) -> float:
    return float(value)


def _show(value: Any) -> str:
    if _is_number(value) and float(value) == int(float(value)):
        return str(int(float(value)))
    return str(value)
