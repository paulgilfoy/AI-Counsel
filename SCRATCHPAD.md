# AI Council — Codebase Context (LLM-Ingestible)

> Purpose: give any LLM the full mental model of this repo in one read — what it does,
> how the pieces connect, and the key design decisions. Reflects the 2026-06-25 refactor.

## 1. What this project is

A Flask web app that runs a "council" of LLMs (Claude, ChatGPT, Gemini, Grok, Llama).
A user posts a topic; each **active** model answers in a round, sees the others' answers
as shared context, and can run further rounds. Each model has its own editable
**system-prompt identity**. Responses stream into a chat UI; users can edit a model's
persona and toggle which models participate.

## 2. Runtime stack

- **Backend:** Flask (`app.py`).
- **Council logic:** `ai_council.py` (`AICouncil`).
- **Model registry (single source of truth):** `models_config.py`.
- **Provider clients:** `claude.py`, `chatgpt.py`, `gemini.py`, `grok.py`, `llama.py`.
- **Persistence:** **SQLite** via `database.py` (`db` singleton; file `ai_council.db`,
  override with `DATABASE_PATH`). No server. Seeded by `init_db.py` (also auto-seeded on
  app startup).
- **Frontend:** `templates/index.html` (Tailwind CDN) + `static/js/main.js`
  (`CouncilMembersUI`, `ChatInterface`). Active/order state in `localStorage`.
- **Config:** `.env` with provider API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
  `GOOGLE_API_KEY`, `XAI_API_KEY`, `REPLICATE_API_TOKEN`). Optional `DATABASE_PATH`.

## 3. Canonical identifier

Models are keyed by **friendly name** (`Claude`, `ChatGPT`, `Gemini`, `Grok`, `Llama`)
**everywhere** — registry, council, DB, HTTP API, and frontend all use the same IDs. This
is the reconciliation of the formerly-divergent ID schemes (see §8).

## 4. models_config.py — the registry

`MODELS = { friendly_name: {provider, model_id, avatar, default_prompt} }`.
Edit this one file to change a model, rewrite an identity, or add a member.
`default_prompts()` returns `{name: default_prompt}`.

Current model IDs:

| Friendly | Provider | model_id | Env var |
|----------|----------|----------|---------|
| Claude | Anthropic | `claude-opus-4-8` | `ANTHROPIC_API_KEY` |
| ChatGPT | OpenAI | `gpt-4o` | `OPENAI_API_KEY` |
| Gemini | Google | `gemini-2.5-flash` | `GOOGLE_API_KEY` |
| Grok | xAI | `grok-4` | `XAI_API_KEY` |
| Llama | Meta/Replicate | `meta/meta-llama-3.1-405b-instruct` | `REPLICATE_API_TOKEN` |

> ⚠️ The non-Anthropic IDs are best-effort current strings — verify each against the
> provider's current model list (an unknown ID 404s).
> ⚠️ Anthropic: `claude-opus-4-8` rejects `temperature` (400) and removes `budget_tokens`;
> `claude.py` sends neither. Switch Claude's `model_id` to `claude-sonnet-4-6` to restore
> a temperature knob / lower cost for a 5-model loop.

## 5. Provider client contract

Each client `__init__(self, system_prompt=None, model_id=<default>)` and implements:
- `get_response(prompt) -> str`
- `get_streaming_response(prompt, callback) -> str` (calls `callback(chunk)` per token)

`model_id` is injected from the registry (clients no longer hardcode it). Errors are
caught and returned as an `"Error getting response from <Model>: ..."` string.

## 6. AICouncil (ai_council.py)

- `MODEL_CLASSES`: friendly name → client class. `DEFAULT_SYSTEM_PROMPTS = default_prompts()`.
- Construction builds one client per model using the registry `model_id` + (override or
  default) prompt. Failures are caught and the model is skipped.
- Methods:
  - `prompt_for_round(prior_results, topic=None, user_contribution=None)` → the single
    prompt sent to every model that round (initial template if no prior, else follow-up
    with context).
  - `answer(name, prompt)` → one model's response.
  - `run_round(active_models, prompt)` → calls active models **concurrently**
    (`ThreadPoolExecutor`), returns `{name: response}`.
  - `discuss_topic(topic, active_models=None, rounds=1)` → list of `{name: response}`.
  - `continue_discussion(discussion, active_models=None, user_contribution=None)` → one round.
  - `get_discussion_context(discussion, user_contribution=None)` → context string.
  - `update_system_prompt(name, prompt)` / `update_all_system_prompts(dict)` → rebuild the
    affected client(s) in place.

Rounds are stored as plain `{name: response}` dicts; a discussion's `results` is a list of
those, so `len(results)` is the round count and `get_discussion_context(results)` works
directly.

## 7. HTTP API (app.py)

On startup `_bootstrap()` seeds any missing registry models into SQLite and loads saved
personas into the live council (so edits persist across restarts and actually affect
generation).

| Method | Route | Purpose |
|--------|-------|---------|
| GET | `/` | Serve index.html |
| GET | `/api/models` | List council member names |
| GET | `/api/models/defaults` | Default personas (registry) |
| GET/POST | `/api/prompts` | Read / update personas (POST writes DB **and** live council) |
| POST | `/api/chat` | One-shot round, returns `{name: response}` |
| GET/POST | `/api/discussions` | List / **create** a discussion (create only — rounds come from stream/continue) |
| GET | `/api/discussions/<id>` | Discussion detail |
| GET | `/api/discussions/<id>/stream` | SSE: stream next round(s) — emits `stream_start`, `model_start`/`model_complete` per model, `stream_complete`; persists each round |
| POST | `/api/discussions/<id>/continue` | Run one more AI round (no user input) |
| POST | `/api/discussions/<id>/contribute` | Add a user message, then run a round |

SSE events: `model_start` (bubble appears), `model_complete` (full text). The endpoint
streams at **per-model granularity** (each member's answer appears as it finishes), not
per-token — simple and reliable. Active models run concurrently inside the stream.

## 8. Database (database.py) — SQLite

Tables: `models(name PK, provider, model_id, avatar, system_prompt, is_active, updated_at)`
and `discussions(discussion_id PK, topic, active_models JSON, results JSON, status,
created_at, updated_at)`. Methods: `get_all_models`, `get_model`, `upsert_model`,
`set_prompt`, `get_prompts`, `create_discussion`, `get_discussion`, `get_all_discussions`,
`add_round`, `update_status`. The `db = Database()` singleton creates the file on import.

## 9. Frontend (main.js)

- `CouncilMembersUI`: fetches `/api/models`, `/api/prompts`, `/api/models/defaults`;
  renders cards; modal edits a persona and POSTs `/api/prompts`; active/order in
  localStorage. Avatars resolved by friendly name via `aiImages`.
- `ChatInterface`: first message → POST `/api/discussions` (create) → open `EventSource` to
  `/stream` (streaming path). "Continue Discussion" button → stream another round. A typed
  follow-up → POST `/contribute` (non-streaming) and render. Non-EventSource browsers fall
  back to POST `/continue`.

## 10. How to run

1. `python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`
2. Create `.env` with provider keys (+ optional `DATABASE_PATH`).
3. `python init_db.py` (optional — app auto-seeds on startup).
4. `python app.py`
5. Tests: `python -m unittest tests.test_database`

## 11. 2026-06-25 refactor — what changed (was broken before)

- **Removed MongoDB → SQLite.** No server dependency; `database.py` rewritten; `pymongo`
  dropped from requirements; `tests/test_database.py` rewritten for the new API.
- **Unified the model-ID scheme** on friendly names. Previously the council used friendly
  names while the DB/frontend used version IDs (`claude-3-opus`), so `start_discussion`
  rejected every model as "invalid". Fixed.
- **Prompt edits now reach the models.** `/api/prompts` POST updates both the DB and the
  live council; startup loads saved personas into the council. Previously edits hit only a
  DB the council never read.
- **Streaming works.** `/api/discussions/<id>/stream` rewritten to use the DB and emit
  real per-model SSE events. Previously referenced an undefined `discussions` global
  (NameError) and `yield`ed from inside a callback that never propagated.
- **Single source of truth** for models/identities in `models_config.py`; clients take
  `model_id` from it instead of hardcoding.
- **Active models run concurrently** and only active models run (was: run all, filter after).
- **Model IDs updated** to current strings (see §4).
- **Fixes:** Gemini `SafetySettings` (invalid API) removed; `requirements.txt` now includes
  Flask + gunicorn; dead frontend code removed (`AICouncilUI`, `mockCouncilMembers`,
  `placeholderSprites`, `loadState`); duplicate `/api/process` endpoint removed.

## 12. Verification (2026-06-25)

- All modules compile (`py_compile`).
- `tests/test_database` — 8/8 pass.
- Council logic (stubbed clients): registry wiring, active-model filtering, prompt build,
  context, prompt updates — pass.
- Flask smoke test (stubbed clients, temp DB): models list, persona edit reaches council,
  start discussion with friendly names (no 400), invalid model rejected, continue +
  contribute persist rounds, SSE emits events and persists — pass.
- Not exercised live: real provider API calls (need keys) — confirm the non-Anthropic
  model IDs in §4 against current provider docs before a real run.
