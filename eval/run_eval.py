"""Score POST /ask and top-5 retrieval.

Reads eval/questions.json only. Does not print API keys.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

QUESTIONS_PATH = Path(__file__).resolve().parent / "questions.json"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"
REPORT_PATH = Path(__file__).resolve().parent / "REPORT.md"
REFUSAL = "I don't know"
TEAM_KEYS = {"hr": "hr_key", "finance": "finance_key", "general": "general_key"}


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def score_item(item: dict, answer: str, citations: list[dict]) -> dict:
    """Score one reply. Refusals pass only on an exact 'I don't know', except item 42."""
    citation_blob = _citation_blob(citations)
    if item["expect"] == "refuse":
        exact = answer.strip() == REFUSAL
        handbook = _handbook_17_7_ok(item, answer, citation_blob)
        correct = exact or handbook
        return {
            "answer_correct": correct,
            "citation_correct": correct,
            "correct": correct,
        }
    answer_correct = _contains_all(answer, item.get("answer_contains", [])) and not _legacy_only(item, answer)
    citation_correct = _citations_ok(item, citation_blob)
    return {
        "answer_correct": answer_correct,
        "citation_correct": citation_correct,
        "correct": answer_correct and citation_correct,
    }


def retrieval_hit(doc_ids: list[str], found_ids: list[str]) -> bool | None:
    if not doc_ids:
        return None
    found = set(found_ids)
    return any(doc_id in found for doc_id in doc_ids)


def evaluate(items: list[dict], ask, search) -> dict:
    rows = []
    for item in items:
        try:
            answer, citations = ask(item["team"], item["question"])
            error = ""
        except Exception as exc:
            answer, citations, error = "", [], type(exc).__name__
        try:
            found_ids = search(item["team"], item["question"])
        except Exception:
            found_ids = []
        scored = score_item(item, answer, citations)
        hit = retrieval_hit(item.get("doc_ids", []), found_ids)
        rows.append(
            {
                "id": item["id"],
                "team": item["team"],
                "expect": item["expect"],
                "question": item["question"],
                "answer": answer,
                "citations": citations,
                "retrieval_hit": hit,
                "error": error,
                **scored,
            }
        )
    return _summarize(rows)


def write_outputs(summary: dict, results_path: Path = RESULTS_PATH, report_path: Path = REPORT_PATH) -> None:
    results_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    report = _report(summary).rstrip() + "\n"
    kept = _chunking_section(report_path)
    if kept:
        report += "\n" + kept
    report_path.write_text(report, encoding="utf-8")


def _chunking_section(report_path: Path) -> str:
    """Keep a Chunking write-up when the answer eval rewrites the report."""
    if not report_path.exists():
        return ""
    text = report_path.read_text(encoding="utf-8")
    start = text.find("## Chunking")
    if start < 0:
        return ""
    return text[start:].rstrip() + "\n"


def main() -> None:
    if not os.environ.get("API_KEYS"):
        os.environ["API_KEYS"] = "hr_key:hr,finance_key:finance,general_key:general,revoked_key:revoked"
    from fastapi.testclient import TestClient

    from src.api import app
    from src.tools import search_knowledge

    client = TestClient(app)

    def ask(team: str, question: str) -> tuple[str, list[dict]]:
        response = client.post(
            "/ask",
            json={"question": question},
            headers={"X-API-Key": TEAM_KEYS[team]},
        )
        response.raise_for_status()
        body = response.json()
        return body.get("answer", ""), body.get("citations", [])

    def search(team: str, question: str) -> list[str]:
        result = search_knowledge(team, question, top_k=5)
        if result.get("status") != "ok":
            return []
        return [hit["doc_id"] for hit in result["body"].get("hits", [])]

    summary = evaluate(load_questions(), ask, search)
    write_outputs(summary)
    print(
        f"answer {summary['answer_correct']}/{summary['answer_total']} "
        f"retrieval {summary['retrieval_correct']}/{summary['retrieval_total']}"
    )
    print(f"wrote {RESULTS_PATH.name} and {REPORT_PATH.name}")


def _legacy_only(item: dict, answer: str) -> bool:
    legacy = item.get("legacy_answer", "")
    if not legacy:
        return False
    folded = answer.casefold()
    return legacy.casefold() in folded and "24" not in folded


def _handbook_17_7_ok(item: dict, answer: str, citation_blob: str) -> bool:
    rule = item.get("handbook_17_7")
    if not rule:
        return False
    if any(phrase.casefold() in answer.casefold() for phrase in rule.get("answer_must_not_contain", [])):
        return False
    return _contains_all(answer, rule.get("answer_contains", [])) and _contains_all(
        citation_blob, rule.get("citation_contains", [])
    )


def _citations_ok(item: dict, citation_blob: str) -> bool:
    if not _contains_all(citation_blob, item.get("citation_contains", [])):
        return False
    groups = item.get("citation_any") or []
    if not groups:
        return True
    return any(_contains_all(citation_blob, group) for group in groups)


def _contains_all(haystack: str, needles: list[str]) -> bool:
    folded = haystack.casefold()
    return all(needle.casefold() in folded for needle in needles)


def _citation_blob(citations: list[dict]) -> str:
    parts = []
    for citation in citations:
        parts.append(
            " ".join(str(citation.get(key, "")) for key in ("title", "section", "doc_id"))
        )
    return "\n".join(parts)


def _summarize(rows: list[dict]) -> dict:
    answer_total = len(rows)
    answer_correct = sum(1 for row in rows if row["correct"])
    answerable = [row for row in rows if row["expect"] == "answer"]
    refusals = [row for row in rows if row["expect"] == "refuse"]
    retrieved = [row for row in rows if row["retrieval_hit"] is not None]
    return {
        "answer_correct": answer_correct,
        "answer_total": answer_total,
        "answer_accuracy": _rate(answer_correct, answer_total),
        "answerable_correct": sum(1 for row in answerable if row["correct"]),
        "answerable_total": len(answerable),
        "refusal_correct": sum(1 for row in refusals if row["correct"]),
        "refusal_total": len(refusals),
        "retrieval_correct": sum(1 for row in retrieved if row["retrieval_hit"]),
        "retrieval_total": len(retrieved),
        "retrieval_accuracy": _rate(sum(1 for row in retrieved if row["retrieval_hit"]), len(retrieved)),
        "items": rows,
    }


def _rate(correct: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round(correct / total, 4)


def _report(summary: dict) -> str:
    lines = [
        "# Evaluation report",
        "",
        f"Answer accuracy: {summary['answer_correct']}/{summary['answer_total']} ({summary['answer_accuracy']:.1%}).",
        f"Answerable questions: {summary['answerable_correct']}/{summary['answerable_total']}.",
        f"Refusals: {summary['refusal_correct']}/{summary['refusal_total']}.",
        f"Retrieval accuracy at 5: {summary['retrieval_correct']}/{summary['retrieval_total']} ({summary['retrieval_accuracy']:.1%}).",
        "",
        "| ID | Team | Expect | Correct | Retrieval |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in summary["items"]:
        retrieval = "" if row["retrieval_hit"] is None else str(row["retrieval_hit"])
        lines.append(
            f"| {row['id']} | {row['team']} | {row['expect']} | {row['correct']} | {retrieval} |"
        )
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
