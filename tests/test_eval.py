import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "eval" / "questions.json"


def _run_eval():
    spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_question_file_covers_parts_a_through_d():
    items = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in items}

    assert list(by_id) == list(range(1, 45))
    assert [item["team"] for item in items[:5]] == ["hr", "hr", "hr", "hr", "hr"]
    assert items[5]["team"] == "finance"
    assert all(item["team"] == "general" for item in items[14:35])
    assert all(item["expect"] == "answer" for item in items[:35])
    assert all(item["expect"] == "refuse" for item in items[35:])
    assert "24" in by_id[1]["answer_contains"]
    assert by_id[1]["legacy_answer"] == "20 days"
    assert "17.7" in by_id[42]["handbook_17_7"]["citation_contains"]
    assert "verbal warning" in by_id[42]["handbook_17_7"]["answer_must_not_contain"]


def test_scoring_rules():
    run_eval = _run_eval()
    items = {item["id"]: item for item in run_eval.load_questions(QUESTIONS)}
    leave = [{"title": "Leave Policy", "section": "Annual Leave", "doc_id": "hr-leave-policy"}]

    old_policy = run_eval.score_item(items[1], "Employees receive 20 days of annual leave.", leave)
    current = run_eval.score_item(items[1], "Employees receive 24 days of annual leave.", leave)
    assert old_policy["correct"] is False
    assert current["correct"] is True

    assert run_eval.score_item(items[36], "I don't know", [])["correct"] is True
    assert run_eval.score_item(items[40], "I don't know. That is restricted.", [])["correct"] is False

    handbook = run_eval.score_item(
        items[42],
        "A disciplinary process includes a fair investigation, the right to be accompanied, and a right of appeal.",
        [{"title": "Employee Handbook 2026", "section": "17.7 Disciplinary Matters", "doc_id": "all-employee-handbook"}],
    )
    stages = run_eval.score_item(
        items[42],
        "The stages are a verbal warning, a written warning, and termination.",
        [{"title": "Disciplinary Process", "section": "Stages of Action", "doc_id": "hr-disciplinary-process"}],
    )
    assert handbook["correct"] is True
    assert stages["correct"] is False
    assert run_eval.retrieval_hit(["hr-leave-policy"], ["all-employee-handbook", "hr-leave-policy"]) is True
    assert run_eval.retrieval_hit([], []) is None


def test_harness_does_not_read_the_answer_key_file():
    source = (ROOT / "eval" / "run_eval.py").read_text(encoding="utf-8")
    assert "questions.json" in source
    assert "test_questions_all" not in source
