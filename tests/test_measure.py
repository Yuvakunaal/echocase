"""The lesson measurement, from docs/EchoCase.md section 19, with a pretend AI."""

from echocase_agents import measure
from echocase_agents.model import FakeModel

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
