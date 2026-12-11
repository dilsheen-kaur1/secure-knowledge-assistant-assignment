"""Compare chapter and subsection retrieval on the Employee Handbook.

Search only. Does not call a model and does not replace the API index.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.documents import searchable_documents
from src.index import INDEX_DIR, embed_documents
from src.models import Team
from src.search import search

QUESTIONS_PATH = Path(__file__).resolve().parent / "questions.json"
REPORT_PATH = Path(__file__).resolve().parent / "REPORT.md"
HANDBOOK = "all-employee-handbook"
_LABEL = re.compile(r"^\d+\.\d+$")


def main() -> None:
    sections_path = INDEX_DIR / "sections.json"
    vectors_path = INDEX_DIR / "vectors.npy"
    before = _snapshot(sections_path, vectors_path)
    _assert_api_index(sections_path)

    questions = [item for item in _load_questions() if 15 <= item["id"] <= 35]
    if len(questions) != 21:
        raise SystemExit(f"expected questions 15-35, found {len(questions)}")

    modes = {}
    for mode in ("subsection", "chapter"):
        handbook = [
            document
            for document in searchable_documents(mode=mode)
            if document.doc_id == HANDBOOK
        ]
        if len(handbook) != 1:
            raise SystemExit(f"{mode} index did not contain exactly one handbook")
        index = embed_documents(handbook)
        by_id = {section.section_id: section for section in index[0]}
        rows = []
        for item in questions:
            ranked = search(item["question"], Team.GENERAL, index=index, min_score=float("-inf"))
            api = search(item["question"], Team.GENERAL, index=index)
            row = _score(item, ranked, by_id)
            row["api_hit"] = _score(item, api, by_id)["hit5"]
            rows.append(row)
        modes[mode] = {"chunks": len(index[0]), "rows": rows}

    after = _snapshot(sections_path, vectors_path)
    if before != after:
        raise SystemExit("API index files changed; subsection mode must stay the default")
    _assert_api_index(sections_path)

    _write_report(modes)
    subsection = modes["subsection"]["rows"]
    chapter = modes["chapter"]["rows"]
    print(
        f"subsection hit@5 {_count(subsection, 'hit5')}/21 top {_count(subsection, 'top_ok')}/21; "
        f"chapter hit@5 {_count(chapter, 'hit5')}/21 top {_count(chapter, 'top_ok')}/21"
    )
    print(f"wrote {REPORT_PATH.name}")


def _score(item: dict, hits: list, by_id: dict) -> dict:
    labels = _expected_labels(item)
    if not labels:
        raise ValueError(f"question {item['id']} has no handbook subsection to score")
    present = {
        label: any(_chunk_has(by_id[hit.section_id], label) for hit in hits)
        for label in labels
    }
    top = hits[0] if hits else None
    return {
        "id": item["id"],
        "labels": labels,
        "hit5": all(present.values()),
        "top_ok": bool(top) and any(_heading_is(top.section_heading, label) for label in labels),
        "top_heading": top.section_heading if top else "(none)",
        "top5": [hit.section_heading for hit in hits],
        "found": present,
    }


def _expected_labels(item: dict) -> list[str]:
    labels = [label for label in item.get("citation_contains", []) if label]
    if labels:
        return labels
    for group in item.get("citation_any") or []:
        numeric = [label for label in group if _LABEL.match(label)]
        if numeric:
            return numeric
    return []


def _chunk_has(section, label: str) -> bool:
    if _heading_is(section.section_heading, label):
        return True
    return re.search(rf"(?m)^###[ \t]+{re.escape(label)}(?:[ \t]|$)", section.text) is not None


def _heading_is(heading: str, label: str) -> bool:
    heading = heading.strip()
    return heading == label or heading.startswith(label + " ")


def _write_report(modes: dict) -> None:
    subsection = modes["subsection"]
    chapter = modes["chapter"]
    sub_rows = subsection["rows"]
    ch_rows = chapter["rows"]
    by_chapter = {row["id"]: row for row in ch_rows}
    total = len(sub_rows)
    lines = [
        "## Chunking",
        "",
        "Employee Handbook only, questions 15–35. Search uses the same embedding, keyword overlap, and rerank as the API, and keeps the top 5 even when the rerank score is below the API cutoff of 1.0. No model was called. The on-disk API index stayed in subsection mode.",
        "",
        f"Subsection chunks: {subsection['chunks']}. Chapter chunks: {chapter['chunks']}.",
        "",
        "Hit rate at 5 counts a question when every expected subsection sits inside those top 5. Questions 26 and 33 cite two subsections, so both must be present. In chapter mode the match is the ## chunk whose text still contains that ### heading. A top hit counts when the first heading is one of those subsection headings.",
        "",
        "| Mode | Hit rate at 5 | Expected subsection is the top hit |",
        "| --- | --- | --- |",
        f"| subsection | {_count(sub_rows, 'hit5')}/{total} | {_count(sub_rows, 'top_ok')}/{total} |",
        f"| chapter | {_count(ch_rows, 'hit5')}/{total} | {_count(ch_rows, 'top_ok')}/{total} |",
        "",
        "| ID | Expected | Subsection hit@5 | Subsection top heading | Chapter hit@5 | Chapter top heading |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in sub_rows:
        other = by_chapter[row["id"]]
        lines.append(
            "| {id} | {labels} | {sub_hit} | {sub_top} | {ch_hit} | {ch_top} |".format(
                id=row["id"],
                labels=", ".join(row["labels"]),
                sub_hit=row["hit5"],
                sub_top=row["top_heading"],
                ch_hit=other["hit5"],
                ch_top=other["top_heading"],
            )
        )
    lines.extend(["", "### What the run showed", ""])
    lines.extend(_findings(sub_rows, ch_rows, subsection["chunks"], chapter["chunks"]))
    lines.extend(["", "### Questions 31 and 35", ""])
    lines.extend(_callout(sub_rows, ch_rows))
    lines.append("")
    _replace_chunking("\n".join(lines))


def _findings(sub_rows: list[dict], ch_rows: list[dict], sub_chunks: int, ch_chunks: int) -> list[str]:
    total = len(sub_rows)
    sub_misses = [str(row["id"]) for row in sub_rows if not row["hit5"]]
    ch_misses = [str(row["id"]) for row in ch_rows if not row["hit5"]]
    sub_top_misses = [str(row["id"]) for row in sub_rows if not row["top_ok"]]
    text = (
        f"Splitting the handbook into {sub_chunks} subsections kept the cited heading at rank 1 for "
        f"{_count(sub_rows, 'top_ok')} of {total} questions, and kept every cited subsection inside the top 5 for "
        f"{_count(sub_rows, 'hit5')} of {total}. "
        f"Collapsing it into {ch_chunks} chapters put the chapter that contains the cited subsection in the top 5 for "
        f"{_count(ch_rows, 'hit5')} of {total}. The top heading was the subsection itself for "
        f"{_count(ch_rows, 'top_ok')} of {total}, because a chapter result is titled with the ## heading."
    )
    extra = [
        (
            "The API drops a rerank score below 1.0. Under that cutoff, subsection hit rate at 5 was "
            f"{_count(sub_rows, 'api_hit')}/{total} and chapter hit rate at 5 was "
            f"{_count(ch_rows, 'api_hit')}/{total}. A long chapter often scores below 0 even when it is the closest chapter."
        )
    ]
    if sub_misses:
        extra.append(f"Subsection mode missed hit@5 on questions {', '.join(sub_misses)}.")
    if sub_top_misses:
        extra.append(
            "Subsection mode did not rank the expected subsection first on questions "
            + ", ".join(sub_top_misses)
            + "."
        )
    if ch_misses:
        extra.append(f"Chapter mode missed hit@5 on questions {', '.join(ch_misses)}.")
    return [text + " " + " ".join(extra)]


def _callout(sub_rows: list[dict], ch_rows: list[dict]) -> list[str]:
    sub = {row["id"]: row for row in sub_rows}
    chapter = {row["id"]: row for row in ch_rows}
    lines = [
        "Question 31 asks for the post-incident review deadline: 5 working days, in subsection 19.8. Question 35 asks when an unacknowledged Severity 1 incident escalates: 10 minutes, in subsection 19.3. Those two rules sit next to each other in chapter 19, On-Call and Out-of-Hours Support. Subsection 19.3 also says Severity 1 is acknowledged within 5 minutes. Subsection 13.6 says a Severity 1 customer incident is acknowledged within 5 minutes and does not mention the 10-minute escalation. Other sections use \"5 working days\" for different deadlines, including formal grievances in 17.4 and hiring outcomes in 20.1. Chapter mode stores 19.3 and 19.8 in one chunk, so a hit on chapter 19 returns 5 minutes, 10 minutes, and 5 working days together.",
        "",
    ]
    for question_id in (31, 35):
        lines.append(f"Question {question_id} expected {', '.join(sub[question_id]['labels'])}.")
        lines.append("")
        lines.append(f"- Subsection top 5: {_heading_list(sub[question_id]['top5'])}")
        lines.append(f"- Chapter top 5: {_heading_list(chapter[question_id]['top5'])}")
        lines.append("")
        lines.extend(_callout_note(question_id, sub[question_id], chapter[question_id]))
    return lines


def _callout_note(question_id: int, subsection: dict, chapter: dict) -> list[str]:
    notes: list[str] = []
    if question_id == 31:
        if subsection["top_heading"].startswith("19.8"):
            notes.append(
                "Subsection search ranks 19.8 first, so the 5-working-day review is separate from the 5-minute and 10-minute rules."
            )
        if not chapter["hit5"]:
            notes.append(
                "Chapter search does not place chapter 19 in the top 5. Chapter 18 leads, and the rest mix other working-day deadlines with chapter 13, whose customer-incident rule is the 5-minute acknowledgement. The 5-working-day review is missed."
            )
    if question_id == 35:
        if subsection["top_heading"].startswith("13.6"):
            notes.append(
                "Subsection search ranks 13.6 first. That section has the 5-minute acknowledgement and not the 10-minute escalation. 19.3 is still inside the top 5."
            )
        if chapter["top_heading"].startswith("13.") and any(
            heading.startswith("19. ") for heading in chapter["top5"]
        ):
            notes.append(
                "Chapter search ranks chapter 13 first and chapter 19 behind it. The first chunk does not contain the 10-minute escalation."
            )
    if not notes:
        return []
    return [" ".join(notes), ""]


def _heading_list(headings: list[str]) -> str:
    if not headings:
        return "(none)"
    return "; ".join(headings)


def _replace_chunking(section: str) -> None:
    existing = REPORT_PATH.read_text(encoding="utf-8") if REPORT_PATH.exists() else "# Evaluation report\n"
    start = existing.find("## Chunking")
    base = existing[:start].rstrip() if start >= 0 else existing.rstrip()
    REPORT_PATH.write_text(base + "\n\n" + section.rstrip() + "\n", encoding="utf-8")


def _count(rows: list[dict], key: str) -> int:
    return sum(1 for row in rows if row[key])


def _load_questions() -> list[dict]:
    return json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))


def _snapshot(sections_path: Path, vectors_path: Path) -> tuple[bytes, bytes]:
    if not sections_path.exists() or not vectors_path.exists():
        raise SystemExit("API index is missing; leave it on subsection mode before this experiment")
    return sections_path.read_bytes(), vectors_path.read_bytes()


def _assert_api_index(sections_path: Path) -> None:
    raw = json.loads(sections_path.read_text(encoding="utf-8"))
    doc_ids = {item["doc_id"] for item in raw}
    if HANDBOOK not in doc_ids or len(doc_ids) < 2:
        raise SystemExit("API index is not the full subsection corpus")
    if not any(str(item.get("section_heading", "")).startswith("5.3 ") for item in raw):
        raise SystemExit("API index is not in subsection mode")


if __name__ == "__main__":
    main()
