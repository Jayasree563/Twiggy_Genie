"""Keyword-based agent used when no AI key is set. It works only through the MCP tools."""
import re

NUM = {"one":1,"two":2,"three":3,"four":4,"five":5}
FOOD = ["egg fried rice","fried rice","paneer biryani","chicken biryani","biryani","prawn curry","masala dosa","dosa",
        "idli","noodles","curry","paneer","chicken","pizza","burger","salad","thali","roll"]
CUISINE = {"south indian":"South Indian","north indian":"North Indian","chinese":"Chinese","dessert":"Desserts",
           "healthy":"Healthy","seafood":"Seafood","street food":"Street Food"}

async def reply(text, call):
    t = text.lower()
    limit = re.search(r"(?:under|below|within|₹)\s*₹?\s*(\d+)", t)
    limit = float(limit[1]) if limit else None
    minutes = re.search(r"(\d+)\s*min", t)
    q = re.search(r"\b(\d{1,2})\s+(?!min)[a-z]|\bfor (two|three|four|five)\b|\bmake it (\w+)|\badd (\w+)", t)
    word = next((g for g in q.groups() if g), None) if q else None
    qty = int(word) if word and word.isdigit() else NUM.get(word, 1)
    cart_text = lambda v: ", ".join(f"{i['quantity']} x {i['name']}" for i in v["items"]) + f". Total ₹{v['total']:g}"

    if number := re.search(r"tw-[0-9a-f]+", t):
        o = await call("cancel_order" if "cancel" in t else "track_order", order_number=number[0].upper())
        return o.get("error") or f"Order {o['order_number']}: {o['status']}."
    if "make it" in t:
        v = await call("view_cart")
        if len(v["items"]) != 1: return "Which dish should I change, and to how many?"
        v = await call("add_to_cart", dish_id=v["items"][0]["dish_id"], quantity=qty, mode="set")
        return v.get("error") or cart_text(v) + "."
    if re.search(r"\bcart\b|\btotal\b", t):
        v = await call("view_cart")
        return cart_text(v) + "." if v["items"] else "Your cart is empty."
    if re.search(r"place (my |the )?order|checkout|confirm|^(yes|ok|sure)\b", t):
        v = await call("preview_order")
        return v.get("error") or cart_text(v) + ". Press Preview order, then Confirm. I will not order without that."

    dish = next((f for f in FOOD if f in t), "")
    cuisine = next((c for k, c in CUISINE.items() if k in t), "")
    place = re.search(r"from ([a-z ]+ \d+)", t)
    if not (dish or cuisine or place or limit or re.search(r"spicy|jain|lunch|dinner|breakfast|food|veg|hungry", t)):
        return "What would you like to eat, and is there a price limit?"
    args = {"dish": dish, "cuisine": cuisine, "name": place[1] if place else ""}
    if limit: args["max_price"] = limit / qty
    if minutes: args["max_eta"] = int(minutes[1])
    if "spicy" in t: args["min_spice"] = 4
    if "light" in t: args["max_spice"] = 2
    found = (await call("search_restaurants", **args)).get("restaurants", [])
    if not found:
        args.update(dish="", name="")
        other = (await call("search_restaurants", **args)).get("restaurants", [])
        if not other: return "I found nothing safe that matches. Would you like to change the price or cuisine?"
        ideas = ", ".join(f"{r['dishes'][0]['name']} (₹{r['dishes'][0]['price']:g}, {r['name']})" for r in other[:3])
        return f"I found no safe match for that. You could try: {ideas}. Which one would you like?"
    top = found[0]
    pick = top["dishes"][0]
    v = await call("add_to_cart", dish_id=pick["dish_id"], quantity=qty)
    if "error" in v:
        return (f"I did not add {qty} x {pick['name']} (₹{pick['price']*qty:g}): {v['error']}. "
                "Would you like fewer, or a different dish?")
    return f"Added from {top['name']}. Cart: {cart_text(v)}, about {pick['eta_minutes']} min. Shall I prepare the order for you to confirm?"
