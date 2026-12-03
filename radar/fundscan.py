"""Funding Arb Radar — cross-venue funding scanner (ideas #1 cross-venue funding arb, #2 new-listing / extreme funding).

Pulls current funding, mark price and 24h volume from Hyperliquid (core + every HIP-3 dex) and
public CEX/DEX perp APIs, normalises to annualised % (APR), and ranks delta-neutral pairs:
    short the venue paying the highest funding, long the venue paying the lowest.
Every venue adapter is optional: an unreachable venue (e.g. geo-block) is reported and skipped.
"""
import json, os, time, datetime as dt
import requests

TAKER = {"HL": 0.00045, "HL-hip3": 0.0009, "Binance": 0.0005, "Bybit": 0.00055, "Bitget": 0.0006,
         "Gate": 0.0005, "dYdX": 0.0005}
UA = {"User-Agent": "Mozilla/5.0 hlbot-fundscan"}


def _get(url, **kw):
    r = requests.get(url, timeout=12, headers=UA, **kw)
    r.raise_for_status()
    return r.json()


def _post(url, body):
    r = requests.post(url, json=body, timeout=12, headers=UA)
    r.raise_for_status()
    return r.json()


def norm(sym: str) -> tuple[str, float]:
    """Return (base, multiplier) so price/multiplier is per 1 base unit. '1000PEPE'->('PEPE',1000), 'kPEPE'->('PEPE',1000)."""
    s = sym.upper().replace("-USD", "").replace("_USDT", "").replace("USDT", "").replace("-PERP", "")
    for p, m in (("1000000", 1e6), ("10000", 1e4), ("1000", 1000.0)):
        if s.startswith(p) and len(s) > len(p) and not s[len(p):].isdigit():
            return s[len(p):], m
    if sym.startswith("k") and len(sym) > 1 and sym[1:].isupper():
        return sym[1:].upper(), 1000.0
    return s, 1.0


def row(venue, sym, apr, mark, vol, oi=None, dex=None):
    base, mult = norm(sym)
    return dict(venue=venue, sym=sym, base=base, apr=apr, mark=mark / mult if mark else None,
                vol=vol, oi=oi, dex=dex)


# ---------------------------------------------------------------- adapters
def hyperliquid(url="https://api.hyperliquid.xyz/info"):
    out = []
    dexes = [None] + [d["name"] for d in (_post(url, {"type": "perpDexs"}) or []) if d]
    for dex in dexes:
        body = {"type": "metaAndAssetCtxs"} | ({"dex": dex} if dex else {})
        meta, ctx = _post(url, body)
        for u, c in zip(meta["universe"], ctx):
            if u.get("isDelisted"):
                continue
            mark = float(c.get("markPx") or 0)
            name = u["name"].split(":")[-1]
            out.append(row("HL" if dex is None else "HL-hip3", name if dex is None else f"{dex}:{name}",
                           float(c["funding"]) * 8760, mark, float(c.get("dayNtlVlm") or 0),
                           float(c.get("openInterest") or 0) * mark, dex))
            if dex:
                out[-1]["base"] = norm(name)[0]
    return out


def binance():
    prem = _get("https://fapi.binance.com/fapi/v1/premiumIndex")
    iv = {x["symbol"]: x.get("fundingIntervalHours", 8) for x in _get("https://fapi.binance.com/fapi/v1/fundingInfo")}
    vol = {x["symbol"]: float(x["quoteVolume"]) for x in _get("https://fapi.binance.com/fapi/v1/ticker/24hr")}
    return [row("Binance", p["symbol"], float(p["lastFundingRate"]) * 8760 / iv.get(p["symbol"], 8),
                float(p["markPrice"]), vol.get(p["symbol"], 0)) for p in prem if p["symbol"].endswith("USDT")]


def bybit():
    L = _get("https://api.bybit.com/v5/market/tickers", params={"category": "linear"})["result"]["list"]
    return [row("Bybit", x["symbol"], float(x["fundingRate"] or 0) * 8760 / float(x.get("fundingIntervalHour") or 8),
                float(x["markPrice"]), float(x["turnover24h"]), float(x.get("openInterestValue") or 0))
            for x in L if x["symbol"].endswith("USDT") and x.get("fundingRate")]


def bitget():
    L = _get("https://api.bitget.com/api/v2/mix/market/tickers", params={"productType": "USDT-FUTURES"})["data"]
    iv = {}
    try:   # per-symbol funding interval (1h/4h/8h); bulk endpoint, fall back to 8h
        for x in _get("https://api.bitget.com/api/v2/mix/market/current-fund-rate",
                      params={"productType": "USDT-FUTURES"})["data"]:
            h = x.get("fundingRateInterval") or x.get("ratePeriod")
            if h:
                iv[x["symbol"]] = float(h)
    except Exception:
        pass
    bitget.intervals_known = len(iv)
    return [row("Bitget", x["symbol"], float(x["fundingRate"] or 0) * 8760 / iv.get(x["symbol"], 8),
                float(x.get("markPrice") or x["lastPr"]), float(x.get("usdtVolume") or 0)) for x in L if x.get("fundingRate")]


def gate():
    C = {c["name"]: c for c in _get("https://api.gateio.ws/api/v4/futures/usdt/contracts")}
    T = {t["contract"]: t for t in _get("https://api.gateio.ws/api/v4/futures/usdt/tickers")}
    out = []
    for n, c in C.items():
        if c.get("in_delisting"):
            continue
        ih = float(c.get("funding_interval") or 28800) / 3600
        out.append(row("Gate", n, float(c["funding_rate"]) * 8760 / ih, float(c["mark_price"]),
                       float(T.get(n, {}).get("volume_24h_quote") or 0)))
    return out


def dydx():
    M = _get("https://indexer.dydx.trade/v4/perpetualMarkets")["markets"]
    return [row("dYdX", k, float(v.get("nextFundingRate") or 0) * 8760, float(v.get("oraclePrice") or 0),
                float(v.get("volume24H") or 0)) for k, v in M.items() if v.get("status") == "ACTIVE"]


VENUES = {"HL": hyperliquid, "Binance": binance, "Bybit": bybit, "Bitget": bitget, "Gate": gate, "dYdX": dydx}


def fetch_all(venues=VENUES, log=print):
    rows, status = [], {}
    for name, fn in venues.items():
        t = time.time()
        try:
            r = fn(); rows += r; status[name] = f"ok {len(r)} ({time.time() - t:.1f}s)"
            if hasattr(fn, "intervals_known"):
                status[name] += f" iv={fn.intervals_known}"
        except Exception as e:
            status[name] = f"FAIL {type(e).__name__}: {str(e)[:80]}"
    return rows, status


# ---------------------------------------------------------------- analysis
def pairs(rows, min_vol=1e6, hold_days=7):
    """Best short/long venue per base. Fees: taker in+out on both legs, amortised over hold_days."""
    by = {}
    for r in rows:
        if r["vol"] >= min_vol and r["mark"]:
            by.setdefault(r["base"], []).append(r)
    out = []
    for base, L in by.items():
        if len({x["venue"] + (x["dex"] or "") for x in L}) < 2:
            continue
        hi = max(L, key=lambda x: x["apr"]); lo = min(L, key=lambda x: x["apr"])
        if hi is lo:
            continue
        basis = hi["mark"] / lo["mark"] - 1
        if abs(basis) > 0.05:          # different asset under same ticker
            continue
        fees = 2 * (TAKER.get(hi["venue"], 0.0006) + TAKER.get(lo["venue"], 0.0006))
        spread = hi["apr"] - lo["apr"]
        out.append(dict(base=base, short=hi["venue"] if not hi["dex"] else hi["sym"], short_apr=hi["apr"],
                        long=lo["venue"] if not lo["dex"] else lo["sym"], long_apr=lo["apr"], spread=spread,
                        net_7d=spread - fees * 365 / hold_days, breakeven_d=fees / (spread / 365) if spread > 0 else 1e9,
                        basis_bp=basis * 1e4, min_vol=min(hi["vol"], lo["vol"]), fees_bp=fees * 1e4))
    return sorted(out, key=lambda x: -x["net_7d"])


def extremes(rows, min_vol=3e5, apr=1.0):
    return sorted([r for r in rows if abs(r["apr"]) >= apr and r["vol"] >= min_vol], key=lambda r: -abs(r["apr"]))


def new_listings(rows, known: set):
    cur = {(r["venue"], r["sym"]) for r in rows if r["venue"].startswith("HL")}
    return sorted(cur - known) if known else [], cur


# ---------------------------------------------------------------- runner
class Scanner:
    def __init__(self, out="data/fundarb", venues=VENUES):
        self.out, self.venues = out, venues
        os.makedirs(out, exist_ok=True)
        kp = os.path.join(out, "known_hl.json")
        self.known = set(map(tuple, json.load(open(kp)))) if os.path.exists(kp) else set()

    def scan(self, log=print):
        ts = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        rows, status = fetch_all(self.venues)
        self.last_rows = rows
        P, X = pairs(rows), extremes(rows)
        new, cur = new_listings(rows, self.known)
        if cur:
            self.known |= cur
            json.dump(sorted(self.known), open(os.path.join(self.out, "known_hl.json"), "w"))
        snap = dict(ts=ts, status=status, pairs=P[:60], extremes=X[:40], new=new, n_rows=len(rows))
        json.dump(snap, open(os.path.join(self.out, "latest.json"), "w"), default=float)
        from .dashboard import write
        write(json.loads(json.dumps(snap, default=float)), os.path.join(self.out, "index.html"))
        with open(os.path.join(self.out, "history.jsonl"), "a") as f:
            f.write(json.dumps(dict(ts=ts, pairs=[{k: p[k] for k in ("base", "short", "long", "spread", "min_vol")}
                                                  for p in P[:40]]), default=float) + "\n")
        log(f"{ts} venues: " + " | ".join(f"{k} {v}" for k, v in status.items()))
        for p in P[:8]:
            log(f"  {p['base']:10s} short {p['short']:<14s}{p['short_apr']*100:+7.1f}%  long {p['long']:<14s}"
                f"{p['long_apr']*100:+7.1f}%  spread {p['spread']*100:6.1f}%  net7d {p['net_7d']*100:6.1f}%  "
                f"BE {p['breakeven_d']:.1f}d  vol ${p['min_vol']/1e6:.1f}M")
        if new:
            log(f"  NEW HL listings: {new}")
        return snap
