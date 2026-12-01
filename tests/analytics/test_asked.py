"""Recording what a student was asked (core/analytics/asked.py): the prompt on screen and, for a
wrong answer, the right one, found by playing the other legal moves on copies of the game."""

from core.analytics.asked import asked_event, before_answer, prompt_in


class Quiz:
    """A tiny engine that logs answers without saying what was asked (like the library's older engines)."""

    QUESTIONS = [{"id": "q1", "prompt": "Where does blood go after the right atrium?", "choices": ["venules", "right ventricle"], "right": "right ventricle"}]

    def __init__(self):
        self.events, self.i = [], 0

    def view(self):
        q = self.QUESTIONS[self.i]
        moves = [{"type": "answer", "question": q["id"], "choice": c} for c in q["choices"]] + [{"type": "pass"}]
        return {"state": {"question": {k: q[k] for k in ("id", "prompt", "choices")}, "hint": {"prompt": "unrelated"}}, "student_moves": moves}

    def act(self, action):
        if action.get("type") == "pass":
            self.events.append({"seq": len(self.events), "actor": "student", "kind": "pass", "data": {}})
            return
        q = self.QUESTIONS[self.i]
        if action.get("choice") not in q["choices"]:
            raise ValueError("not a choice")
        data = {"question": q["id"], "choice": action["choice"], "correct": action["choice"] == q["right"]}
        self.events.append({"seq": len(self.events), "actor": "student", "kind": "answer", "data": data})


def test_a_wrong_answer_gets_its_prompt_and_the_right_answer():
    game = Quiz()
    action = {"type": "answer", "question": "q1", "choice": "venules"}
    asked = before_answer(game, game.view(), action)
    assert asked == {"prompt": "Where does blood go after the right atrium?", "expected": "right ventricle"}
    assert game.events == []  # only copies were played
    game.act(action)
    assert asked_event(game.events, asked) == {"answer": 0, **asked}


def test_a_right_answer_gets_its_prompt_only_and_other_moves_nothing():
    game = Quiz()
    assert before_answer(game, game.view(), {"type": "answer", "question": "q1", "choice": "right ventricle"}) == {
        "prompt": "Where does blood go after the right atrium?"
    }
    assert before_answer(game, game.view(), {"type": "pass"}) is None
    assert before_answer(game, game.view(), {"type": "answer", "question": "q1", "choice": "nonsense"}) is None


def test_an_engine_without_a_move_list_is_left_alone():
    game = Quiz()
    assert before_answer(game, {"state": {}}, {"type": "answer", "question": "q1", "choice": "venules"}) is None


def test_the_prompt_of_the_named_question_wins():
    view = {"state": {"stage": {"prompt": "First prompt"}, "question": {"id": "q2", "prompt": "The named one"}}}
    assert prompt_in(view, {"question": "q2"}) == "The named one"
    assert prompt_in(view, {"question": "other"}) is None  # two prompts and neither named: no guessing
    assert prompt_in({"state": {"stage": {"prompt": "Only prompt"}}}, {"question": "other"}) == "Only prompt"
    assert prompt_in({"state": {}}, {}) is None


def test_a_fill_in_the_blank_shows_its_sentence():
    view = {"state": {"question": {"id": "fill-1", "before": "Veins have ", "after": " to prevent backflow."}, "route": {"prompt": "elsewhere"}}}
    assert prompt_in(view, {"question": "fill-1"}) == "Veins have ___ to prevent backflow."
