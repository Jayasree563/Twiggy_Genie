import time
from fastapi.testclient import TestClient
import test_app            # sets up a temporary database
A = test_app.A

def test_safety_and_browsing():
    with TestClient(A.app) as api:
        def user(**kw):
            body = {"diet":"veg","allergens":[],"city":"Bengaluru","budget":100000} | kw
            return {"Authorization": "Bearer " + api.post("/api/eval/token", json=body).json()["token"]}
        def call(h, tool, **args): return api.post(f"/api/call/{tool}", json=args, headers=h)

        jain = api.get("/api/dishes", headers=user(diet="jain", allergens=["gluten"])).json()
        with A.db() as c:
            for d in jain:
                x = c.execute("select * from dishes where id=?", (d["id"],)).fetchone()
                assert x["veg_type"] == "veg" and x["jain_friendly"] == 1 and "gluten" not in x["allergens"]
        h = user()
        assert "description" not in str(call(h, "search_restaurants").json()) + str(api.get("/api/restaurants", headers=h).json())

        assert call(h, "add_to_cart", dish_id="D0001", quantity=2).status_code == 200
        cid = call(h, "preview_order").json()["confirmation_id"]
        call(h, "add_to_cart", dish_id="D0001")
        assert call(h, "place_order", confirmation_id=cid).status_code == 400        # cart changed
        cid = call(h, "preview_order").json()["confirmation_id"]
        with A.db() as c: c.execute("update confirmations set expires=?", (time.time()-1,))
        assert call(h, "place_order", confirmation_id=cid).status_code == 400        # expired

        call(h, "add_to_cart", dish_id="D0001", quantity=10, mode="set")
        cid = call(h, "preview_order").json()["confirmation_id"]
        assert call(h, "place_order", confirmation_id=cid).status_code == 400        # over 2000
        assert call(h, "place_order", confirmation_id=cid, confirm_large_order=True).status_code == 200
        assert len(api.get("/api/orders", headers=h).json()) == 1
        assert api.get("/api/orders", headers=user()).json() == []

        with A.db() as c:
            shut = c.execute("""select d.id, r.city from dishes d join restaurants r on r.id=d.restaurant_id
                                where r.is_open=0 and d.veg_type='veg'""").fetchone()
        assert call(user(city=shut["city"]), "add_to_cart", dish_id=shut["id"]).status_code == 400
        body = {"diet":"veg","allergens":["dairy"],"city":"Pune","budget":300}
        assert api.put("/api/me", json=body, headers=h).status_code == 200
        assert api.get("/api/me", headers=h).json()["allergens"] == ["dairy"]
