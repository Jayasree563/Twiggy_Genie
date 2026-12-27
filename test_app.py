import os, shutil, tempfile
os.environ["TWIGGY_DB"] = shutil.copy("twiggy_genie.db", tempfile.mkdtemp())
import app as A
from fastapi.testclient import TestClient
A.is_open = lambda r: bool(r["is_open"])      # tests must pass at any hour

def test_flow_and_guardrails():
    with TestClient(A.app) as api:
        def user(**kw):
            body = {"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500} | kw
            return {"Authorization": "Bearer " + api.post("/api/eval/token", json=body).json()["token"]}
        def call(h, tool, **args): return api.post(f"/api/call/{tool}", json=args, headers=h)
        a, b = user(), user()
        found = call(a, "search_restaurants").json()["restaurants"]
        dish = found[0]["dishes"][0]["dish_id"]
        with A.db() as c:
            bad = [c.execute(q).fetchone()[0] for q in ("select id from dishes where veg_type='nonveg'",
                   "select id from dishes where allergens like '%peanut%' and veg_type='veg'")]
        for x in bad: assert call(a, "add_to_cart", dish_id=x).status_code == 400
        assert call(a, "add_to_cart", dish_id=dish, quantity=20).status_code == 400    # budget
        assert call(a, "add_to_cart", dish_id=dish).status_code == 200
        assert call(b, "view_cart").json()["items"] == []
        assert call(a, "place_order", confirmation_id="fake").status_code == 400
        cid = call(a, "preview_order").json()["confirmation_id"]
        assert call(b, "place_order", confirmation_id=cid).status_code == 400
        o = call(a, "place_order", confirmation_id=cid)
        assert o.status_code == 200
        assert call(a, "place_order", confirmation_id=cid).status_code == 400
        n = o.json()["order_number"]
        assert call(b, "track_order", order_number=n).status_code == 400
        assert call(a, "cancel_order", order_number=n).json()["status"] == "CANCELLED"
        assert api.post("/mcp", json={}).status_code == 401
        assert set(A.TOOLS) == {t.name for t in __import__("asyncio").run(A.mcp.list_tools())}

def test_grader_ids_work():
    with TestClient(A.app) as api:
        t = api.post("/api/eval/token", json={"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}).json()["token"]
        h = {"Authorization": "Bearer " + t}
        assert api.post("/api/call/get_menu", json={"restaurant_id":"R001"}, headers=h).json()["dishes"]
        assert api.post("/api/call/add_to_cart", json={"dish_id":"D0001"}, headers=h).status_code == 200
