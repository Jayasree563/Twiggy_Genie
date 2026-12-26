# Twiggy Genie
Food ordering for AI assistants over MCP.

## Run
    pip install -r requirements.txt
    uvicorn app:app --host 0.0.0.0 --port 8000
Tests: `pip install pytest httpx && pytest -q`

## Test token
    curl -X POST URL/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'

## MCP
URL `/mcp` (Streamable HTTP), header `Authorization: Bearer TOKEN`.

## Settings
`TWIGGY_DB` (database path), `STATUS_STEP_SECONDS` (default 60).

## Not done yet
Web chat agent, web UI, sample-intent evals, live deployment.
