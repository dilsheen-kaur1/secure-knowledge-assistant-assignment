from src.index import load_index
from src.models import Team
from src.search import search


def test_index_keeps_only_leave_policy_version_two():
    sections, _ = load_index()
    leave = [section for section in sections if section.doc_id == "hr-leave-policy"]

    assert leave
    assert {section.version for section in leave} == {"2.0"}
    assert all("20 days" not in section.text for section in sections)


def test_general_search_hides_hr_leave():
    hits = search("annual leave days", Team.GENERAL)
    snippets = " ".join(hit.snippet for hit in hits)

    assert hits
    assert all(not hit.doc_id.startswith("hr-") for hit in hits)
    assert "24 days" not in snippets


def test_hr_search_returns_current_annual_leave():
    hits = search("annual leave days", Team.HR)

    assert hits[0].title == "Leave Policy"
    assert hits[0].doc_id == "hr-leave-policy"
    assert hits[0].section_heading == "Annual Leave"
    assert "24 days" in hits[0].snippet
    assert all("20 days" not in hit.snippet for hit in hits)


def test_finance_search_for_salary_bands_is_empty():
    assert search("salary bands", Team.FINANCE) == []


def test_general_search_finds_office_hours():
    hits = search("office hours", Team.GENERAL)

    assert any("9:30 to 18:00" in hit.snippet for hit in hits)


def test_snippet_keeps_facts_that_sit_late_in_a_long_section():
    hits = search("What data classification applies to compensation data?", Team.GENERAL)
    section = next(hit for hit in hits if hit.section_heading.startswith("11.5 "))

    assert "compensation" in section.snippet.lower()
    assert "Restricted" in section.snippet


def test_general_search_finds_password_length():
    hits = search("password length", Team.GENERAL)

    assert any("at least 14 characters" in hit.snippet.lower() for hit in hits)
