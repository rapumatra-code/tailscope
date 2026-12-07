"""Report assembly + Markdown memo + self-contained HTML dashboard.
Every figure carries its source endpoint and capture timestamp."""
from __future__ import annotations
import html, json
from .scoring import score_token, why_moved, daily_volatility_pct, max_drawdown_pct, percentile_rank

ATTRIBUTION = "Data by CoinGecko"

def _usd(v):
    if v is None: return "n/a"
    if abs(v) >= 1e9: return f"${v/1e9:.2f}B"
    if abs(v) >= 1e6: return f"${v/1e6:.2f}M"
    if abs(v) >= 1e3: return f"${v/1e3:.1f}K"
    return f"${v:,.4g}"

def build_report(coin, chart, peers, onchain, captured_at, category=None, mode="live"):
    md = coin.get("market_data") or {}
    def usd_field(k):
        v = md.get(k)
        return v.get("usd") if isinstance(v, dict) else v
    price, mcap, vol = usd_field("current_price"), usd_field("market_cap"), usd_field("total_volume")
    _stable = {"USDT","USDC","USDS","DAI","PYUSD","USDE","FDUSD","TUSD","USD1"}
    peers = [p for p in (peers or []) if (p.get("symbol") or "").upper() not in _stable]
    metrics = {
        "id": coin.get("id"), "name": coin.get("name"),
        "symbol": (coin.get("symbol") or "").upper(),
        "price_usd": price, "market_cap_usd": mcap, "volume_24h_usd": vol,
        "volume_mcap_ratio": round(vol / mcap, 6) if vol and mcap else None,
        "ath_usd": usd_field("ath"), "ath_change_pct": usd_field("ath_change_percentage"),
        "change_24h_pct": md.get("price_change_percentage_24h"),
        "change_7d_pct": md.get("price_change_percentage_7d"),
        "change_30d_pct": md.get("price_change_percentage_30d"),
        "circulating_supply": md.get("circulating_supply"),
        "total_supply": md.get("total_supply"), "max_supply": md.get("max_supply"),
        "market_cap_rank": coin.get("market_cap_rank"),
        "categories": coin.get("categories") or [],
        "solana_mint": (coin.get("platforms") or {}).get("solana"),
        "daily_volatility_pct": daily_volatility_pct((chart or {}).get("prices", [])),
        "max_drawdown_30d_pct": max_drawdown_pct((chart or {}).get("prices", [])),
        "peer_category": category,
        "peer_mcap_percentile": percentile_rank(mcap, [p.get("market_cap") for p in peers]),
    }
    score, factors, flags = score_token(metrics, onchain)
    evidence = [
        {"figure": k, "value": metrics[k], "source": f"CoinGecko GET /coins/{metrics['id']}",
         "captured_at": captured_at}
        for k in ("price_usd", "market_cap_usd", "volume_24h_usd", "ath_usd",
                  "ath_change_pct", "change_24h_pct", "change_7d_pct", "change_30d_pct",
                  "circulating_supply", "total_supply", "max_supply")]
    evidence += [
        {"figure": "daily_volatility_pct / max_drawdown_30d_pct (derived)",
         "value": [metrics["daily_volatility_pct"], metrics["max_drawdown_30d_pct"]],
         "source": f"CoinGecko GET /coins/{metrics['id']}/market_chart?vs_currency=usd&days=30",
         "captured_at": captured_at},
        {"figure": "peer_mcap_percentile (derived)", "value": metrics["peer_mcap_percentile"],
         "source": f"CoinGecko GET /coins/markets?category={category}", "captured_at": captured_at},
    ]
    if onchain:
        evidence.append({"figure": "onchain mint/concentration", "value": onchain.get("status"),
                         "source": "Solana JSON-RPC getAccountInfo/getTokenSupply/getTokenLargestAccounts",
                         "captured_at": captured_at})
    return {
        "tool": "TailScope", "mode": mode, "captured_at": captured_at,
        "attribution": ATTRIBUTION, "metrics": metrics, "score": score,
        "factors": factors, "red_flags": flags,
        "why_moved": why_moved(metrics, peers, chart),
        "peers": [{"id": p.get("id"), "symbol": (p.get("symbol") or "").upper(),
                   "market_cap": p.get("market_cap"), "total_volume": p.get("total_volume"),
                   "change_24h_pct": p.get("price_change_percentage_24h")} for p in peers[:15]],
        "onchain": onchain, "evidence": evidence,
        "chart_prices": (chart or {}).get("prices", []),
        "chart_volumes": (chart or {}).get("total_volumes", []),
        "disclaimer": "Informational due-diligence aid, not financial advice. Verify before acting.",
    }

def render_markdown(r):
    m = r["metrics"]
    lines = [
        f"# TailScope due-diligence memo — {m['name']} ({m['symbol']})", "",
        f"**Score: {r['score']}/100** · Mode: {r['mode']} · Captured: {r['captured_at']} · {ATTRIBUTION}",
        "", "## Snapshot (source: CoinGecko `/coins/" + str(m["id"]) + f"`, captured {r['captured_at']})", "",
        f"- Price: {_usd(m['price_usd'])} · Market cap: {_usd(m['market_cap_usd'])} (rank {m['market_cap_rank']})",
        f"- 24h volume: {_usd(m['volume_24h_usd'])} (volume/mcap {m['volume_mcap_ratio']})",
        f"- Change 24h/7d/30d: {m['change_24h_pct']}% / {m['change_7d_pct']}% / {m['change_30d_pct']}%",
        f"- ATH: {_usd(m['ath_usd'])} ({m['ath_change_pct']}% vs ATH)",
        f"- Supply circulating/total/max: {m['circulating_supply']} / {m['total_supply']} / {m['max_supply']}",
        f"- Categories: {', '.join(m['categories'])}",
        f"- Solana mint: `{m['solana_mint']}`",
        "", "## Why it moved", "",
    ] + [f"- {w}" for w in r["why_moved"]] + [
        "", "## Score decomposition (transparent rules, weights renormalise when data is missing)", "",
        "| Factor | Weight | Score | Inputs |", "|---|---:|---:|---|",
    ] + [f"| {f['name']} | {f['weight']} | {f['score'] if f['score'] is not None else '—'} | {f['detail']} |"
         for f in r["factors"]] + [
        "", "## Red flags", "",
    ] + ([f"- ⚠️ {f}" for f in r["red_flags"]] or ["- None triggered by the current rules."]) + [
        "", f"## Category peers ({m['peer_category']}, source: CoinGecko `/coins/markets`)", "",
        "| Token | Market cap | 24h volume | 24h % |", "|---|---:|---:|---:|",
    ] + [f"| {p['symbol']} | {_usd(p['market_cap'])} | {_usd(p['total_volume'])} | {p['change_24h_pct']} |"
         for p in r["peers"][:10]] + [
        "", "## Solana onchain", "",
    ]
    oc = r.get("onchain")
    if not oc:
        lines.append("- Not checked (no Solana mint known for this token).")
    elif oc.get("status") != "ok":
        lines.append(f"- Status: {oc.get('status')}. " + " ".join(oc.get("notes", [])))
    else:
        ma = oc.get("mint_account") or {}
        conc = oc.get("concentration") or {}
        lines += [
            f"- Mint: `{oc['mint']}` (owner program `{oc.get('owner_program')}`)",
            f"- Mint authority: {ma.get('mint_authority') or 'revoked/none'} · Freeze authority: {ma.get('freeze_authority') or 'revoked/none'}",
            f"- Onchain supply: {ma.get('supply')} (decimals {ma.get('decimals')})",
            f"- Concentration: top-1 {conc.get('top1_pct')}% · top-10 {conc.get('top10_pct')}% · top-20 {conc.get('top20_pct')}%",
        ] + [f"- Note: {n}" for n in oc.get("notes", [])]
    lines += ["", "## Evidence bundle", "",
              "Every figure above is listed with its source endpoint and timestamp in `evidence.json`.",
              "", f"_{ATTRIBUTION}. {r['disclaimer']}_", ""]
    return "\n".join(lines)

def _svg_chart(prices, volumes, w=860, h=260):
    pts = [(t, p) for t, p in prices if p]
    if len(pts) < 2:
        return "<p>No chart data.</p>"
    lo, hi = min(p for _, p in pts), max(p for _, p in pts)
    span = (hi - lo) or 1
    step = max(1, len(pts) // 220)
    sampled = pts[::step]
    coords = " ".join(f"{i/(len(sampled)-1)*w:.1f},{h-18-(p-lo)/span*(h-36):.1f}"
                      for i, (_, p) in enumerate(sampled))
    vmax = max((v for _, v in volumes if v), default=1) or 1
    bars = "".join(
        f'<rect x="{i/(len(volumes[::step])-1)*w:.1f}" y="{h-40*v/vmax:.1f}" width="3" '
        f'height="{40*v/vmax:.1f}" fill="#3b82f655"/>' for i, (_, v) in enumerate(volumes[::step]) if v)
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="30 day price chart">'
            f'{bars}<polyline points="{coords}" fill="none" stroke="#22c55e" stroke-width="2"/>'
            f'<text x="6" y="16" fill="#94a3b8" font-size="12">30d price (USD) · high {_usd(hi)} · low {_usd(lo)}</text></svg>')

def render_html(r):
    m = r["metrics"]
    esc = html.escape
    factor_rows = "".join(
        f'<div class="factor"><span>{esc(f["name"])} <small>(w{f["weight"]})</small></span>'
        f'<div class="bar"><i style="width:{f["score"] or 0}%"></i></div>'
        f'<b>{f["score"] if f["score"] is not None else "—"}</b><small>{esc(f["detail"])}</small></div>'
        for f in r["factors"])
    peer_rows = "".join(
        f'<tr{" class=self" if p["id"] == m["id"] else ""}><td>{esc(p["symbol"])}</td>'
        f'<td>{_usd(p["market_cap"])}</td><td>{_usd(p["total_volume"])}</td>'
        f'<td>{p["change_24h_pct"] if p["change_24h_pct"] is not None else "n/a"}</td></tr>'
        for p in r["peers"][:10])
    flags = "".join(f"<li>⚠️ {esc(f)}</li>" for f in r["red_flags"]) or "<li>None triggered.</li>"
    why = "".join(f"<li>{esc(w)}</li>" for w in r["why_moved"])
    oc = r.get("onchain") or {}
    if oc.get("status") == "ok":
        ma, conc = oc.get("mint_account") or {}, oc.get("concentration") or {}
        onchain_html = (f"<p>Mint <code>{esc(str(oc.get('mint')))}</code></p><ul>"
                        f"<li>Mint authority: {esc(str(ma.get('mint_authority') or 'revoked/none'))}</li>"
                        f"<li>Freeze authority: {esc(str(ma.get('freeze_authority') or 'revoked/none'))}</li>"
                        f"<li>Supply: {ma.get('supply')} · decimals {ma.get('decimals')}</li>"
                        f"<li>Top-10 concentration: {conc.get('top10_pct')}%</li></ul>")
    elif oc:
        onchain_html = f"<p>Onchain status: {esc(str(oc.get('status')))}. {esc(' '.join(oc.get('notes', [])))}</p>"
    else:
        onchain_html = "<p>Not checked (no Solana mint known).</p>"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TailScope — {esc(str(m['name']))} ({esc(str(m['symbol']))})</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b1220;color:#e2e8f0;margin:0;padding:24px}}
main{{max-width:920px;margin:auto}} .card{{background:#111c30;border:1px solid #1e293b;border-radius:14px;padding:18px;margin:14px 0}}
.score{{font-size:52px;font-weight:800;color:#22c55e}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}
.kpi b{{display:block;font-size:20px}} .factor{{display:grid;grid-template-columns:1fr 160px 44px;gap:10px;align-items:center;margin:8px 0}}
.factor small{{grid-column:1/-1;color:#94a3b8}} .bar{{background:#1e293b;border-radius:6px;height:12px}}
.bar i{{display:block;height:100%;background:#22c55e;border-radius:6px}} table{{width:100%;border-collapse:collapse}}
td,th{{padding:6px;border-bottom:1px solid #1e293b;text-align:left}} tr.self{{background:#14532d55}}
code{{word-break:break-all}} footer{{color:#94a3b8;font-size:13px}}</style></head><body><main>
<h1>🔭 TailScope — {esc(str(m['name']))} ({esc(str(m['symbol']))})</h1>
<p>Mode: {esc(r['mode'])} · Captured {esc(r['captured_at'])} · {ATTRIBUTION}</p>
<section class="card"><div class="score">{r['score']}<small>/100</small></div>
<div class="grid">
<div class="kpi">Price<b>{_usd(m['price_usd'])}</b></div>
<div class="kpi">Market cap<b>{_usd(m['market_cap_usd'])}</b></div>
<div class="kpi">24h volume<b>{_usd(m['volume_24h_usd'])}</b></div>
<div class="kpi">24h / 7d / 30d<b>{m['change_24h_pct']}% / {m['change_7d_pct']}% / {m['change_30d_pct']}%</b></div>
<div class="kpi">vs ATH<b>{m['ath_change_pct']}%</b></div>
<div class="kpi">Daily volatility<b>{m['daily_volatility_pct']}%</b></div>
</div>{_svg_chart(r['chart_prices'], r['chart_volumes'])}</section>
<section class="card"><h2>Why it moved</h2><ul>{why}</ul></section>
<section class="card"><h2>Score decomposition</h2>{factor_rows}</section>
<section class="card"><h2>Red flags</h2><ul>{flags}</ul></section>
<section class="card"><h2>Solana onchain</h2>{onchain_html}</section>
<section class="card"><h2>Category peers ({esc(str(m['peer_category']))})</h2>
<table><tr><th>Token</th><th>Market cap</th><th>24h volume</th><th>24h %</th></tr>{peer_rows}</table></section>
<footer>{ATTRIBUTION}. {esc(r['disclaimer'])} Sources and timestamps for every figure are in the JSON evidence bundle.</footer>
</main></body></html>"""

def evidence_json(r):
    slim = {k: v for k, v in r.items() if k not in ("chart_prices", "chart_volumes")}
    return json.dumps(slim, indent=2, default=str)
