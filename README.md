# AI Council

A Flask web app where a council of AI models (Claude, ChatGPT, Gemini, Grok, Llama)
discuss a topic together. Each model has its own editable **system-prompt identity**,
answers in rounds while seeing the others' responses, and streams its reply into a chat UI.

## How it works

- **One source of truth for models:** `models_config.py` holds, per model, its provider,
  current model ID, avatar, and default identity prompt. Edit that one file to change a
  model, swap an identity, or add a member.
- **Council logic:** `ai_council.py` builds a client per model and runs each round — only
  the *active* models run, and they run **concurrently**.
- **Persistence:** **SQLite** via `database.py` (single file, no server). Stores persona
  overrides and discussion history.
- **Web app:** `app.py` (Flask) serves the UI and a JSON/SSE API. The frontend is
  `templates/index.html` + `static/js/main.js`.

Model identity is keyed by **friendly name** (`Claude`, `ChatGPT`, …) everywhere — the
council, the database, the API, and the frontend all use the same IDs.

## Setup

1. Install dependencies (into a virtualenv):
   ```bash
   python -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Create a `.env` file from the template and fill in the keys for the providers you
   want to use:
   ```bash
   cp .env.example .env
   ```
   Then edit `.env`:
   ```
   ANTHROPIC_API_KEY=...
   OPENAI_API_KEY=...
   GOOGLE_API_KEY=...
   XAI_API_KEY=...
   REPLICATE_API_TOKEN=...
   # optional: DATABASE_PATH=/custom/path/ai_council.db
   ```
   Models whose key is missing will simply error at call time; the rest still work.

3. (Optional) Seed the database with the default personas:
   ```bash
   python init_db.py
   ```
   The app also auto-seeds any missing models on startup, so this is optional.

4. Run the app:
   ```bash
   python app.py        # dev server on http://127.0.0.1:5000
   ```

## Editing model identities

- **Defaults:** edit the `default_prompt` (or `model_id`/`avatar`) for a model in
  `models_config.py`, then re-run `python init_db.py` to reseed.
- **At runtime:** click a council member card in the UI to edit its persona. Saves persist
  to SQLite **and** take effect on the live council immediately (no restart).

## Current models

| Council member | Provider | Model ID (`models_config.py`) |
|----------------|----------|-------------------------------|
| Claude | Anthropic | `claude-opus-4-8` |
| ChatGPT | OpenAI | `gpt-4o` |
| Gemini | Google | `gemini-2.5-flash` |
| Grok | xAI | `grok-4` |
| Llama | Meta (via Replicate) | `meta/meta-llama-3.1-405b-instruct` |
| OpenRouter | OpenRouter (any model) | `OPENROUTER_MODEL` env var (default `openai/gpt-4o`) |

The **OpenRouter** member is a wildcard slot: set `OPENROUTER_API_KEY` and pick any
model from [openrouter.ai/models](https://openrouter.ai/models) via the `OPENROUTER_MODEL`
variable in `.env` — no code change needed.

> Note: `claude-opus-4-8` rejects the `temperature` parameter — `claude.py` omits it.
> Switch the Claude `model_id` to `claude-sonnet-4-6` if you want a temperature knob or
> lower cost for a 5-model loop.

## HTTP API

| Method | Route | Purpose |
|--------|-------|---------|
| GET | `/api/models` | List council member names |
| GET | `/api/models/defaults` | Default personas (registry) |
| GET/POST | `/api/prompts` | Read / update current personas |
| POST | `/api/chat` | One-shot round, returns responses |
| GET/POST | `/api/discussions` | List / create a discussion |
| GET | `/api/discussions/<id>` | Discussion detail |
| GET | `/api/discussions/<id>/stream` | Stream the next round(s) via SSE |
| POST | `/api/discussions/<id>/continue` | Run one more AI round |
| POST | `/api/discussions/<id>/contribute` | Add a user message, then run a round |

## Tests

```bash
python -m unittest tests.test_database
```

## Project map

See `SCRATCHPAD.md` for a full, LLM-ingestible description of the architecture and design
decisions.
