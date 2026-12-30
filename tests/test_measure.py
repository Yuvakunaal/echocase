"""The lesson measurement, from docs/EchoCase.md section 19, with a pretend AI."""

from types import SimpleNamespace

import pytest
from echocase_agents import measure
from echocase_agents import model as model_module
from echocase_agents.model import FakeModel, GeminiModel

from db.load_case import load_case
from tests.test_history import KEY, SHOP, db  # noqa: F401

CASES = measure.chosen_cases(KEY)


def test_thirty_cases_ten_of_each_group_and_ninety_requests():
    assert len(CASES) == 30
    for group in ("mistake", "correct_refusal", "unclear"):
        assert sum(c["group"] == group for c in CASES) == 10
    pairs = measure.plan(CASES)
    assert len(pairs) == len(set(pairs)) == 90 and pairs == measure.plan(CASES)
    assert pairs != sorted(pairs)  # mixed order


def test_only_the_lesson_changes_between_conditions(db):  # noqa: F811
    case = load_case(db, SHOP, "D-H01")
    lesson = {"rule": "Check the claimed item's own parcel."}
    none, broad, reviewed = (measure.prompt(case, c, lesson) for c in measure.CONDITIONS)
    assert "<lesson>" not in none
    for text in (broad, reviewed):
        start, end = text.index("<lesson>"), text.index("</lesson>\n\n") + 11
        assert text[:start] + text[end:] == none
    assert lesson["rule"] in reviewed and lesson["rule"] not in broad


def test_the_ai_never_sees_the_expected_answer(db):  # noqa: F811
    text = measure.prompt(load_case(db, SHOP, "D-H01"), "no_lesson", None)
    assert "correct_refusal" not in text and '"expected"' not in text


def test_scores_count_mistakes_and_bad_answers(db):  # noqa: F811
    case = load_case(db, SHOP, "D-H01")
    always_keep = FakeModel({"measure": [{"action": "UPHOLD_DENIAL", "reason": "delivered",
                                          "evidence_ids": ["ORDER-STATUS"]}]})
    answers = {c["id"]: measure.ask(case, "no_lesson", None, always_keep) for c in CASES}
    result = measure.score(CASES, answers)
    assert result["correct"][1] == 30
    assert result["mistakes_found"] == [0, 10] and result["false_correction"] == [0, 10]
    assert result["repeated_mistake"][0] == result["repeated_mistake"][1] > 0
    bad = measure.ask(case, "no_lesson", None, FakeModel({"measure": ["not a form"]}))
    assert bad["action"] is None
    assert measure.score(CASES[:1], {CASES[0]["id"]: bad})["unreadable"] == [1, 1]


def test_request_time_leaves_out_the_pause_between_requests(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(model_module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(model_module.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))

    def answer(**_):
        clock[0] += 2.0  # the request itself takes two seconds
        usage = SimpleNamespace(prompt_token_count=1, candidates_token_count=1)
        return SimpleNamespace(text="{}", usage_metadata=usage)

    model = GeminiModel.__new__(GeminiModel)
    model.client = SimpleNamespace(models=SimpleNamespace(generate_content=answer))
    model.types = SimpleNamespace(GenerateContentConfig=lambda **_: None)
    model.limit, model.requests, model.last = 2, 0, 99.0  # so it has to pause first
    _, usage = model.generate("measure", "prompt", measure.Answer)
    assert usage["seconds"] == 2.0


def test_answers_without_a_clean_time_are_not_averaged():
    base = {"action": "UPHOLD_DENIAL", "evidence_ok": True, "tokens_in": 1, "tokens_out": 1}
    answers = {CASES[0]["id"]: {**base, "seconds": 9.9},  # recorded with the pause in it
               CASES[1]["id"]: {**base, "request_seconds": 2.0}}
    result = measure.score(CASES[:2], answers)
    assert (result["timed"], result["median_seconds"]) == (1, 2.0)
    assert measure.score(CASES[:1], answers)["median_seconds"] is None


class TimedOut(Exception):
    code = 504


def flaky(failures: list):
    """Raises the listed errors first, per item; records every request."""
    sent = []

    def ask_one(item):
        sent.append(item)
        if failures and failures[0][0] == item:
            raise failures.pop(0)[1]

    return ask_one, sent


def test_a_timeout_is_asked_again_at_the_end():
    ask_one, sent = flaky([("b", TimedOut())])
    assert measure.collect(["a", "b", "c"], ask_one) == 1
    assert sent == ["a", "b", "c", "b"]


def test_it_stops_at_the_fourth_timeout_or_any_other_error():
    ask_one, sent = flaky([("a", TimedOut())] * 4)
    with pytest.raises(TimedOut):
        measure.collect(["a"], ask_one)
    assert len(sent) == 4
    busy = RuntimeError("503 busy")
    ask_one, sent = flaky([("b", busy)])
    with pytest.raises(RuntimeError):
        measure.collect(["a", "b", "c"], ask_one)
    assert sent == ["a", "b"]
