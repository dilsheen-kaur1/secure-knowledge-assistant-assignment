import hmac
import os

from src.models import Team

REVOKED = "revoked"

# key -> Team, or None when the key is revoked
ApiKeys = dict[str, Team | None]


def parse_api_keys(raw: str) -> ApiKeys:
    """Parse 'key:team,key:team' into a key table. Team 'revoked' marks a rejected key."""
    keys: ApiKeys = {}
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        key, sep, team = entry.rpartition(":")
        key, team = key.strip(), team.strip().lower()
        if not sep or not key:
            raise ValueError("API_KEYS entries must look like key:team")
        if team == REVOKED:
            keys[key] = None
        else:
            try:
                keys[key] = Team(team)
            except ValueError:
                raise ValueError(f"Unknown team in API_KEYS: {team!r}") from None
    if not keys:
        raise ValueError("API_KEYS is empty")
    return keys


def load_api_keys() -> ApiKeys:
    raw = os.environ.get("API_KEYS")
    if not raw:
        raise RuntimeError("API_KEYS is not set. Copy .env.example to .env.")
    return parse_api_keys(raw)


def resolve_team(api_key: str | None, keys: ApiKeys) -> Team | None:
    """Return the team for a valid key, else None (missing, unknown or revoked).

    The team comes only from the key. Every stored key is compared in constant
    time, with no early exit, so timing does not reveal which keys exist.
    """
    candidate = (api_key or "").encode("utf-8")
    team: Team | None = None
    for stored_key, stored_team in keys.items():
        if hmac.compare_digest(candidate, stored_key.encode("utf-8")):
            team = stored_team
    return team
