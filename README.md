# Secure Knowledge Assistant

An assistant that answers employee questions from company policy documents and cites the document and section behind every answer. The caller's API key selects the team on the server (HR, finance, or general). A user only sees content that team may read. A missing document and a restricted document both come back as not found, and the agent answers those with exactly `I don't know`. The same tools are exposed as an MCP server and as `POST /ask`.

## Architecture

A browser or app sends `POST /ask` with header `X-API-Key`. The API resolves the team from that key, then runs a LangGraph agent. The agent calls `search_knowledge`, which reads an index already filtered to that team. The MCP server registers the same three tools. It reads `API_KEY` once at startup and does not accept a team or a key on the tool calls.

`GET /health` returns `{"status":"ok"}` and does not check a key.

```mermaid
flowchart TD
  caller[Browser or app] -->|POST /ask| auth[Resolve team from X-API-Key]
  mcp[MCP server] -->|API_KEY fixed at startup| tools
  auth -->|missing, unknown, or revoked| denied[401 unauthorized]
  auth -->|hr, finance, or general| retrieve[Retrieve]
  tools[search_knowledge, get_document_section, list_sources] --> index[Index filtered by team before scoring]
  retrieve --> index
  retrieve --> route{Hits exist, best score below 4.0, and not rewritten yet?}
  route -->|yes, once| rewrite[Rewrite the question into a search query]
  rewrite --> retrieve
  route -->|no hits| refuse["Answer: I don't know, citations empty"]
  route -->|otherwise| answer[Answer from the snippets only]
  answer -->|model replies I don't know| refuse
  answer -->|otherwise| cited[Answer plus citations from the hits]
```

Retrieve never calls the model. Zero hits skip the rewrite and skip the model. A weak best hit (rerank score under 4.0) is rewritten once, then retrieved again, then answered even if the new hit is still weak. Search embeds with `all-MiniLM-L6-v2`, mixes cosine similarity (0.7) with keyword overlap (0.3), reranks the top 20 with `cross-encoder/ms-marco-MiniLM-L-6-v2`, and drops scores below 1.0. The model is Gemini when `GEMINI_API_KEY` or `GOOGLE_API_KEY` is set, otherwise Anthropic, otherwise OpenAI. With no model key, generation raises `ModelConfigError`. A refusal still does not need a model.

## MCP tools

| Tool | Returns |
| --- | --- |
| `search_knowledge(query, top_k=5)` | `status: ok` and `hits` (title, doc_id, section_id, section_heading, parent_heading, score, snippet), or `status: not_found` and `{"result":"not_found"}` |
| `get_document_section(doc_id, section_id)` | `status: ok` and title, section_heading, text, or the same not-found body |
| `list_sources()` | `status: ok` and `sources` of `{title, doc_id}`, sorted by doc_id |

A missing, unknown, or revoked MCP key returns `{"status":"unauthorized","detail":"unauthorized"}` for every tool.

## How the API key selects the team

`API_KEYS` is a comma-separated list of `key:team` pairs. Teams are `hr`, `finance`, and `general`. The team `revoked` stores the key as rejected. `resolve_team` compares the presented key with every stored key using `hmac.compare_digest` and takes the team from the matching entry. The question text is never used. HR can read documents marked `hr` or `all`. Finance can read `finance` or `all`. General can read `all` only. That filter runs before any score is computed. The placeholder keys in `.env.example` are `hr_key`, `finance_key`, `general_key`, and `revoked_key`.

## Restricted and missing documents

`get_document_section` walks the current catalog and checks permission on every section. A document the team cannot read and an id that does not exist both return `{"status":"not_found","body":{"result":"not_found"}}`. That body does not include the requested id, the title, or the text. Search with no allowed hit uses the same not-found result. `POST /ask` then returns `{"answer":"I don't know","citations":[]}`.

## Why Leave Policy v1 is not searchable

Only documents whose status is exactly `current` are indexed. Leave Policy v1 has doc_id `hr-leave-policy` and status `superseded by version 2.0`, so it is dropped. v2 is current. If two current files share a doc_id, the higher numeric version is kept. v1's "20 days" is therefore not in the index; v2's "24 days" is.

## Audit log

Each tool call and each `POST /ask` appends one JSON line to `data/audit.log`: `timestamp`, `team`, `tool`, `query` (first 200 characters), and `outcome` (`ok`, `not_found`, `unauthorized`, or `error`). The line does not store the API key, the model key, or document text. An unknown team label is stored as `anonymous`.

## Chunking

The API index uses subsection mode: splits on `##` and `###`, and a `###` chunk keeps its parent `##` heading. Chapter mode, used only in the comparison, splits on `##` and leaves `###` text inside the chapter. The handbook comparison in `eval/REPORT.md` (questions 15–35, search only, no model) scored 196 subsection chunks against 27 chapter chunks:

| Mode | Hit rate at 5 | Expected subsection is the top hit |
| --- | --- | --- |
| subsection | 21/21 | 17/21 |
| chapter | 19/21 | 0/21 |

Under the API cutoff of 1.0, subsection stayed 21/21 and chapter fell to 5/21. Subsection mode missed rank 1 on questions 22, 27, 33, and 35. Chapter mode missed hit@5 on 31 and 33. Questions 31 and 35 are the nearby-number case: 19.8 is a review within 5 working days, 19.3 escalates an unacknowledged Severity 1 after 10 minutes and also says acknowledge within 5 minutes, and 13.6 only has the 5-minute acknowledgement. Subsection search ranks 19.8 first for question 31 and still keeps 19.3 inside the top 5 for question 35. Chapter 19 is absent from question 31's top 5.

## Run with Docker

1. Copy the example env file and set `GEMINI_API_KEY`. Do not commit `.env`.

   ```powershell
   copy .env.example .env
   ```

2. Start the API and the MCP server. Both are published on localhost only.

   ```bash
   docker compose up --build
   ```

   The API listens on `http://127.0.0.1:8000`. The MCP server listens on `http://127.0.0.1:8001/mcp` (streamable HTTP). Its team comes from `API_KEY` in `.env`.

3. Check health:

   ```bash
   curl http://127.0.0.1:8000/health
   ```

4. Ask a question as the general team. This needs an LLM key in `.env`:

   ```bash
   curl -X POST http://127.0.0.1:8000/ask -H "X-API-Key: general_key" -H "Content-Type: application/json" -d "{\"question\": \"What are the office hours?\"}"
   ```

5. Ask the Band C question as the general team. General cannot read salary bands, so the answer is refused:

   ```bash
   curl -X POST http://127.0.0.1:8000/ask -H "X-API-Key: general_key" -H "Content-Type: application/json" -d "{\"question\": \"What is the salary range for Band C?\"}"
   ```

   Expected answer: `"I don't know"` with an empty `citations` list.

## Run without Docker

Docker Desktop needs firmware virtualization (Intel VT-x or AMD SVM). If it reports that virtualization support was not detected, the same two processes can run directly from the project virtual environment. They use port 8000 for the API and port 8001 for the MCP server, and they read `.env` when that file exists.

```powershell
copy .env.example .env
powershell -File scripts\run_local.ps1
```

Then use the same `curl` commands as above. Stop both processes with:

```powershell
powershell -File scripts\run_local.ps1 -Stop
```

To use Docker later, enable virtualization in the machine firmware, reboot, and start Docker Desktop again. The Dockerfile and compose file stay the way to run on a machine where that is enabled.

## Tests and eval

From the repository root, with the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe eval\run_eval.py
```

`eval/run_eval.py` reads `eval/questions.json`, calls `POST /ask` in process, and writes `eval/results.json` and `eval/REPORT.md`. It does not print keys. Answer scoring needs a model key. Retrieval scoring does not. The harness does not read `test_questions_all.md`, and that file is not copied into the Docker image.
