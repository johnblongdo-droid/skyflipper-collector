#!/usr/bin/env python3
"""Who buys the flips, how fast, and what they resell them for.

Reads data/*/alerts.jsonl and missed.jsonl, looks each auction up on Coflnet, follows the bought item
to its next sale, and writes flippers/purchases.json (state) and flippers/README.md (the table).
Accounts are listed by id only. Buying fast does not prove that an account is automated.
Usage: flippers.py [max lookups]
"""
import datetime as dt, glob, gzip, json, os, statistics as st, sys, time, urllib.error, urllib.request

API = "https://sky.coflnet.com/api/"
SALE_CLOCK = 4.0     # Hypixel's sale times run about 4 s behind its listing times
STAMP = 39.64        # second of the minute the auction snapshot is stamped with
BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 250
calls = 0

def get(path):
    global calls
    if calls >= BUDGET: return None
    for _ in range(3):
        calls += 1
        time.sleep(1.5)
        try:
            r = urllib.request.Request(API + path, headers={"Accept-Encoding": "gzip", "User-Agent": "skyflipper-collector"})
            with urllib.request.urlopen(r, timeout=30) as f:
                d = f.read()
                if f.headers.get("Content-Encoding") == "gzip": d = gzip.decompress(d)
            return json.loads(d)
        except urllib.error.HTTPError as e:
            if e.code != 429: return None
            time.sleep(20)
        except Exception:
            time.sleep(3)
    return None

def ts(s):
    s = s.rstrip("Z")
    if "." in s: a, b = s.split("."); s = a + "." + (b + "000000")[:6]
    return dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp()

def fees(p):
    return p * (0.025 if p >= 1e8 else 0.02 if p >= 1e7 else 0.01) + (min(p * 0.01, p - 1e6) if p > 1e6 else 0)

os.makedirs("flippers", exist_ok=True)
SF = "flippers/purchases.json"
state = json.load(open(SF, encoding="utf8")) if os.path.exists(SF) else {}
now = time.time()
for f in sorted(glob.glob("data/*/alerts.jsonl") + glob.glob("data/*/missed.jsonl"))[-6:]:
    kind = "alert" if "alerts" in f else "missed"
    for line in open(f, encoding="utf8"):
        r = json.loads(line); u = r["uuid"]
        if u in state: continue
        a = get("auction/" + u)
        if not a or not a.get("bids"): continue          # not sold yet: try again next time
        b = a["bids"][-1]
        state[u] = {"kind": kind, "buyer": b["bidder"], "item": a.get("itemName"), "tag": a.get("tag"), "price": a["highestBidAmount"],
                    "listed": ts(a["start"]), "sold": ts(a["end"]), "uid": (a.get("flatNbt") or {}).get("uid"), "target": r.get("target")}
count = {}
for p in state.values(): count[p["buyer"]] = count.get(p["buyer"], 0) + 1
# What the busiest buyers have up for sale right now (their last 10 auctions).
shop = []
BUDGET += 12
for who in sorted(count, key=lambda w: -count[w])[:12]:
    if count[who] < 3: break
    up = [a for a in get("player/%s/auctions" % who) or [] if not a["highestBid"] and ts(a["end"]) > now]
    if up: shop.append("| `%s` | %s |" % (who, "; ".join("%s %.1fM" % (a["itemName"], a["startingBid"] / 1e6) for a in up[:6])))
# Follow bought items to their next sale: the mod's own alerts, and the busiest buyers.
for p in sorted(state.values(), key=lambda p: p.get("checked", 0)):
    if "resold" in p or not p.get("uid") or now - p["sold"] > 3 * 86400 or now - p.get("checked", 0) < 3 * 3600: continue
    if p["kind"] != "alert" and count[p["buyer"]] < 3: continue
    sales = get("auctions/uid/%s/sold" % p["uid"])
    if sales is None: break
    p["checked"] = now
    nxt = sorted((s for s in sales if s["seller"] == p["buyer"] and ts(s["timestamp"]) > p["sold"]), key=lambda s: s["timestamp"])
    if nxt: p["resold"], p["resoldAt"] = nxt[0]["highestBid"], ts(nxt[0]["timestamp"])
json.dump(state, open(SF, "w", encoding="utf8"), ensure_ascii=False)

rows = []
for who in sorted(count, key=lambda w: -count[w])[:25]:
    if count[who] < 3: break
    v = [p for p in state.values() if p["buyer"] == who]
    after = [(p["sold"] + SALE_CLOCK - STAMP) % 60 for p in v]
    sold = [p for p in v if "resold" in p]
    gain = [p["resold"] - fees(p["resold"]) - p["price"] for p in sold]
    top = sorted({p["tag"] for p in v}, key=lambda t: -sum(q["tag"] == t for q in v))[:3]
    rows.append("| `%s` | %d | %.0fM | %.0f%% | %d | %s | %s | %s |" % (who, len(v), sum(p["price"] for p in v) / 1e6,
        100 * sum(8 <= x < 16 for x in after) / len(v), len(sold), "%+.1fM" % (sum(gain) / 1e6) if sold else "-",
        "%.0f min" % (st.median(p["resoldAt"] - p["sold"] for p in sold) / 60) if sold else "-", ", ".join(map(str, top))))
with open("flippers/README.md", "w", encoding="utf8") as o:
    o.write("# Fast buyers\n\nAccounts that bought 3 or more of the underpriced items this collector saw. Updated %s UTC.\n\n"
            "**Synced** is the share bought 8-16 s after a snapshot's stamp, which is when the public API starts serving it. "
            "A high share suggests a tool watching the API. It does not prove that the account is automated.\n\n"
            "| Account | Buys | Spent | Synced | Resold so far | Profit on those | Median time to resell | Buys most |\n|---|---|---|---|---|---|---|---|\n"
            % dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M") + "\n".join(rows) + "\n\n## Up for sale now\n\nUnsold listings among each account's last 10 auctions.\n\n"
            "| Account | Listed for |\n|---|---|\n" + "\n".join(shop) + "\n")
print("lookups", calls, "purchases", len(state), "resold", sum("resold" in p for p in state.values()), "accounts", len(rows))
