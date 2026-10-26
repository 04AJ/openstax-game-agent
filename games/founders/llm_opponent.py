"""LLM opponent: Claude picks the opponent's moves and explains the student's crosses.

Each round is one short tool-use conversation. The model has five tools:

    legal_moves          the opponent's legal actions (and trade offers, when one is due)
    simulate_cross       runs a core.genetics adapter; the only source of numbers
    get_learner_profile  the student's prediction record and misconceptions so far
    apply_move           applies one legal move by id; the model never edits game state
    submit_explanation   the structured explanation (core/schema/explanation.schema.json)

Grounding (CLAUDE.md): the system prompt holds every passage of the pack's section, tagged with
its id and is prompt-cached. Every submitted explanation runs through
grounding.check before the student sees it. A rejected explanation gets one retry;
after a second rejection the student sees the scripted template instead.

Fallback: if the API fails, refuses, or the model ends its turn without a legal move,
the scripted opponent takes the turn. The game never depends on the LLM being up.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from string import Template
from typing import TYPE_CHECKING, Any

from core.genetics import ADAPTERS, GeneticsError, run

from .engine import ActionError
from .grounding import check
from .opponent import scripted_turn

if TYPE_CHECKING:
    from .engine import Game
    from .grounding import ExplanationRequest
    from .pack import FoundersPack

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "low"  # turn-based game: keep each round snappy
MAX_REQUESTS = 6  # API calls per round before the scripted opponent takes over
MAX_EXPLANATION_ATTEMPTS = 2  # one try plus one retry
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class OpponentError(RuntimeError):
    """The LLM could not finish its turn; the scripted opponent takes over."""


# --------------------------------------------------------------------------- tools

TOOLS: list[dict[str, Any]] = [
    {
        "name": "legal_moves",
        "description": (
            "List your legal actions this turn. Each has an `id` to pass to apply_move. Breed moves include "
            "`chance`, the adapter-computed probability that the offspring fits the habitat. When a trade offer "
            "is due next round, `trade_offers` lists the animals you may offer the student."
        ),
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "simulate_cross",
        "description": (
            "Cross two parents with the deterministic genetics adapter and return the Punnett square, gametes, "
            "genotype and phenotype distributions, ratios, lethal fraction, and (X-linked genes) results by sex. "
            "This is the only source of numbers you may state."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "gene": {"type": "string", "description": "Gene id, e.g. tail-length."},
                "parent1": {"type": "string", "description": "Genotype like L/l (X-linked males: W/Y)."},
                "parent2": {"type": "string"},
            },
            "required": ["gene", "parent1", "parent2"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_learner_profile",
        "description": (
            "The student's record this game: predictions and how many were right, per-habitat errors in inferring "
            "parent genotypes vs. applying the Punnett square, misconceptions diagnosed, test crosses, and trades."
        ),
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "apply_move",
        "description": (
            "Apply one move by id from legal_moves. An action (breed, recruit, or pass) ends your turn. A trade "
            "offer (trade:N) only picks which animal you offer next round, so choose it before your action. If "
            "you owe the student an explanation, submit it first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"move_id": {"type": "string"}},
            "required": ["move_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "submit_explanation",
        "description": (
            "Show the student your explanation of their cross or test cross. A deterministic checker verifies it "
            "first: citations must be allowed passage ids, every claim must equal the simulate_cross output, every "
            "ratio or probability in `text` must come from that output or a cited passage, and the text must stay "
            "within the textbook section. If it is rejected you get one retry."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "habitat": {"type": "string", "description": "The habitat id given for this explanation."},
                "text": {"type": "string", "description": "Plain-language explanation, at most 700 characters."},
                "citations": {"type": "array", "items": {"type": "string"}, "description": "Passage ids you used."},
                "claims": {
                    "type": "array",
                    "description": "Every number or genotype stated in `text`, as {field, value}.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "field": {"type": "string", "description": "Dotted path into the simulate_cross output."},
                            "value": {"description": "Exactly the value at that path."},
                        },
                        "required": ["field", "value"],
                        "additionalProperties": False,
                    },
                },
                "misconception": {"type": "string", "description": "Misconception id you address, if any."},
            },
            "required": ["habitat", "text", "citations", "claims"],
            "additionalProperties": False,
        },
    },
]

RULES_PROMPT = Template("""\
You are the AI rival in Founders, an educational strategy game built on OpenStax Biology 2e, \
section $section ($title). A student and you each settle a hex island with a \
fictional species, the $species. Each colony is tracked at one gene. A settled colony \
produces supplies only if it shows the phenotype its habitat requires. To settle, a player \
breeds two colonies of the same gene; the student must first predict the offspring.

Each round you do two things, in this order.

1. Explain the student's move, when the round's message says you owe an explanation.
   - Get every number from simulate_cross. Never compute a ratio or probability yourself.
   - Explain only with the textbook passages below, and cite their ids in `citations`. Cite only ids \
from the allowed list given for that explanation.
   - List every ratio, probability, and genotype you state in `claims`, as a dotted path into the \
simulate_cross output and its exact value. For example: {"field": "phenotype_ratio", "value": \
[["long tail", 3], ["short tail", 1]]}, {"field": "parents", "value": ["L/l", "L/l"]}. For an X-linked \
gene use "by_sex.female.phenotype_ratio" and "by_sex.male.phenotype_ratio". Include every claim field \
the round's message marks as required.
   - If the prediction was wrong, say whether the student inferred the parent genotypes wrongly, \
applied the Punnett square wrongly, or both, and correct the diagnosed misconception; set \
`misconception` to its id. If it was right, say so briefly and confirm why.
   - Stay inside section $section. Do not mention $topics.
   - Write at most 700 characters, in plain language. Speak as a friendly but competitive rival: \
"I" for you, "you" for the student. When the student's prediction was wrong, you contest the \
settlement, so say so.

2. Take your turn: call legal_moves and apply exactly one action with apply_move. You may only \
choose moves from that list. Play to win: breeds that settle a habitat earn supplies every round, \
so prefer high `chance`; recruit when you lack a breeding pair; pass only when nothing helps. When \
trade_offers are listed, you may first pick one with apply_move; prefer an animal whose hidden \
allele targets a misconception the student has shown (see get_learner_profile). Never reveal a \
hidden genotype to the student.

You may call several tools in one response. Keep any text outside tool calls to a sentence; the \
student never sees it.
""")


def rules_prompt(pack: FoundersPack) -> str:
    """RULES_PROMPT filled in from the pack: its section, species, and out-of-scope topics."""
    topics = list(pack.out_of_scope_topics)
    listed = topics[0] if len(topics) == 1 else ", ".join(topics[:-1]) + ", or " + topics[-1]
    return RULES_PROMPT.substitute(
        section=pack.section["number"], title=pack.section["title"], species=pack.data["species"]["name"], topics=listed
    )


def system_blocks(pack: FoundersPack) -> list[dict[str, Any]]:
    """Rules plus every passage of the section, tagged with its id. Byte-stable, so it caches."""
    passages = "\n".join(
        f'<passage id="{p["id"]}" heading="{" > ".join(p["heading_path"]) or "Introduction"}">\n{p["text"]}\n</passage>'
        for p in pack.passages.values()
    )
    source = pack.data["license"]["attribution"]
    return [
        {"type": "text", "text": rules_prompt(pack)},
        {
            "type": "text",
            "text": f"<textbook section=\"{pack.section['number']}\" source=\"{source}\">\n{passages}\n</textbook>",
            "cache_control": {"type": "ephemeral"},
        },
    ]


# --------------------------------------------------------------------------- opponent


class LLMOpponent:
    mode = "llm"

    def __init__(
        self,
        pack: FoundersPack,
        client: Any,
        model: str = DEFAULT_MODEL,
        effort: str = DEFAULT_EFFORT,
        max_requests: int = MAX_REQUESTS,
    ):
        self.pack = pack
        self.client = client
        self.model = model
        self.effort = effort
        self.max_requests = max_requests
        self.system = system_blocks(pack)

    def describe(self) -> dict[str, Any]:
        return {"mode": self.mode, "label": "AI rival (Claude)", "model": self.model}

    def play(self, game: Game, owed: ExplanationRequest | None) -> None:
        turn = _Turn(self, game, owed)
        try:
            turn.run()
        except Exception as e:  # any failure (network, auth, refusal, bad output) hands the turn to the script
            turn.error = f"{type(e).__name__}: {e}"
        turn.finish()

    def request(self, messages: list[dict[str, Any]]) -> Any:
        return self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=self.system,
            tools=TOOLS,
            messages=messages,
            output_config={"effort": self.effort},
            cache_control={"type": "ephemeral"},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )


class _Turn:
    """One round of the LLM opponent: explain (if owed), then move."""

    def __init__(self, opponent: LLMOpponent, game: Game, owed: ExplanationRequest | None):
        self.opponent = opponent
        self.game = game
        self.owed = owed
        self.attempts: list[dict[str, Any]] = []
        self.explained = owed is None
        self.moved = False
        self.error: str | None = None
        self.usage: dict[str, int] = {}
        self.requests = 0
        self.tool_calls: list[str] = []

    def run(self) -> None:
        messages: list[dict[str, Any]] = [{"role": "user", "content": self.opening()}]
        while self.requests < self.opponent.max_requests:
            self.requests += 1
            response = self.opponent.request(messages)
            self._count(response)
            if response.stop_reason == "refusal":
                raise OpponentError("the model declined this turn")
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if not tool_uses:
                if response.stop_reason == "max_tokens":
                    raise OpponentError("the response hit max_tokens")
                return  # ended its turn; finish() covers anything left undone
            messages.append({"role": "assistant", "content": response.content})
            results = self.execute(tool_uses)
            if self.moved:
                return
            messages.append({"role": "user", "content": results})
        raise OpponentError(f"no move after {self.opponent.max_requests} requests")

    def finish(self) -> None:
        game = self.game
        if not self.explained:
            game.log_explanation(self.owed, self.owed.template, "fallback", self.attempts)
        if not self.moved:
            reason = self.error or "the AI rival ended its turn without a legal move"
            game._log("system", "opponent_fallback", {"reason": reason})
            scripted_turn(game, source="fallback")
        game._log(
            "system",
            "llm_turn",
            {
                "model": self.opponent.model,
                "requests": self.requests,
                "tools": self.tool_calls,
                "explanation_attempts": len(self.attempts),
                "explanation_fallback": self.owed is not None and not any(not a["problems"] for a in self.attempts),
                "move_fallback": not self.moved,
                "error": self.error,
                "usage": self.usage,
            },
        )

    # ------------------------------------------------------------------- prompt

    def opening(self) -> str:
        game = self.game
        lines = [f"Round {game.round} of {game.rules['rounds']}."]
        if self.owed is None:
            lines.append("You owe no explanation this round.")
        else:
            owed = self.owed
            lines += [
                f"You owe the student an explanation of their {owed.kind.replace('_', ' ')}. What happened:",
                json.dumps(owed.brief, indent=1),
                f"Explanation habitat id: {owed.habitat.id}",
                f"Allowed citations: {json.dumps(sorted(owed.allowed))}",
                f"Required claim fields: {json.dumps(list(owed.required_claims))}",
                "Call simulate_cross for the cross(es) above, then submit_explanation.",
            ]
        lines.append("Then call legal_moves and take your turn with apply_move.")
        if game.trade_moves():
            lines.append("A trade offer is due next round: pick it with apply_move before your action.")
        return "\n".join(lines)

    # ------------------------------------------------------------------- tools

    def execute(self, tool_uses: list[Any]) -> list[dict[str, Any]]:
        """Run the tools; explanations before moves, so the student always reads the explanation first."""
        def order(block: Any) -> tuple[int, bool]:
            rank = {"submit_explanation": 0, "apply_move": 2}.get(block.name, 1)
            return rank, not str((block.input or {}).get("move_id", "")).startswith("trade:")  # trades before actions

        results: dict[str, dict[str, Any]] = {}
        for block in sorted(tool_uses, key=order):
            self.tool_calls.append(block.name)
            try:
                content, is_error = self.call(block.name, dict(block.input or {}))
            except (ActionError, GeneticsError, KeyError, TypeError, ValueError) as e:
                content, is_error = f"Error: {e}", True
            results[block.id] = {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": content if isinstance(content, str) else json.dumps(content),
                **({"is_error": True} if is_error else {}),
            }
        return [results[b.id] for b in tool_uses]

    def call(self, name: str, args: dict[str, Any]) -> tuple[Any, bool]:
        game = self.game
        if name == "legal_moves":
            return {
                "round": game.round,
                "rounds": game.rules["rounds"],
                "supplies": game.supplies,
                "scores": game.scores(),
                "actions": game.opponent_moves(),
                "trade_offers": game.trade_moves(),
            }, False
        if name == "simulate_cross":
            return simulate_cross(game.pack, args["gene"], args["parent1"], args["parent2"]), False
        if name == "get_learner_profile":
            return game.learner_profile(), False
        if name == "apply_move":
            return self.apply(str(args["move_id"]))
        if name == "submit_explanation":
            return self.submit(args)
        return f"Error: no tool named {name!r}", True

    def apply(self, move_id: str) -> tuple[str, bool]:
        if self.moved:
            return "Error: you already took your action this turn.", True
        if move_id.startswith("trade:"):
            self.game.choose_trade(move_id)
            return f"Next round you will offer {move_id}. Now apply your action.", False
        if not self.explained:
            return "Error: submit your explanation of the student's move before you act.", True
        self.game.apply_opponent_move(move_id, "llm")
        self.moved = True
        return "Done. Your turn is over.", False

    def submit(self, explanation: dict[str, Any]) -> tuple[str, bool]:
        if self.owed is None:
            return "Error: you owe no explanation this round.", True
        if self.explained:
            return "Error: this round's explanation is already settled.", True
        problems = check(self.game.pack, self.owed, explanation)
        self.attempts.append({"problems": problems})
        if not problems:
            self.game.log_explanation(self.owed, explanation, "llm", self.attempts)
            self.explained = True
            return "Accepted; the student is reading it now.", False
        listed = "\n".join(f"- {p}" for p in problems)
        if len(self.attempts) < MAX_EXPLANATION_ATTEMPTS:
            return f"Rejected by the grounding check:\n{listed}\nFix exactly these and call submit_explanation once more.", True
        self.game.log_explanation(self.owed, self.owed.template, "fallback", self.attempts)
        self.explained = True
        return f"Rejected again:\n{listed}\nThe student sees the scripted explanation instead. Now take your turn.", True

    def _count(self, response: Any) -> None:
        usage = getattr(response, "usage", None)
        for key in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            value = getattr(usage, key, None)
            if isinstance(value, int):
                self.usage[key] = self.usage.get(key, 0) + value


def simulate_cross(pack: FoundersPack, gene_id: str, parent1: str, parent2: str) -> dict[str, Any]:
    """The adapter output for one cross: exactly what the grounding check compares claims against."""
    if gene_id not in pack.genes:
        raise GeneticsError(f"unknown gene {gene_id!r}; genes are {sorted(pack.genes)}")
    gene = pack.genes[gene_id]
    adapter = next(a.name for a in ADAPTERS.values() if a.operation == "cross" and gene.pattern in a.patterns)
    return run(adapter, gene, parent1=parent1, parent2=parent2)


# --------------------------------------------------------------------------- setup


def llm_unavailable_reason() -> str | None:
    """Why the LLM opponent can't be offered, or None if it can."""
    if os.environ.get("FOUNDERS_LLM", "1") == "0":
        return "The AI rival is turned off (FOUNDERS_LLM=0)."
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return 'The anthropic package is not installed: pip install -e ".[llm]"'
    has_profile = (Path.home() / ".config/anthropic").is_dir()
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or has_profile):
        return "No Anthropic credentials: set ANTHROPIC_API_KEY (or run `ant auth login`) and restart the server."
    return None


def create_llm_opponent(pack: FoundersPack) -> LLMOpponent:
    """Build the LLM opponent from the environment (FOUNDERS_LLM_MODEL, FOUNDERS_LLM_EFFORT)."""
    import anthropic

    client = anthropic.Anthropic(timeout=90.0, max_retries=1)
    return LLMOpponent(
        pack,
        client,
        model=os.environ.get("FOUNDERS_LLM_MODEL", DEFAULT_MODEL),
        effort=os.environ.get("FOUNDERS_LLM_EFFORT", DEFAULT_EFFORT),
    )
