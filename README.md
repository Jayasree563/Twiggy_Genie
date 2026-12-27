# Twiggy Genie
Food ordering for AI assistants over MCP.

## Run
    pip install -r requirements.txt
    uvicorn app:app --host 0.0.0.0 --port 8000
Tests: `pip install pytest httpx && python -m pytest -q`

Live: https://twiggy-genie-pj36.onrender.com (API docs at `/docs`)

## Test token
    curl -X POST https://twiggy-genie-pj36.onrender.com/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'

## MCP
URL `/mcp` (Streamable HTTP), header `Authorization: Bearer TOKEN`.

## Settings
`TWIGGY_DB` (database path), `STATUS_STEP_SECONDS` (default 60).

Chat: `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` (default OpenAI). `ENFORCE_HOURS=1` also checks opening hours.
Client setup: add a Streamable HTTP server at `https://twiggy-genie-pj36.onrender.com/mcp` with the header above.

## Tools
search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order.
REST: GET `/api/restaurants`, `/api/dishes`, `/api/orders`; PUT `/api/me`; `/api/signup`, `/api/login`, `/api/me`, `/api/call/{tool}`, `/api/chat`. Design: see ARCHITECTURE.md.

## Evals
    python backend/evals/run_evals.py https://twiggy-genie-pj36.onrender.com

Results are saved to `backend/evals/results.json`. Pass checks are simple rules, so read the replies too.

**Results** (27 Dec 2026, live site, Gemini 3.5 Flash-Lite): 23/25 passed (92%),
0 constraint violations, 2.72 tool calls and 2.84 s latency on average. AI cost not calculated.
Intents 3 and 4 failed because the assistant was unavailable. Pass checks are simple rules.
An earlier 40/40 local run used keyword mode, not AI.

## Run on Windows
Double-click `run.bat`. Without `LLM_API_KEY` the chat uses keyword rules (`rules.py`), not an AI model.

Live AI mode (Gemini 3.5 Flash-Lite) was checked by hand. The 40/40 result is from keyword mode only.
