import json

from src.models import Team
from src.tools import get_document_section, list_sources, search_knowledge

SHARED = {
    "all-code-of-conduct",
    "all-employee-handbook",
    "all-incident-runbook",
    "all-it-security-handbook",
    "all-office-holiday-list",
}
FINANCE = SHARED | {
    "finance-audit-checklist",
    "finance-budget-approval",
    "finance-expense-policy",
}
HR = SHARED | {
    "hr-disciplinary-process",
    "hr-leave-policy",
    "hr-salary-bands",
}
HR_OR_FINANCE_TITLES = {
    "Leave Policy",
    "Salary Bands and Compensation",
    "Disciplinary Process",
    "Travel and Expense Policy",
    "Budget and Purchase Approval Guideline",
    "Internal Audit Checklist",
}


def _ids(team: Team) -> set[str]:
    sources = list_sources(team)["body"]["sources"]
    return {item["doc_id"] for item in sources}


def test_list_sources_for_each_team():
    general = list_sources(Team.GENERAL)["body"]["sources"]
    finance = list_sources(Team.FINANCE)["body"]["sources"]
    hr = list_sources(Team.HR)["body"]["sources"]

    assert {item["doc_id"] for item in general} == SHARED
    assert {item["doc_id"] for item in finance} == FINANCE
    assert {item["doc_id"] for item in hr} == HR
    assert HR_OR_FINANCE_TITLES.isdisjoint({item["title"] for item in general})
    assert {item["title"] for item in hr if item["doc_id"] == "hr-leave-policy"} == {"Leave Policy"}
    assert all(set(item) == {"title", "doc_id"} for item in general + finance + hr)


def test_hidden_and_missing_sections_return_the_same_json():
    hidden = get_document_section("finance", "hr-salary-bands", "band-structure")
    missing = get_document_section("finance", "does-not-exist", "nope")

    assert hidden == missing
    assert hidden["status"] == "not_found"
    assert hidden["body"] == {"result": "not_found"}
    assert json.dumps(hidden, sort_keys=True) == json.dumps(missing, sort_keys=True)
    encoded = json.dumps(hidden)
    assert "hr-salary-bands" not in encoded
    assert "Salary" not in encoded
    assert "90,000" not in encoded


def test_each_team_can_read_its_own_section_only():
    hr = get_document_section(Team.HR, "hr-salary-bands", "band-structure")
    finance = get_document_section(Team.FINANCE, "finance-expense-policy", "meal-allowance")
    general = get_document_section(Team.GENERAL, "all-office-holiday-list", "office-hours")
    general_salary = get_document_section(Team.GENERAL, "hr-salary-bands", "band-structure")

    assert hr["status"] == "ok"
    assert hr["body"]["title"] == "Salary Bands and Compensation"
    assert hr["body"]["section_heading"] == "Band Structure"
    assert "90,000" in hr["body"]["text"]
    assert "60 USD" in finance["body"]["text"]
    assert "9:30 to 18:00" in general["body"]["text"]
    assert general_salary == get_document_section(Team.FINANCE, "hr-salary-bands", "band-structure")


def test_superseded_leave_policy_is_not_returned():
    current = get_document_section(Team.HR, "hr-leave-policy", "annual-leave")

    assert current["status"] == "ok"
    assert "24 days" in current["body"]["text"]
    assert "20 days" not in current["body"]["text"]
    assert "hr-leave-policy" not in _ids(Team.GENERAL)


def test_search_knowledge_for_each_team():
    hr = search_knowledge(Team.HR, "annual leave days")
    finance = search_knowledge(Team.FINANCE, "salary bands")
    general = search_knowledge(Team.GENERAL, "office hours")

    assert hr["status"] == "ok"
    assert hr["body"]["hits"][0]["doc_id"] == "hr-leave-policy"
    assert "24 days" in hr["body"]["hits"][0]["snippet"]
    assert finance == {"status": "not_found", "body": {"result": "not_found"}}
    assert any("9:30 to 18:00" in hit["snippet"] for hit in general["body"]["hits"])
    assert all(not hit["doc_id"].startswith("hr-") for hit in general["body"]["hits"])
