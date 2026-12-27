# Architecture
One Python service (FastAPI) with SQLite, deployed on Render.

    Browser (index.html) --> /api/chat (agent.py) --> /mcp --+
    Claude / Cursor / Inspector ----------------------> /mcp --+--> tool functions + guardrails (app.py) --> SQLite
    Browser buttons ---------> /api/call/{tool} --------------+

## Parts
- **Commerce and MCP (`app.py`)**: the 8 tools hold the business rules. REST and MCP call the same functions.
- **Agent (`agent.py`)**: an MCP client of `/mcp`, using an OpenAI-style model API. It streams each tool step.
- **No-key mode (`rules.py`)**: keyword rules over the same MCP tools, used when no AI key is set.
- **Web (`index.html`)**: signup, chat, trace, cart, preview, confirm, tracking.

## Database
Dataset: `restaurants`, `dishes`. Shopping: `carts`, `cart_items`, `orders`, `order_items`, `order_meta`.
Access: `profiles`, `tokens`, `confirmations`.

## Authentication
Random bearer token; only its SHA-256 hash is stored; valid 30 days. Passwords use scrypt.
The user is always taken from the token, never from a tool argument.

## Ordering flow
search, menu, add to cart, `preview_order` (returns a confirmation ID, valid 10 minutes), user confirms,
`place_order`. The ID is tied to one user and one cart and works once. The web agent is not given `place_order`.
External assistants get it, so their own tool approval is the human check.

## Guardrails
Diet, allergen, budget, city and open checks run in code at add, preview and place.
Allergens the data cannot verify block ordering. Restaurant descriptions are never sent to the model.
Orders above 2000 need a second confirmation.

## Order simulator
A background thread moves PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED.

## Limits
- Delivery time is estimated from the city centre, not the typed address.
- Opening hours are checked only with `ENFORCE_HOURS=1`; `is_open` is always checked.
- Free hosting may lose SQLite data on restart.
