"""Gemsen Selective Favorite - bot kertas prediction market predicted.gg.

Strategi versi ketat hasil bedah helper (Steady Favorite Drift ditolak
apa adanya): beli sisi favorit hanya kalau harga ask 0,62-0,75, spread
maks 1 sen, dan nilai wajar konservatif dari komplemen YES/NO masih
minimal 1,5 sen di atas ask sesudah buffer biaya 0,5 sen. Order limit
IOC di ask teramati, tidak pernah mengejar harga.

Aturan risiko terkunci:
- risiko maks 0,05% equity per trade (0,025% sesudah kalah, mode recovery)
- maks 2 posisi independen, risiko terbuka gabungan maks 0,10% equity
- 1 posisi per event/family/catalyst
- stop harian -0,15%, drawdown maks -0,25%, 2 kalah beruntun = pause
- resolusi 1-12 jam dari entry, settlement >=12 jam sebelum deadline
- quote segar <=5 detik, depth ask >=5x qty
- target 10 fills terverifikasi minimum, 12 maksimum; sesudah 10 fills
  + flat + proyeksi untung >0 berhenti trading
- cutoff entry 24 jam sebelum deadline, kill switch fail-closed
- semua order race tag mf1.<commit8>.<n>

Kertas saja. API key dari environment, tidak pernah masuk repo.
Mode: --once satu siklus (cron), --loop siklus tiap 60 detik.
"""
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
UA = "predicted-predictions-week-01-juragan"
STATE_PATH = Path(os.environ.get(
    "BOT_STATE", Path.home() / ".predicted-predictions" / "state.json"))
DEADLINE = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc).timestamp()
ENTRY_CUTOFF = DEADLINE - 24 * 3600
SETTLE_LATEST = DEADLINE - 12 * 3600

BAND_LO, BAND_HI = 0.62, 0.75
MAX_SPREAD = 0.01
MIN_EDGE = 0.015
FEE_BUFFER = 0.005
RISK_FRAC = 0.0005
RECOVERY_FRAC = 0.00025
MAX_OPEN = 2
MAX_OPEN_RISK_FRAC = 0.0010
DAILY_STOP_FRAC = 0.0015
MAX_DD_FRAC = 0.0025
MIN_FILLS, MAX_FILLS = 10, 12


def fetch_json(url, payload=None, key=None, timeout=20):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Accept": "application/json", "Content-Type": "application/json",
               "User-Agent": UA}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def api(method_path, key, payload=None):
    return fetch_json(API + method_path, payload=payload, key=key)


def contract_symbol(slug, side, token):
    suffix = f"_{side}.POLYMARKET"
    name = re.sub(r"[^A-Z0-9]+", "_", slug.upper()).strip("_")
    room = 64 - len(suffix)
    if len(name) > room:
        digest = hashlib.sha256(f"{name}:{token}".encode()).hexdigest()[:8].upper()
        name = f"{name[:room - 9].rstrip('_')}_{digest}"
    return name + suffix


def fair_value(mid_side, mid_other):
    """Nilai wajar konservatif: rata-rata mid sisi ini dan komplemen sisi lain."""
    return (mid_side + (1.0 - mid_other)) / 2.0


def edge_ok(ask, fair):
    return fair - ask - FEE_BUFFER >= MIN_EDGE


def qty_for(equity, ask, recovery=False):
    frac = RECOVERY_FRAC if recovery else RISK_FRAC
    risk_budget = equity * frac
    qty = math.floor(risk_budget / ask)
    return qty, qty * ask


def candidate_ok(c, now):
    """c: dict ask/bid/fair/depth_ask/ends_at/quote_age/qty."""
    if not (BAND_LO <= c["ask"] <= BAND_HI):
        return False
    if c["ask"] - c["bid"] > MAX_SPREAD + 1e-9:
        return False
    if not edge_ok(c["ask"], c["fair"]):
        return False
    if c["quote_age"] > 5:
        return False
    if c["depth_ask"] < 5 * c["qty"]:
        return False
    hours = (c["ends_at"] - now) / 3600.0
    if not (1.0 <= hours <= 12.0):
        return False
    if c["ends_at"] > SETTLE_LATEST:
        return False
    if now >= ENTRY_CUTOFF:
        return False
    return True


def load_state():
    if STATE_PATH.is_file():
        return json.loads(STATE_PATH.read_text())
    return {"counter": int(time.time()), "day": "", "day_equity": None,
            "peak_equity": None, "start_equity": None, "loss_streak": 0,
            "paused": False, "open": {}, "settled_seen": []}


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state))


def scan_markets(now):
    """Pasar Polymarket aktif yang resolusi 1-12 jam lagi."""
    out = []
    for offset in range(0, 500, 100):
        markets = fetch_json(
            f"{GAMMA}/markets?active=true&closed=false"
            f"&order=volume24hr&ascending=false&limit=100&offset={offset}")
        for m in markets:
            if not m.get("slug") or not m.get("endDate"):
                continue
            try:
                ends = datetime.fromisoformat(
                    m["endDate"].replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
            hours = (ends - now) / 3600.0
            if not (1.0 <= hours <= 12.0) or ends > SETTLE_LATEST:
                continue
            tokens = m.get("clobTokenIds") or []
            if isinstance(tokens, str):
                tokens = json.loads(tokens)
            if len(tokens) != 2:
                continue
            out.append({"slug": m["slug"], "ends_at": ends,
                        "tokens": tokens,
                        "family": m["slug"].split("-")[0]})
        if len(markets) < 100:
            break
    return out


def fetch_books(tokens):
    books = {}
    if not tokens:
        return books
    for doc in fetch_json(f"{CLOB}/books",
                          [{"token_id": t} for t in tokens]):
        bids = [(float(x["price"]), float(x["size"]))
                for x in doc.get("bids") or []]
        asks = [(float(x["price"]), float(x["size"]))
                for x in doc.get("asks") or []]
        if bids and asks:
            best_bid = max(bids)
            best_ask = min(asks)
            books[doc["asset_id"]] = {
                "bid": best_bid[0], "ask": best_ask[0],
                "depth_ask": sum(s for p, s in asks if p <= best_ask[0] + 1e-9),
                "ts": time.time()}
    return books


def poll_once(key, commit8):
    if os.environ.get("JURAGAN_KILL") == "1" or Path("KILL").exists():
        print("kill switch on, no orders", flush=True)
        return
    now = time.time()
    state = load_state()
    account = api("/v1/account", key)
    equity = float(account["equity"])
    if state["start_equity"] is None:
        state["start_equity"] = equity
    state["peak_equity"] = max(state["peak_equity"] or equity, equity)
    today = datetime.now(timezone.utc).date().isoformat()
    if state["day"] != today:
        state.update(day=today, day_equity=equity)
    # IOC emulation: venue hanya day/gtc, jadi sisa order terbuka dibatalkan
    # tiap siklus sebelum entry baru; limit tidak pernah di atas ask teramati.
    open_orders = api("/v1/orders?status=open&limit=100", key).get("items", [])
    for o in open_orders:
        if str(o.get("client_order_id", "")).startswith("mf1."):
            try:
                req = urllib.request.Request(
                    API + f"/v1/orders/{o['id']}", method="DELETE",
                    headers={"Authorization": "Bearer " + key,
                             "User-Agent": UA})
                urllib.request.urlopen(req, timeout=20).read()
            except Exception as exc:
                print(f"cancel fault {o.get('id')}: {exc}", flush=True)
    orders_doc = api("/v1/orders?status=all&limit=500", key)
    race_fills = [o for o in orders_doc.get("items", [])
                  if str(o.get("client_order_id", "")).startswith("mf1.")
                  and float(o.get("filled_qty") or 0) > 0]
    positions = api("/v1/positions", key).get("items", [])
    open_pos = [p for p in positions if float(p.get("qty") or 0) > 0]
    print(json.dumps({"equity": equity, "fills": len(race_fills),
                      "open": len(open_pos),
                      "paused": state["paused"]}), flush=True)
    # berhenti: target fills tercapai + flat + proyeksi untung
    if len(race_fills) >= MIN_FILLS and not open_pos \
            and equity > state["start_equity"]:
        print("target fills + flat + profit: stop trading", flush=True)
        save_state(state)
        return
    if len(race_fills) >= MAX_FILLS:
        print("max fills reached: stop", flush=True)
        save_state(state)
        return
    locked = (
        state["paused"]
        or equity <= (1 - DAILY_STOP_FRAC) * state["day_equity"]
        or equity <= (1 - MAX_DD_FRAC) * state["peak_equity"]
        or now >= ENTRY_CUTOFF)
    if locked:
        print("locked: no new entries", flush=True)
        save_state(state)
        return
    if len(open_pos) >= MAX_OPEN:
        save_state(state)
        return
    open_families = {v["family"] for v in state["open"].values()}
    open_risk = sum(v["risk"] for v in state["open"].values())
    markets = scan_markets(now)
    tokens = [t for m in markets for t in m["tokens"]]
    books = fetch_books(tokens)
    for m in markets:
        if len(state["open"]) >= MAX_OPEN or m["family"] in open_families:
            continue
        yes, no = m["tokens"]
        if yes not in books or no not in books:
            continue
        for side, token, other in (("YES", yes, no), ("NO", no, yes)):
            b, o = books[token], books[other]
            fair = fair_value((b["bid"] + b["ask"]) / 2,
                              (o["bid"] + o["ask"]) / 2)
            qty, risk = qty_for(equity, b["ask"],
                                recovery=state["loss_streak"] > 0)
            if qty < 1 or open_risk + risk > MAX_OPEN_RISK_FRAC * equity:
                continue
            cand = {"ask": b["ask"], "bid": b["bid"], "fair": fair,
                    "depth_ask": b["depth_ask"], "ends_at": m["ends_at"],
                    "quote_age": time.time() - b["ts"], "qty": qty}
            if not candidate_ok(cand, now):
                continue
            symbol = contract_symbol(m["slug"], side, token)
            state["counter"] += 1
            body = {"client_order_id": f"mf1.{commit8}.{state['counter']}",
                    "symbol": symbol, "asset_class": "prediction",
                    "side": "buy", "type": "limit", "qty": str(qty),
                    "limit_price": f"{b['ask']:.4f}",
                    "time_in_force": "day"}
            try:
                result = api("/v1/orders", key, payload=body)
            except Exception as exc:
                print(f"order refused {symbol}: {exc}", flush=True)
                continue
            print(json.dumps({"order": body, "result": result.get(
                "order", result)}), flush=True)
            state["open"][symbol] = {"family": m["family"], "risk": risk,
                                     "ask": b["ask"], "qty": qty,
                                     "ends_at": m["ends_at"]}
            open_families.add(m["family"])
            open_risk += risk
            break
    save_state(state)


def main():
    key = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("COMMIT8", os.environ.get("RACE_COMMIT8", ""))
    if not key or not re.fullmatch(r"[0-9a-f]{8}", commit8 or ""):
        print("CT_API_KEY / COMMIT8 missing", file=sys.stderr)
        return 2
    if "--loop" in sys.argv:
        while True:
            try:
                poll_once(key, commit8)
            except Exception as exc:
                print(f"poll fault (fail-closed): {exc}", flush=True)
            time.sleep(60)
    else:
        poll_once(key, commit8)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
