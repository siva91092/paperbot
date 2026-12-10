"""SPY 0DTE credit spread paper bot for Alpaca. One file, standard library only.
Keys come from the APCA_API_KEY_ID and APCA_API_SECRET_KEY environment variables.
"""
import json, os, urllib.request, urllib.error, urllib.parse

PAPER = "https://paper-api.alpaca.markets"
DATA = "https://data.alpaca.markets"


def keys():
    kid = os.environ.get("APCA_API_KEY_ID")
    sec = os.environ.get("APCA_API_SECRET_KEY")
    if kid and sec:
        return kid, sec
    kv = {}
    with open("files/alpaca-keys.txt") as f:
        for line in f:
            line = line.strip()
            if not line or "=" not in line:
                continue
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip().strip('"').strip("'")
    return kv["APCA_API_KEY_ID"], kv["APCA_API_SECRET_KEY"]


def req(method, path, body=None, base=PAPER, params=None):
    kid, sec = keys()
    url = base + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("APCA-API-KEY-ID", kid)
    r.add_header("APCA-API-SECRET-KEY", sec)
    r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read().decode()
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %s %s: %s" % (e.code, path, e.read().decode()[:400]))
    return json.loads(raw) if raw.strip() else {}


def get(path, **kw):
    return req("GET", path, **kw)


def post(path, body, **kw):
    return req("POST", path, body, **kw)


def delete(path, **kw):
    return req("DELETE", path, **kw)


import csv
import datetime as dt
import os
import sys
import time
from zoneinfo import ZoneInfo


ET = ZoneInfo("America/New_York")
TARGET = 0.26          # credit as a share of the width
WIDTH = 1.0            # dollars
STOP_LOSS = 35.0       # dollars of loss per spread
QTY = 1
LOG = os.environ.get("PAPER_LOG", "files/paper_log.csv")
PNL = os.environ.get("PAPER_PNL", "files/pnl_log.csv")


# ---------------------------------------------------------------- helpers
def now_et():
    return dt.datetime.now(ET)


def spot():
    t = get("/v2/stocks/SPY/trades/latest", base=DATA)["trade"]["p"]
    q = get("/v2/stocks/SPY/quotes/latest", base=DATA)["quote"]
    mid = (q["bp"] + q["ap"]) / 2 if q.get("bp") and q.get("ap") else t
    return float(t), float(mid)


def chain(exp, kind="put"):
    """{strike: (bid, ask)} for puts or calls expiring on exp."""
    out, tok = {}, None
    while True:
        p = {"expiration_date": exp, "limit": 1000, "type": kind}
        if tok:
            p["page_token"] = tok
        d = get("/v1beta1/options/snapshots/SPY", base=DATA, params=p)
        for sym, s in d.get("snapshots", {}).items():
            q = s.get("latestQuote") or {}
            strike = int(sym[-8:]) / 1000.0
            out[strike] = (float(q.get("bp") or 0), float(q.get("ap") or 0))
        tok = d.get("next_page_token")
        if not tok:
            return out


def mid(ch, k):
    b, a = ch.get(k, (0, 0))
    if b <= 0 or a <= 0 or a - b > 0.60:
        return None
    return (b + a) / 2


def pick(ch, px, kind="put"):
    """First whole-dollar strike out where the credit is <= TARGET of the width."""
    base = int(round(px))
    for off in range(1, 200):
        if kind == "put":
            ks, kl = base - off, base - off - int(WIDTH)
        else:
            ks, kl = base + off, base + off + int(WIDTH)
        cs, cl = mid(ch, ks), mid(ch, kl)
        if cs is None or cl is None:
            continue
        credit = cs - cl
        if credit <= TARGET * WIDTH and credit >= 0.05:
            return ks, kl, round(credit, 2)
    return None


def occ(k, exp, kind="put"):
    d = dt.date.fromisoformat(exp)
    return "SPY%s%s%08d" % (d.strftime("%y%m%d"), "P" if kind == "put" else "C", int(k * 1000))


def direction():
    """Last Heikin-Ashi turn today: up sells a put spread, down sells a call spread.
    Free data is 15 minutes behind, so this sees bars up to about 15 min ago."""
    t = now_et()
    start = t.replace(hour=9, minute=30, second=0, microsecond=0)
    if start > t:
        return "put", "market not open yet, default put spread"
    d = get("/v2/stocks/SPY/bars", base=DATA, params={
        "timeframe": "5Min", "limit": 100, "feed": "iex",
        "start": start.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    bars = d.get("bars", [])
    if len(bars) < 2:
        return "put", "no bars yet, default put spread"
    ho, hc, po, pc = [], [], None, None
    for b in bars:
        x = (b["o"] + b["h"] + b["l"] + b["c"]) / 4.0
        y = (b["o"] + b["c"]) / 2.0 if po is None else (po + pc) / 2.0
        ho.append(y)
        hc.append(x)
        po, pc = y, x
    for i in range(len(bars) - 1, 0, -1):
        when = dt.datetime.fromisoformat(bars[i]["t"].replace("Z", "+00:00")) \
            .astimezone(ET).strftime("%H:%M")
        if hc[i] > ho[i] and hc[i - 1] <= ho[i - 1]:
            return "put", "turn up at %s" % when
        if hc[i] < ho[i] and hc[i - 1] >= ho[i - 1]:
            return "call", "turn down at %s" % when
    return "put", "no turn yet, default put spread"


def log(row):
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["stamp", "action", "short", "long", "credit", "debit",
                        "pnl", "equity", "note"])
        w.writerow(row)


def log_pnl(row):
    new = not os.path.exists(PNL)
    with open(PNL, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["stamp", "short", "long", "credit", "cost_to_close",
                        "open_pnl", "stop", "equity", "action"])
        w.writerow(row)


def wait_fill(oid, secs=45):
    end = time.time() + secs
    while time.time() < end:
        o = get("/v2/orders/" + oid)
        if o["status"] in ("filled", "canceled", "rejected", "expired"):
            return o
        time.sleep(5)
    return get("/v2/orders/" + oid)


def today_traded():
    """True if a spread was already opened today, so a second run does nothing."""
    t = now_et()
    start = t.replace(hour=0, minute=0, second=0, microsecond=0)
    orders = get("/v2/orders", params={
        "status": "all", "limit": 50, "direction": "desc",
        "after": start.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    for o in orders:
        if o.get("order_class") == "mleg" and o["status"] == "filled":
            return True
    return False


def open_spread():
    for p in get("/v2/positions"):
        if p["symbol"].startswith("SPY") and p.get("asset_class") == "us_option":
            return p
    return None


# ---------------------------------------------------------------- commands
def cmd_plan():
    px, mid_px = spot()
    exp = now_et().date().isoformat()
    kind, why = direction()
    ch = chain(exp, kind)
    got = pick(ch, mid_px, kind)
    print("SPY last %.2f  mid %.2f  expiry %s  %ss quoted %d  (%s)"
          % (px, mid_px, exp, kind, len(ch), why))
    if not got:
        print("no strike fits the 26% rule right now")
        return
    ks, kl, credit = got
    print("sell %s  buy %s" % (occ(ks, exp, kind), occ(kl, exp, kind)))
    print("credit %.2f -> $%.0f, max loss $%.0f, stop at debit %.2f ($%.0f loss)"
          % (credit, credit * 100, (WIDTH - credit) * 100, credit + STOP_LOSS / 100, STOP_LOSS))


def cmd_enter(force=False):
    t = now_et()
    if not get("/v2/clock")["is_open"]:
        print("market is closed - nothing sent")
        return
    if not force and not (dt.time(9, 55) <= t.time() <= dt.time(10, 50)):
        print("outside the entry window 09:55-10:50 ET - nothing sent")
        return
    if not force and (open_spread() or today_traded()):
        print("already traded today - nothing sent")
        return
    px, mid_px = spot()
    exp = t.date().isoformat()
    kind, why = direction()
    ch = chain(exp, kind)
    got = pick(ch, mid_px, kind)
    if not got:
        print("no strike fits the 26% rule - nothing sent")
        return
    ks, kl, credit = got
    short, long = occ(ks, exp, kind), occ(kl, exp, kind)
    print("SPY %.2f (%s) -> sell %s / buy %s at %.2f credit"
          % (mid_px, why, short, long, credit))

    oid = None
    for step in range(4):
        lim = -(credit - 0.01 * step)
        body = {"qty": str(QTY), "type": "limit", "time_in_force": "day",
                "order_class": "mleg", "limit_price": "%.2f" % lim,
                "legs": [{"symbol": short, "ratio_qty": "1", "side": "sell",
                          "position_intent": "sell_to_open"},
                         {"symbol": long, "ratio_qty": "1", "side": "buy",
                          "position_intent": "buy_to_open"}]}
        o = post("/v2/orders", body)
        oid = o["id"]
        print("sent limit %.2f (%s)" % (lim, o["status"]))
        o = wait_fill(oid, 40)
        if o["status"] == "filled":
            break
        if o["status"] in ("rejected", "canceled", "expired"):
            print("order %s: %s" % (o["status"], o.get("reject_reason")))
            return
        delete("/v2/orders/" + oid)
        print("no fill, trying 1 cent less credit")

    if o["status"] != "filled":
        print("could not fill - nothing open")
        return
    fill = float(o["filled_avg_price"])
    credit = abs(fill)
    print("FILLED at %.2f credit ($%.0f)" % (credit, credit * 100))

    # Alpaca does not take a stop order on a spread, so the stop is checked on
    # every scheduled run instead (see cmd_watch). A resting buy limit would
    # fill at once, because it is a buy at any price up to the limit.
    stop_px = round(credit + STOP_LOSS / 100, 2)
    eq = get("/v2/account")["equity"]
    log([t.isoformat(timespec="seconds"), "enter", short, long, "%.2f" % credit, "",
         "", eq, "stop at %.2f, checked each run" % stop_px])
    print("stop level %.2f (max loss $%.0f) - checked on every run"
          % (stop_px, STOP_LOSS))


def cmd_status():
    a = get("/v2/account")
    print("equity $%s  cash $%s  options buying power $%s"
          % (a["equity"], a["cash"], a["options_buying_power"]))
    pos = get("/v2/positions")
    if not pos:
        print("no open position")
    for p in pos:
        print("position %s qty %s avg %.2f  now %.2f  P/L %s"
              % (p["symbol"], p["qty"], float(p["avg_entry_price"]),
                 float(p["current_price"]), p["unrealized_pl"]))
    for o in get("/v2/orders", params={"status": "open", "limit": 20}):
        print("open order %s %s %s %s limit %s"
              % (o["id"][:8], o["side"], o["type"], o["status"], o.get("limit_price")))
    c = get("/v2/clock")
    print("market open:", c["is_open"], " now:", c["timestamp"][:19])


def cmd_stop():
    """Put the $35 stop back on an open spread (if it was rejected or canceled)."""
    legs = [p for p in get("/v2/positions") if p["symbol"].startswith("SPY")]
    if len(legs) < 2:
        print("no spread open - nothing to protect")
        return
    for o in get("/v2/orders", params={"status": "open", "limit": 20}):
        print("an order is already open: %s %s" % (o["id"][:8], o["status"]))
        return
    short = [p for p in legs if float(p["qty"]) < 0][0]
    long = [p for p in legs if float(p["qty"]) > 0][0]
    credit = float(short["avg_entry_price"]) - float(long["avg_entry_price"])
    lim = round(credit + STOP_LOSS / 100, 2)
    s = post("/v2/orders", {
        "qty": str(int(abs(float(short["qty"])))), "type": "limit",
        "time_in_force": "day", "order_class": "mleg", "limit_price": "%.2f" % lim,
        "legs": [{"symbol": short["symbol"], "ratio_qty": "1", "side": "buy",
                  "position_intent": "buy_to_close"},
                 {"symbol": long["symbol"], "ratio_qty": "1", "side": "sell",
                  "position_intent": "sell_to_close"}]})
    s = get("/v2/orders/" + s["id"])
    print("stop at %.2f -> %s %s" % (lim, s["status"], s.get("reject_reason") or ""))


def cmd_close(force=False, note="manual close"):
    pos = open_spread()
    if not pos:
        print("no spread open - nothing to close")
        return
    if not force and now_et().time() < dt.time(15, 30):
        print("too early to close (before 15:30 ET) - nothing sent")
        return
    for o in get("/v2/orders", params={"status": "open", "limit": 20}):
        delete("/v2/orders/" + o["id"])
        print("canceled resting order", o["id"][:8])
    legs = [p for p in get("/v2/positions") if p["symbol"].startswith("SPY")]
    short = [p for p in legs if float(p["qty"]) < 0][0]
    long = [p for p in legs if float(p["qty"]) > 0][0]
    d = short["symbol"][-15:-9]
    exp = "20%s-%s-%s" % (d[0:2], d[2:4], d[4:6])
    kind = "put" if short["symbol"][-9] == "P" else "call"
    ch = chain(exp, kind)
    ks = int(short["symbol"][-8:]) / 1000.0
    kl = int(long["symbol"][-8:]) / 1000.0
    cs, cl = mid(ch, ks), mid(ch, kl)
    debit = round((cs or 0) - (cl or 0), 2)
    o = None
    for step in range(6):
        lim = max(0.01, debit + 0.02 * step)
        o = post("/v2/orders", {
            "qty": str(int(abs(float(short["qty"])))), "type": "limit",
            "time_in_force": "day", "order_class": "mleg",
            "limit_price": "%.2f" % lim,
            "legs": [{"symbol": short["symbol"], "ratio_qty": "1", "side": "buy",
                      "position_intent": "buy_to_close"},
                     {"symbol": long["symbol"], "ratio_qty": "1", "side": "sell",
                      "position_intent": "sell_to_close"}]})
        print("close sent at debit %.2f" % lim)
        o = wait_fill(o["id"], 40)
        if o["status"] == "filled":
            break
        if o["status"] in ("rejected", "canceled", "expired"):
            print("close %s: %s" % (o["status"], o.get("reject_reason")))
            return
        delete("/v2/orders/" + o["id"])
    if o["status"] != "filled":
        print("could not close - check the dashboard")
        return
    debit = float(o["filled_avg_price"])
    pnl = (float(short["avg_entry_price"]) - float(long["avg_entry_price"]) - debit) * 100
    eq = get("/v2/account")["equity"]
    print("CLOSED at %.2f debit, P/L $%.0f, equity $%s" % (debit, pnl, eq))
    log([now_et().isoformat(timespec="seconds"), "close", short["symbol"], long["symbol"],
         "", "%.2f" % debit, "%.0f" % pnl, eq, note])


def cmd_report():
    if not os.path.exists(LOG):
        print("no trades logged yet")
        return
    rows = list(csv.DictReader(open(LOG)))
    pnl = [float(r["pnl"]) for r in rows if r["action"] == "close" and r["pnl"]]
    print("trades closed: %d" % len(pnl))
    if pnl:
        wins = sum(1 for x in pnl if x > 0)
        print("wins %d / %d (%.0f%%)" % (wins, len(pnl), 100.0 * wins / len(pnl)))
        print("total P/L $%.0f   best $%.0f   worst $%.0f"
              % (sum(pnl), max(pnl), min(pnl)))
    print("equity now $%s" % get("/v2/account")["equity"])


def parse_occ(sym):
    kind = "call" if sym[-9] == "C" else "put"
    exp = "20%s-%s-%s" % (sym[3:5], sym[5:7], sym[7:9])
    return exp, kind, int(sym[-8:]) / 1000.0


def last_enter():
    if not os.path.exists(LOG):
        return None
    for r in reversed(list(csv.DictReader(open(LOG)))):
        if r["action"] == "enter":
            return r
    return None


def quote_age(short, long):
    """Say how old the option quotes are - old quotes make the stop fire late."""
    try:
        q = get("/v1beta1/options/snapshots", base=DATA,
                    params={"symbols": short + "," + long}).get("snapshots", {})
    except RuntimeError:
        q = {}
    ages = []
    for sym in (short, long):
        t = (q.get(sym, {}).get("latestQuote") or {}).get("t")
        if not t:
            continue
        ts = dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
        ages.append((now_et() - ts).total_seconds() / 60.0)
    if not ages:
        print("quote time not given by the broker")
        return
    age = max(ages)
    print("last option quote %.1f min old" % age)
    if age > 5:
        print("WARNING: the quotes are %.0f min old - the stop can fire late" % age)


def cmd_watch():
    """The stop: close the spread when buying it back costs credit + $35."""
    pos = open_spread()
    if not pos:
        print("no spread open - nothing to check")
        return
    row = last_enter()
    if not row or not row.get("short"):
        print("no entry in the log - cannot check the stop")
        return
    credit = float(row["credit"])
    short, long = row["short"], row["long"]
    exp, kind, ks = parse_occ(short)
    ch = chain(exp, kind)
    cs, cl = mid(ch, ks), mid(ch, parse_occ(long)[2])
    if cs is None or cl is None:
        print("no quotes right now - cannot check the stop")
        return
    cost = cs - cl
    stop_px = credit + STOP_LOSS / 100
    print("entry credit %.2f | cost to close now %.2f | stop %.2f"
          % (credit, cost, stop_px))
    quote_age(short, long)
    if cost >= stop_px:
        print("STOP HIT - closing now")
        cmd_close(force=True, note="stop hit")
    else:
        print("stop not hit - hold")


def cmd_track():
    """Every scheduled run: write the open spread's P/L to its own file.
    Close the spread at once if the stop is hit."""
    pos = open_spread()
    if not pos:
        print("no spread open - nothing to record")
        return
    row = last_enter()
    if not row or not row.get("short"):
        print("no entry in the log - cannot record the P/L")
        return
    credit = float(row["credit"])
    short, long = row["short"], row["long"]
    exp, kind, ks = parse_occ(short)
    ch = chain(exp, kind)
    cs, cl = mid(ch, ks), mid(ch, parse_occ(long)[2])
    if cs is None or cl is None:
        print("no quotes right now - nothing recorded")
        return
    cost = round(cs - cl, 2)
    stop_px = round(credit + STOP_LOSS / 100, 2)
    pnl = round((credit - cost) * 100)
    eq = get("/v2/account")["equity"]
    act = "stop hit" if cost >= stop_px else "hold"
    log_pnl([now_et().isoformat(timespec="seconds"), short, long, "%.2f" % credit,
             "%.2f" % cost, "%.0f" % pnl, "%.2f" % stop_px, eq, act])
    print("credit %.2f | cost now %.2f | open P/L $%.0f | stop %.2f -> %s"
          % (credit, cost, pnl, stop_px, act))
    if act == "stop hit":
        print("STOP HIT - closing now")
        cmd_close(force=True, note="stop hit")


def cmd_auto():
    """What the scheduled job runs: decide from the clock, do one thing, stop."""
    t = now_et()
    print("now %s ET" % t.strftime("%Y-%m-%d %H:%M"))
    if not get("/v2/clock")["is_open"]:
        print("market closed - nothing to do")
        return
    if dt.time(9, 55) <= t.time() <= dt.time(10, 50):
        if open_spread() or today_traded():
            print("already traded today - nothing to do")
            return
        cmd_enter()
        return
    if not open_spread():
        print("no spread open - nothing to do")
        return
    if dt.time(15, 45) <= t.time() <= dt.time(15, 58):
        cmd_close()
        return
    cmd_watch()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "close" and "--force" in sys.argv:
        cmd_close(force=True)
    elif cmd == "enter" and "--force" in sys.argv:
        cmd_enter(force=True)
    else:
        {"plan": cmd_plan, "enter": cmd_enter, "status": cmd_status,
         "close": cmd_close, "stop": cmd_stop, "report": cmd_report,
         "auto": cmd_auto, "watch": cmd_watch, "track": cmd_track}[cmd]()
