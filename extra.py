"""REST APIs for browsing, order history and profile. Safety rules come from app.py."""
import json
from fastapi import Header, HTTPException
from app import Profile, blocked, db, is_open, norm

def register(app, auth):
    @app.get("/api/restaurants")
    def restaurants(cuisine: str="", name: str="", min_rating: float=0, open_only: bool=False, authorization: str=Header("")):
        u = auth(authorization)
        with db() as c:
            rows = c.execute("SELECT * FROM restaurants WHERE city=? AND cuisine LIKE ? AND name LIKE ? AND rating>=? ORDER BY rating DESC",
                             (u["city"], f"%{cuisine}%", f"%{name}%", min_rating)).fetchall()
        return [{k: r[k] for k in ("id","name","cuisine","rating","price_band","open_hours")} | {"open": is_open(r)}
                for r in rows if is_open(r) or not open_only]

    @app.get("/api/dishes")
    def dishes(q: str="", cuisine: str="", restaurant_id: str="", veg_type: str="", jain: bool=False, min_price: float=0,
               max_price: float=100000, min_rating: float=0, max_spice: int=5, max_prep: int=999,
               exclude: str="", authorization: str=Header("")):
        u = auth(authorization)
        u = u | {"allergens": norm(u["allergens"] + exclude.split(","))}   # can only add restrictions
        with db() as c:
            rows = c.execute("""SELECT d.*, r.name AS restaurant FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id
              WHERE r.city=? AND r.cuisine LIKE ? AND d.name LIKE ? AND d.price BETWEEN ? AND ? AND d.rating>=?
              AND d.spice_level<=? AND d.prep_minutes<=? AND (?='' OR r.id=?) AND (?='' OR d.veg_type=?)
              ORDER BY d.rating DESC""", (u["city"], f"%{cuisine}%", f"%{q}%", min_price, max_price, min_rating,
              max_spice, max_prep, restaurant_id, restaurant_id, veg_type, veg_type)).fetchall()
        safe = [d for d in rows if not blocked(u, d) and (not jain or d["jain_friendly"] == 1)]
        return [{k: d[k] for k in ("id","name","restaurant","restaurant_id","price","veg_type","spice_level","rating",
                                   "prep_minutes","allergens")} for d in safe[:40]]

    @app.get("/api/orders")
    def orders(authorization: str=Header("")):
        u = auth(authorization)
        with db() as c:
            return [{"order_number": o["order_number"], "status": o["status"], "total": o["total_amount"],
                     "items": [f'{i["quantity"]} x {i["dish_name"]}' for i in
                               c.execute("SELECT * FROM order_items WHERE order_id=?", (o["id"],))]}
                    for o in c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 20", (u["user_id"],)).fetchall()]

    @app.put("/api/me")
    def update(p: Profile, authorization: str=Header("")):
        u = auth(authorization)
        with db(True) as c:
            c.execute("UPDATE profiles SET diet=?,allergens=?,city=?,budget=?,address=? WHERE user_id=?",
                      (p.diet, json.dumps(norm(p.allergens)), p.city.strip().title(), p.budget, p.address, u["user_id"]))
        return {"saved": True}
