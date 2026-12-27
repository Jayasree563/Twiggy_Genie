import contextvars, hashlib, json, math, os, secrets, sqlite3, threading, time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import FastAPI, HTTPException, Header
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from pydantic import BaseModel, Field, validate_call

DB = os.getenv("TWIGGY_DB", "twiggy_genie.db")
STEP = int(os.getenv("STATUS_STEP_SECONDS", "60"))
FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

@contextmanager
def db(write=False):
    c = sqlite3.connect(DB, timeout=10); c.row_factory = sqlite3.Row
    try:
        with c:
            if write: c.execute("BEGIN IMMEDIATE")   # one writer at a time: no double orders
            yield c
    finally: c.close()

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS profiles(user_id TEXT PRIMARY KEY, email TEXT UNIQUE, password TEXT,
      diet TEXT, allergens TEXT, city TEXT, budget REAL, address TEXT);
    CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, user_id TEXT, expires REAL);
    CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY, user_id TEXT, cart TEXT, expires REAL, used INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS order_meta(order_id INTEGER PRIMARY KEY, eta INTEGER, placed REAL);""")

# ---------- users ----------
ALIAS = {"peanuts":"peanut","groundnut":"peanut","groundnuts":"peanut","eggs":"egg","milk":"dairy",
         "lactose":"dairy","wheat":"gluten","soya":"soy","tree_nuts":"tree_nut","seafood":"shellfish"}
KNOWN = {"peanut","tree_nut","dairy","gluten","soy","egg","shellfish"}
def norm(items):
    out = set()
    for a in items:
        a = a.strip().lower().replace(" ","_").replace("-","_")
        out |= {"peanut","tree_nut"} if a in ("nut","nuts") else {ALIAS.get(a,a)}
    return sorted(out - {""})

class Profile(BaseModel):
    diet: Literal["veg","jain","eggetarian","nonveg"]
    allergens: list[str] = Field(max_length=20)
    city: str = Field(min_length=2, max_length=40)
    budget: float = Field(gt=0, le=100000, allow_inf_nan=False)
    address: str = ""
class Signup(Profile):
    email: str = Field(min_length=5); password: str = Field(min_length=8)
class Login(BaseModel):
    email: str; password: str

sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
def pw(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.scrypt(p.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
def issue(c, uid):
    t = secrets.token_urlsafe(32)
    c.execute("INSERT INTO tokens VALUES(?,?,?)", (sha(t), uid, time.time()+30*86400))
    return {"token": t}
def create(p, email=None, password=None):
    uid = "u_" + secrets.token_hex(8)
    city = {"bangalore":"Bengaluru","bombay":"Mumbai"}.get(p.city.lower(), p.city.strip().title())
    with db(True) as c:
        c.execute("INSERT INTO profiles VALUES(?,?,?,?,?,?,?,?)", (uid, email, password and pw(password),
                  p.diet, json.dumps(norm(p.allergens)), city, p.budget, p.address))
        return issue(c, uid)
def lookup(token):
    with db() as c:
        r = c.execute("SELECT p.* FROM tokens t JOIN profiles p USING(user_id) WHERE hash=? AND expires>?",
                      (sha(token), time.time())).fetchone()
    return {**dict(r), "allergens": json.loads(r["allergens"])} if r else None

class Verifier(TokenVerifier):
    async def verify_token(self, token):
        u = lookup(token)
        return AccessToken(token=token, client_id=u["user_id"], scopes=[]) if u else None

mcp = FastMCP("Twiggy", auth=Verifier())
REST_USER = contextvars.ContextVar("u", default=None)
def me(): return REST_USER.get() or lookup(get_access_token().token)

# ---------- guardrails ----------
def blocked(u, d):
    """Reason this dish is unsafe for this user, or None. Uses structured fields only."""
    ok = {"veg":["veg"], "jain":["veg"], "eggetarian":["veg","egg"], "nonveg":["veg","egg","nonveg"]}[u["diet"]]
    if d["veg_type"] not in ok or (u["diet"]=="jain" and d["jain_friendly"]!=1): return f"not allowed for {u['diet']} diet"
    if not u["allergens"]: return None
    if set(u["allergens"]) - KNOWN: return "the data cannot verify one of your allergens"
    try: found = set(norm(json.loads(d["allergens"])))
    except Exception: return "allergen data is missing"
    hit = [a for a in u["allergens"] if a in found or a.replace("_"," ") in d["name"].lower()]
    return f"contains {', '.join(hit)}" if hit else None

def is_open(r):
    now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%H:%M")
    a, b = r["open_hours"].split("-")
    if os.getenv("ENFORCE_HOURS") != "1": return bool(r["is_open"])
    return bool(r["is_open"]) and (a <= now < b if a < b else now >= a or now < b)

def eta(c, r, prep):
    la, lo = c.execute("SELECT avg(lat),avg(lng) FROM restaurants WHERE city=?", (r["city"],)).fetchone()
    km = math.hypot(r["lat"]-la, (r["lng"]-lo)*math.cos(math.radians(la))) * 111
    return round(prep + 5 + km*3)          # prep + pickup + 3 min per km from city centre

def cart(c, u):
    rows = [dict(x) for x in c.execute("""SELECT d.*, i.quantity FROM carts k JOIN cart_items i ON i.cart_id=k.id
      JOIN dishes d ON d.id=i.dish_id WHERE k.user_id=? ORDER BY d.id""", (u["user_id"],))]
    items = [{"dish_id":x["id"],"name":x["name"],"quantity":x["quantity"],"price":x["price"]} for x in rows]
    return rows, {"items": items, "total": sum(i["price"]*i["quantity"] for i in items), "budget": u["budget"]}

def check(c, u):
    rows, view = cart(c, u)
    if not rows: raise ToolError("Cart is empty")
    for d in rows:
        if why := blocked(u, d): raise ToolError(f"{d['name']}: {why}")
    r = c.execute("SELECT * FROM restaurants WHERE id=?", (rows[0]["restaurant_id"],)).fetchone()
    if r["city"] != u["city"]: raise ToolError("Restaurant does not deliver to your city")
    if not is_open(r): raise ToolError("Restaurant is closed")
    if view["total"] > u["budget"]: raise ToolError(f"Total {view['total']} is over your budget {u['budget']}")
    view |= {"restaurant": r["name"], "eta_minutes": eta(c, r, max(d["prep_minutes"] for d in rows))}
    return view

# ---------- the 8 MCP tools ----------
@mcp.tool
def search_restaurants(cuisine: str="", name: str="", dish: str="", min_rating: float=0, max_price: float=100000,
                       min_spice: int=0, max_spice: int=5, max_eta: int=999, open_only: bool=True) -> dict:
    """Find restaurants in the user's city with dishes safe for the user's diet and allergies."""
    u, found = me(), []
    with db() as c:
        for r in c.execute("""SELECT * FROM restaurants WHERE city=? AND rating>=? AND cuisine LIKE ? AND name LIKE ?
                ORDER BY rating DESC""", (u["city"], min_rating, f"%{cuisine}%", f"%{name}%")).fetchall():
            if open_only and not is_open(r): continue
            ds = [d for d in c.execute("""SELECT * FROM dishes WHERE restaurant_id=? AND name LIKE ? AND price<=?
                  AND spice_level BETWEEN ? AND ?""", (r["id"], f"%{dish}%", min(max_price,u["budget"]), min_spice, max_spice))
                  if not blocked(u, d) and eta(c, r, d["prep_minutes"]) <= max_eta]
            if ds: found.append({"restaurant_id":r["id"],"name":r["name"],"cuisine":r["cuisine"],"rating":r["rating"],"open":is_open(r),
                "dishes":[{"dish_id":d["id"],"name":d["name"],"price":d["price"],"spice":d["spice_level"],
                           "eta_minutes":eta(c,r,d["prep_minutes"])} for d in ds[:4]]})
            if len(found) == 8: break
    return {"restaurants": found}

@mcp.tool
def get_menu(restaurant_id: str) -> dict:
    """Menu of one restaurant, limited to dishes safe for this user."""
    u = me()
    with db() as c:
        ds = c.execute("SELECT * FROM dishes WHERE restaurant_id=?", (restaurant_id,)).fetchall()
    if not ds: raise ToolError("Restaurant not found")
    return {"dishes":[{k:d[k] for k in ("id","name","price","veg_type","spice_level","rating","prep_minutes","allergens")}
                      for d in ds if not blocked(u, d)]}

@mcp.tool
def add_to_cart(dish_id: str, quantity: int=1, mode: Literal["add","set"]="add") -> dict:
    """Add a dish, or set its quantity with mode='set' (0 removes it)."""
    u = me()
    if not (0 <= quantity <= 20) or (mode=="add" and quantity==0): raise ToolError("Quantity must be 1-20 (0 only with set)")
    with db(True) as c:
        d = c.execute("SELECT * FROM dishes WHERE id=?", (dish_id,)).fetchone()
        if not d: raise ToolError("Dish not found")
        c.execute("INSERT OR IGNORE INTO carts(user_id) VALUES(?)", (u["user_id"],))
        cid = c.execute("SELECT id FROM carts WHERE user_id=?", (u["user_id"],)).fetchone()[0]
        rows = cart(c, u)[0]
        old = next((x["quantity"] for x in rows if x["id"]==dish_id), 0)
        new = old + quantity if mode=="add" else quantity
        if new:
            if why := blocked(u, d): raise ToolError(f"{d['name']}: {why}")
            if any(x["restaurant_id"]!=d["restaurant_id"] for x in rows): raise ToolError("Cart has another restaurant; remove it first")
            c.execute("""INSERT INTO cart_items(cart_id,dish_id,quantity) VALUES(?,?,?)
              ON CONFLICT(cart_id,dish_id) DO UPDATE SET quantity=excluded.quantity""", (cid, dish_id, new))
            check(c, u)                  # any failure rolls the change back
        else: c.execute("DELETE FROM cart_items WHERE cart_id=? AND dish_id=?", (cid, dish_id))
        return cart(c, u)[1]

@mcp.tool
def view_cart() -> dict:
    """Show the cart and total. This does not place an order."""
    with db() as c: return cart(c, me())[1]

@mcp.tool
def preview_order() -> dict:
    """Validate the cart and return a confirmation_id. Show the preview and wait for the user's yes."""
    u = me()
    with db(True) as c:
        view, cid = check(c, u), secrets.token_urlsafe(16)
        c.execute("INSERT INTO confirmations(id,user_id,cart,expires) VALUES(?,?,?,?)",
                  (cid, u["user_id"], json.dumps(view["items"]), time.time()+600))
    return view | {"confirmation_id": cid, "large_order": view["total"] > 2000}

@mcp.tool
def place_order(confirmation_id: str, confirm_large_order: bool=False) -> dict:
    """Place the previewed order, only after the user explicitly agrees. Orders over 2000 need a second yes."""
    u = me()
    with db(True) as c:
        x = c.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?", (confirmation_id, u["user_id"])).fetchone()
        if not x or x["used"] or x["expires"] < time.time(): raise ToolError("Invalid, used or expired confirmation_id")
        view = check(c, u)
        if json.dumps(view["items"]) != x["cart"]: raise ToolError("Cart changed; preview again")
        if view["total"] > 2000 and not confirm_large_order: raise ToolError("Over 2000: ask the user to confirm again")
        number = "TW-" + secrets.token_hex(5).upper()
        oid = c.execute("INSERT INTO orders(order_number,user_id,total_amount) VALUES(?,?,?)",
                        (number, u["user_id"], view["total"])).lastrowid
        for i in view["items"]:
            c.execute("INSERT INTO order_items(order_id,dish_id,dish_name,quantity,unit_price,subtotal) VALUES(?,?,?,?,?,?)",
                      (oid, i["dish_id"], i["name"], i["quantity"], i["price"], i["price"]*i["quantity"]))
        c.execute("INSERT INTO order_meta VALUES(?,?,?)", (oid, view["eta_minutes"], time.time()))
        c.execute("UPDATE confirmations SET used=1 WHERE id=?", (confirmation_id,))
        c.execute("DELETE FROM cart_items WHERE cart_id IN (SELECT id FROM carts WHERE user_id=?)", (u["user_id"],))
    return {"order_number": number, "status": "PLACED", "total": view["total"], "eta_minutes": view["eta_minutes"]}

def order(c, number):
    o = c.execute("SELECT * FROM orders WHERE order_number=? AND user_id=?", (number, me()["user_id"])).fetchone()
    if not o: raise ToolError("Order not found")
    return o

@mcp.tool
def track_order(order_number: str) -> dict:
    """Current status of the user's order."""
    with db() as c:
        o = order(c, order_number)
        return {"order_number": order_number, "status": o["status"], "total": o["total_amount"]}

@mcp.tool
def cancel_order(order_number: str) -> dict:
    """Cancel an order that is still PLACED or ACCEPTED."""
    with db(True) as c:
        o = order(c, order_number)
        if o["status"] not in FLOW[:2]: raise ToolError(f"Cannot cancel: {o['status']}")
        c.execute("UPDATE orders SET status='CANCELLED' WHERE id=?", (o["id"],))
    return {"order_number": order_number, "status": "CANCELLED"}

def simulate():
    while True:
        time.sleep(2)
        try:
            with db(True) as c:
                for o in c.execute("""SELECT o.id,o.status,m.placed FROM orders o JOIN order_meta m ON m.order_id=o.id
                        WHERE o.status NOT IN ('DELIVERED','CANCELLED')""").fetchall():
                    s = FLOW[min(4, int((time.time()-o["placed"])//STEP))]
                    if s != o["status"]: c.execute("UPDATE orders SET status=? WHERE id=?", (s, o["id"]))
        except sqlite3.Error as e: print("simulator:", e)
threading.Thread(target=simulate, daemon=True).start()

# ---------- REST ----------
mcp_app = mcp.http_app(path="/mcp")
app = FastAPI(title="Twiggy Genie", lifespan=mcp_app.lifespan)
TOOLS = {f.__name__: validate_call(f) for f in (search_restaurants,get_menu,add_to_cart,view_cart,preview_order,place_order,track_order,cancel_order)}

def auth(header):
    u = lookup(header.removeprefix("Bearer ").strip())
    if not u: raise HTTPException(401, "Invalid token")
    return u

@app.post("/api/eval/token")
def eval_token(p: Profile): return create(p)

@app.post("/api/signup")
def signup(p: Signup):
    try: return create(p, p.email.lower(), p.password)
    except sqlite3.IntegrityError: raise HTTPException(409, "Email already used")

@app.post("/api/login")
def login(p: Login):
    with db(True) as c:
        r = c.execute("SELECT * FROM profiles WHERE email=?", (p.email.lower(),)).fetchone()
        if not r or not secrets.compare_digest(pw(p.password, r["password"].split(":")[0]), r["password"]):
            raise HTTPException(401, "Wrong email or password")
        return issue(c, r["user_id"])

@app.get("/api/me")
def profile(authorization: str=Header("")):
    return {k:v for k,v in auth(authorization).items() if k!="password"}

@app.post("/api/call/{tool}")
def call(tool: str, args: dict, authorization: str=Header("")):
    u = auth(authorization)
    if tool not in TOOLS: raise HTTPException(404, "Unknown tool")
    t = REST_USER.set(u)
    try: return TOOLS[tool](**args)
    except (ToolError, ValueError, TypeError) as e: raise HTTPException(400, str(e))
    finally: REST_USER.reset(t)

import agent
agent.register(app, auth)
import extra
extra.register(app, auth)
app.mount("/", mcp_app)
