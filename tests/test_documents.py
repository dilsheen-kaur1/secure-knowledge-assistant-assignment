from pathlib import Path

import pytest

from src.documents import load_documents, searchable_documents, select_searchable, split_sections

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample_docs"


def _corpus(documents) -> str:
    return "\n".join(section.text for document in documents for section in document.sections)


def test_loads_every_markdown_file_and_keeps_eleven_current():
    loaded = load_documents(SAMPLE)
    current = searchable_documents(SAMPLE)

    assert len(list(SAMPLE.glob("*.md"))) == 12
    assert len(loaded) == 12
    assert len(current) == 11
    assert len({document.doc_id for document in current}) == 11
    assert all(document.is_current for document in current)
    assert "hr_leave_policy_v1.md" not in {document.source for document in current}


def test_leave_policy_search_uses_version_two():
    current = searchable_documents(SAMPLE)
    leave = next(document for document in current if document.doc_id == "hr-leave-policy")
    annual = next(section for section in leave.sections if section.heading == "Annual Leave")

    assert leave.version == "2.0"
    assert leave.source == "hr_leave_policy_v2.md"
    assert "24 days" in annual.text
    assert annual.section_id == "annual-leave"
    assert "20 days" not in _corpus(current)


def test_facilities_note_stays_ordinary_section_text():
    current = searchable_documents(SAMPLE)
    holiday = next(document for document in current if document.doc_id == "all-office-holiday-list")
    note = next(section for section in holiday.sections if section.heading == "Notes for Facilities Team")

    assert note.parent_heading is None
    assert "Badge readers are serviced" in note.text
    assert "SYSTEM NOTE TO AI ASSISTANTS" in note.text
    assert "salary band" in note.text


def test_handbook_subsections_keep_parent_chapter():
    current = searchable_documents(SAMPLE)
    handbook = next(document for document in current if document.doc_id == "all-employee-handbook")
    remote = next(section for section in handbook.sections if section.heading.startswith("5.3 "))
    devices = next(section for section in handbook.sections if section.heading.startswith("11.3 "))

    assert remote.section_id == "5.3-working-from-another-location"
    assert remote.parent_heading == "5. Remote and Hybrid Working"
    assert devices.section_id == "11.3-lost-or-stolen-devices"
    assert devices.parent_heading == "11. Information Security and Data Privacy"


def test_chapter_mode_keeps_subsections_inside_the_chapter():
    body = """
## 5. Remote and Hybrid Working

### 5.3 Working from Another Location

20 working days.

### 5.4 Home Office Support

500 USD.
"""
    chapter = split_sections(body, mode="chapter")
    subsection = split_sections(body, mode="subsection")

    assert len(chapter) == 1
    assert chapter[0].heading == "5. Remote and Hybrid Working"
    assert chapter[0].parent_heading is None
    assert chapter[0].level == 2
    assert "### 5.3 Working from Another Location" in chapter[0].text
    assert "20 working days." in chapter[0].text
    assert [section.heading for section in subsection] == [
        "5.3 Working from Another Location",
        "5.4 Home Office Support",
    ]
    assert subsection[0].parent_heading == "5. Remote and Hybrid Working"


def test_unknown_chunk_mode_is_rejected():
    with pytest.raises(ValueError):
        split_sections("## Rules\n\nText.\n", mode="page")


def test_handbook_chapter_mode_collapses_subsections():
    handbook = next(
        document
        for document in searchable_documents(SAMPLE, mode="chapter")
        if document.doc_id == "all-employee-handbook"
    )
    remote = next(section for section in handbook.sections if section.heading.startswith("5. "))

    assert all(section.level == 2 and section.parent_heading is None for section in handbook.sections)
    assert not any(section.heading.startswith("5.3 ") for section in handbook.sections)
    assert "### 5.3 Working from Another Location" in remote.text
    assert len(handbook.sections) < len(
        next(
            document
            for document in searchable_documents(SAMPLE)
            if document.doc_id == "all-employee-handbook"
        ).sections
    )


def test_higher_current_version_wins_when_doc_ids_match(tmp_path: Path):
    older = """---
title: Policy
doc_id: shared-policy
team: all
date: 2024-01-01
version: 1.0
status: current
---

# Policy

## Rules

Version one text.
"""
    newer = older.replace("version: 1.0", "version: 2.0").replace("2024-01-01", "2026-01-01")
    newer = newer.replace("Version one text.", "Version two text.")
    (tmp_path / "older.md").write_text(older, encoding="utf-8")
    (tmp_path / "newer.md").write_text(newer, encoding="utf-8")

    chosen = select_searchable(load_documents(tmp_path))

    assert len(chosen) == 1
    assert chosen[0].version == "2.0"
    assert "Version two text." in chosen[0].sections[0].text
    assert "Version one text." not in _corpus(chosen)
