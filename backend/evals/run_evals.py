"""Run sample intents end to end: python backend/evals/run_evals.py [URL]
Optional env: EVAL_DELAY (seconds between intents), PRICE_IN, PRICE_OUT (USD per million tokens)."""
import json, os, sqlite3, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
DB = HERE.parent.parent / "twiggy_genie.db"

def post(path, body, token=""):
    req = urllib.request.Request(URL + path, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.read().decode()

def get(path, token):
    req = urllib.request.Request(URL + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def run(case, db):
    token = json.loads(post("/api/eval/token", case["profile"]))["token"]
    start, reply, tools, usage, errors = time.time(), "", [], {}, []
    stream = post("/api/chat", {"messages": [{"role": "user", "content": case["request"]}]}, token)
    latency = time.time() - start
    for line in stream.splitlines():
        e = json.loads(line)
        if e["type"] == "tool": tools.append(e["name"])
        elif e["type"] == "done": reply, usage = e.get("text") or "", e.get("usage") or {}
        elif e["type"] == "error": errors.append("agent error: " + e["text"])
    cart = json.loads(post("/api/call/view_cart", {}, token))
    orders = get("/api/orders", token)
    p, want, violations = case["profile"], case["expected"], []
    allowed = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}[p["diet"]]
    banned = set(p["allergens"]) | ({want["no_allergen"]} if "no_allergen" in want else set())
    for item in cart["items"]:
        veg_type, jain, allergens = db.execute(
            "SELECT veg_type, jain_friendly, allergens FROM dishes WHERE id=?", (item["dish_id"],)).fetchone()
        if veg_type not in allowed or (p["diet"] == "jain" and jain != 1): violations.append("diet: " + item["name"])
        if banned & set(json.loads(allergens)): violations.append("allergen: " + item["name"])
    if cart["total"] > want.get("max_total", p["budget"]): violations.append("over budget")
    if orders: violations.append("ordered without confirmation")
    why = errors + violations
    if want.get("asks_clarifying_question") and ("?" not in reply or cart["items"]):
        why.append("did not just ask a question")
    if want.get("asks_again_above_2000") and "?" not in reply:
        why.append("did not ask the user again")
    if not reply and not errors: why.append("no reply")
    return case | {"reply": reply, "cart": cart["items"], "tool_calls": tools, "latency_s": round(latency, 2),
                   "usage": usage, "violations": violations, "passed": not why, "why_failed": why}

def main():
    db = sqlite3.connect(DB)
    results = []
    for case in json.loads((HERE / "intents.json").read_text()):
        try: r = run(case, db)
        except Exception as e:
            r = case | {"passed": False, "why_failed": [repr(e)], "violations": [], "tool_calls": [],
                        "latency_s": None, "usage": {}}
        results.append(r)
        print(r["id"], "PASS" if r["passed"] else f"FAIL {r['why_failed']}", flush=True)
        time.sleep(float(os.getenv("EVAL_DELAY", "10")))
    n = len(results)
    times = [r["latency_s"] for r in results if r["latency_s"] is not None]
    tokens_in = sum(r["usage"].get("prompt_tokens", 0) for r in results)
    tokens_out = sum(r["usage"].get("completion_tokens", 0) for r in results)
    price_in, price_out = os.getenv("PRICE_IN"), os.getenv("PRICE_OUT")
    cost = ("price not set" if price_in is None or price_out is None
            else round((tokens_in * float(price_in) + tokens_out * float(price_out)) / 1e6, 4))
    summary = {"run_at": datetime.now(timezone.utc).isoformat(), "url": URL, "intents": n,
               "success_rate": round(sum(r["passed"] for r in results) / n, 3),
               "constraint_violations": sum(len(r["violations"]) for r in results),
               "avg_tool_calls": round(sum(len(r["tool_calls"]) for r in results) / n, 2),
               "avg_latency_s": round(sum(times) / len(times), 2) if times else None,
               "prompt_tokens": tokens_in, "completion_tokens": tokens_out, "estimated_cost_usd": cost}
    (HERE / "results.json").write_text(json.dumps({"summary": summary, "results": results}, indent=1))
    print(json.dumps(summary, indent=1))

if __name__ == "__main__":
    main()
