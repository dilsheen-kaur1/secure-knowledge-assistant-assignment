import pytest

from src.config import load_api_keys, parse_api_keys, resolve_team
from src.models import Team

RAW = "hr_key:hr,finance_key:finance,general_key:general,revoked_key:revoked"


@pytest.fixture
def keys():
    return parse_api_keys(RAW)


def test_valid_keys_resolve_to_their_team(keys):
    assert resolve_team("hr_key", keys) == Team.HR
    assert resolve_team("finance_key", keys) == Team.FINANCE
    assert resolve_team("general_key", keys) == Team.GENERAL


def test_revoked_key_is_rejected(keys):
    assert resolve_team("revoked_key", keys) is None


@pytest.mark.parametrize("bad", [None, "", "unknown_key", "HR_KEY", "hr_key "])
def test_missing_or_unknown_key_is_rejected(keys, bad):
    assert resolve_team(bad, keys) is None


def test_load_api_keys_reads_environment(monkeypatch):
    monkeypatch.setenv("API_KEYS", RAW)
    assert resolve_team("hr_key", load_api_keys()) == Team.HR


def test_load_api_keys_requires_environment(monkeypatch):
    monkeypatch.delenv("API_KEYS", raising=False)
    with pytest.raises(RuntimeError):
        load_api_keys()


@pytest.mark.parametrize("raw", ["hr_key", "hr_key:admin", ":hr", ""])
def test_malformed_api_keys_fail_loudly(raw):
    with pytest.raises(ValueError):
        parse_api_keys(raw)
