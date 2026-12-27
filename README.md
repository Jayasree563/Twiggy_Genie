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

**Results** (26 Dec 2026, local run, keyword mode with no AI key): 40/40 passed, 0 constraint violations,
1.82 tool calls on average, 0.04 s latency, $0 AI cost.
Read with care: the keyword rules were written after seeing these intents and the pass checks are lenient,
so this is not evidence of how well unseen requests are handled. The AI mode has not been evaluated.

## Run on Windows
Double-click `run.bat`. Without `LLM_API_KEY` the chat uses keyword rules (`rules.py`), not an AI model.

Live AI mode (Gemini 3.5 Flash-Lite) was checked by hand. The 40/40 result is from keyword mode only.
