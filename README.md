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
```
python backend/evals/run_evals.py https://twiggy-genie-pj36.onrender.com
```
Runs the 25 sample intents in `backend/evals/intents.json` and saves `results.json`. Pass checks are simple rules, so read the replies too.

**Results** (27 Dec 2026, live app, AI mode): 25 intents, 92% passed, 0 constraint violations, 2.72 tool calls on average, 2.84 s average latency. Cost was not recorded. Both failures ended with "The assistant is unavailable".

## Test login
- Email: tester@example.com
- Password: your-test-password

Free hosting may reset the database. If the login fails, sign up again on the page.

## Feature status
| Feature | Status |
|---|---|
| Sign up, login, profile | Done |
| Search, menu, cart, order lifecycle | Done. ETA is measured from the city centre |
| MCP tools with per-user token | Done. Output schemas are generic objects |
| Web agent and confirmation | Done |
| Allergen, diet and budget checks | Done, in server code |
| Evals | 25 intents |
| Streaming tool trace (G1) | Tool steps stream; reply text arrives at once |
| Preference memory (G2) | Not done |
| Live tracking (G3) | Page checks status every 10 s, no push |
| Bonus features | Not done |

## AI usage log
- Claude: reviewed the code against the brief; wrote the chat confirmation change in `index.html`, the eval script and README sections.
- ADD_OTHER_TOOLS_AND_WHAT_YOU_USED_THEM_FOR

## Run on Windows
Double-click `run.bat`. Without `LLM_API_KEY` the chat uses keyword rules (`rules.py`), not an AI model.
