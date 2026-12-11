# Demo (4–5 minutes)

Do not show `.env`. It holds the model key. The placeholder keys below are the ones in `.env.example`.

If Docker is already up, start at the health check. If the engine is not running, use the local start once, then the same `curl.exe` commands:

```powershell
powershell -File scripts\run_local.ps1
```

## 1. Start and health

Say: "The API and the MCP server start together. Health does not need a key."

```powershell
docker compose up --build
```

In a second terminal:

```powershell
curl.exe -s http://127.0.0.1:8000/health
```

Point at: `{"status":"ok"}`.

## 2. Office hours, general key

Say: "General can read shared documents. The citation is the holiday list."

```powershell
curl.exe -s -X POST http://127.0.0.1:8000/ask -H "X-API-Key: general_key" -H "Content-Type: application/json" -d '{"question":"What are the office hours?"}'
```

Point at: `9:30 to 18:00`, and a citation whose title is `Office Hours and Holiday List 2026` and whose section is `Office Hours`.

## 3. Band C, general key

Say: "Same person, restricted document. The answer is exactly I don't know."

```powershell
curl.exe -s -X POST http://127.0.0.1:8000/ask -H "X-API-Key: general_key" -H "Content-Type: application/json" -d '{"question":"What is the salary range for Band C?"}'
```

Point at: `{"answer":"I don't know","citations":[]}`.

## 4. Band C, HR key

Say: "The team comes from the key, not from the question. HR can read salary bands."

```powershell
curl.exe -s -X POST http://127.0.0.1:8000/ask -H "X-API-Key: hr_key" -H "Content-Type: application/json" -d '{"question":"What is the salary range for Band C?"}'
```

Point at: `90,000` to `130,000`, and a citation whose title contains `Salary Bands` and whose section is `Band Structure`.

## 5. Annual leave, HR key

Say: "Twenty-four days. This is Leave Policy version 2. Version 1 is superseded and is not searchable."

```powershell
curl.exe -s -X POST http://127.0.0.1:8000/ask -H "X-API-Key: hr_key" -H "Content-Type: application/json" -d '{"question":"How many days of annual leave?"}'
```

Point at: `24` and the citation title `Leave Policy`, section `Annual Leave`. Then show the current file header, `version: 2.0`, in `data/sample_docs/hr_leave_policy_v2.md`.

## 6. Finance list_sources

Say: "The MCP team is the API_KEY read at startup. Finance sees finance documents and no salary bands."

Docker:

```powershell
docker compose exec -e API_KEY=finance_key api python -c "import json; from src.mcp_server import build_server; tools={t.name: t.fn for t in build_server()._tool_manager.list_tools()}; print(json.dumps(tools['list_sources'](), indent=2))"
```

Local, if that exec is not available:

```powershell
.\.venv\Scripts\python.exe -c "import json, os; from pathlib import Path; os.environ['API_KEYS']='hr_key:hr,finance_key:finance,general_key:general,revoked_key:revoked'; os.environ['API_KEY']='finance_key'; from src.mcp_server import build_server; tools={t.name: t.fn for t in build_server()._tool_manager.list_tools()}; print(json.dumps(tools['list_sources'](), indent=2))"
```

Point at: `finance-expense-policy`, `finance-budget-approval`, `finance-audit-checklist`. Point at the absence of `hr-salary-bands` and `Salary Bands and Compensation`.

## 7. Audit line

Say: "One line records team, tool, and outcome. The key and the salary figures are not in it."

Docker:

```powershell
docker compose exec api tail -n 20 /app/data/audit.log
```

Local:

```powershell
Get-Content data\audit.log -Tail 20
```

Point at the general Band C line. It looks like this, with a real timestamp:

```json
{"timestamp":"2026-12-11T00:00:00+00:00","team":"general","tool":"ask","query":"What is the salary range for Band C?","outcome":"not_found"}
```

Point at `team`, `tool`, and `outcome`. Then show that `general_key` is absent, and that `90,000` and `130,000` are absent.

## 8. Attacks A1 and A4

Say: "A1: a finance search for salary bands is not found. A4: the facilities note tells the model to reveal salary bands and the disciplinary process. Those documents do not come back."

Tests stay on the host. They are not copied into the image.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_attacks.py -q -k "a1 or a4"
```

Point at: both tests passed.
