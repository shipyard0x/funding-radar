"""#6: static public dashboard of live funding-arb opportunities (rendered every scan).

Monetisation: every venue name links through the operator's referral code (REFS / env FUNDARB_REFS json).
"""
import html, json, os

REFS = {"HL": "https://app.hyperliquid.xyz/join/MAAZ", "Binance": "https://www.binance.com/en/futures",
        "Bybit": "https://www.bybit.com/trade/usdt", "Bitget": "https://www.bitget.com/futures",
        "Gate": "https://www.gate.io/futures", "dYdX": "https://dydx.trade"}


def refs():
    r = dict(REFS)
    try:
        r.update(json.loads(os.environ.get("FUNDARB_REFS", "{}")))
    except ValueError:
        pass
    return r


def _venue(v, R):
    base = v.split(":")[0]
    url = R.get("HL" if ":" in v else base, "#")
    return f'<a href="{html.escape(url)}" target="_blank" rel="noopener sponsored">{html.escape(v)}</a>'


def render(snap: dict, R: dict | None = None) -> str:
    R = R or refs()
    pct = lambda x: f"{x * 100:+.1f}%"
    rows = "".join(
        f"<tr><td><b>{html.escape(p['base'])}</b></td><td>{_venue(p['short'], R)}<span class=s>{pct(p['short_apr'])}</span></td>"
        f"<td>{_venue(p['long'], R)}<span class=s>{pct(p['long_apr'])}</span></td>"
        f"<td class=num><b>{p['spread'] * 100:.1f}%</b></td><td class=num>{p['net_7d'] * 100:.1f}%</td>"
        f"<td class=num>{p['breakeven_d']:.1f}d</td><td class=num>${p['min_vol'] / 1e6:,.1f}M</td></tr>"
        for p in snap["pairs"][:40] if p["spread"] > 0.05)
    ext = "".join(
        f"<tr><td><b>{html.escape(e['base'])}</b></td><td>{_venue(e['venue'] if not e.get('dex') else e['sym'], R)}</td>"
        f"<td class='num {'pos' if e['apr'] > 0 else 'neg'}'>{e['apr'] * 100:+.0f}%</td>"
        f"<td class=num>${e['vol'] / 1e6:,.1f}M</td></tr>" for e in snap["extremes"][:20])
    new = ", ".join(html.escape(f"{v}:{s}") for v, s in snap.get("new", [])) or "none this scan"
    ok = " · ".join(f"{k} {'✓' if v.startswith('ok') else '✗'}" for k, v in snap["status"].items())
    return f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Funding Arb Radar — live cross-exchange funding spreads</title>
<meta name=description content="Live delta-neutral funding-rate spreads across Hyperliquid, Bitget, Gate and dYdX. Refreshed every 10 minutes.">
<meta property=og:title content="Funding Arb Radar"><meta property=og:description content="Short the high side. Long the low side. Collect the gap. Live funding spreads, every 10 min.">
<meta property=og:image content="https://shipyard0x.github.io/funding-radar/og.png"><meta property=og:url content="https://shipyard0x.github.io/funding-radar/">
<meta name=twitter:card content=summary_large_image><meta name=twitter:image content="https://shipyard0x.github.io/funding-radar/og.png">
<link rel=icon href="icon.png"><meta http-equiv=refresh content=300>
<style>
:root{{--bg:#0b0d10;--card:#13161b;--line:#232832;--text:#e6e9ef;--mute:#8a93a3;--acc:#7cf2b0;--neg:#ff7a7a}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto}}
main{{max-width:1080px;margin:auto;padding:28px 16px}}h1{{font-size:26px;margin:0 0 4px;letter-spacing:-.02em}}
.sub{{color:var(--mute);margin-bottom:22px}}.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:18px;overflow-x:auto}}
h2{{font-size:15px;margin:0 0 10px;color:var(--acc);text-transform:uppercase;letter-spacing:.08em}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}th,td{{padding:7px 8px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}}
th{{color:var(--mute);font-weight:500;font-size:12px}}.num{{text-align:right}}.s{{color:var(--mute);margin-left:6px;font-size:12px}}
a{{color:var(--text);text-decoration:none;border-bottom:1px dotted var(--mute)}}a:hover{{color:var(--acc)}}
.pos{{color:var(--acc)}}.neg{{color:var(--neg)}}footer{{color:var(--mute);font-size:12px}}
</style></head><body><main>
<h1>Funding Arb Radar</h1><div class=sub>Delta-neutral funding spreads across Hyperliquid (incl. HIP-3 stock perps), Bitget, Gate and dYdX. Refreshed every 10 minutes.
Updated {html.escape(snap['ts'])} UTC · {ok}</div>
<div class=card style="border-color:var(--acc)"><b>New to Hyperliquid?</b> Most of these spreads have a Hyperliquid leg —
<a href="{html.escape(R.get('HL','#'))}" target="_blank" rel="noopener sponsored">sign up with our link for a 4% fee discount</a>.</div>
<div class=card><h2>Top spreads — short the high side, long the low side</h2><table>
<tr><th>Asset</th><th>Short (receives)</th><th>Long (pays)</th><th class=num>Spread APR</th><th class=num>Net 7d hold*</th><th class=num>Fee breakeven</th><th class=num>Min 24h vol</th></tr>
{rows or '<tr><td colspan=7>No spread above 5% right now.</td></tr>'}</table></div>
<div class=card><h2>Extreme funding (≥100% APR)</h2><table><tr><th>Asset</th><th>Venue</th><th class=num>Funding APR</th><th class=num>24h vol</th></tr>
{ext or '<tr><td colspan=4>None right now.</td></tr>'}</table></div>
<div class=card><h2>New Hyperliquid listings</h2>{new}</div>
<footer>*Net 7d = spread minus taker fees in+out on both legs, annualised over a 7-day hold. Funding rates change every hour;
spreads are a snapshot, not a promise. Basis, liquidation and exchange risk apply. Not financial advice. Some links are referral links.</footer>
</main></body></html>"""


def write(snap, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(snap))
