"""Transparent, rule-based scoring. Every factor shows its inputs so a
judge (or a sceptical holder) can recompute the score by hand."""
from __future__ import annotations
import math, statistics

def _interp(x, points):
    """Piecewise-linear interpolation over sorted (x, score) points."""
    if x is None:
        return None
    if x <= points[0][0]:
        return float(points[0][1])
    if x >= points[-1][0]:
        return float(points[-1][1])
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return float(points[-1][1])

def daily_volatility_pct(prices):
    """Stdev of log returns, rescaled to a daily figure from the sample step."""
    pts = [(t, p) for t, p in prices if p and p > 0]
    if len(pts) < 10:
        return None
    rets = [math.log(pts[i][1] / pts[i-1][1]) for i in range(1, len(pts))]
    step_hours = statistics.median(
        [(pts[i][0] - pts[i-1][0]) / 3_600_000 for i in range(1, len(pts))]) or 1
    if len(rets) < 2:
        return None
    return round(statistics.pstdev(rets) * math.sqrt(24 / max(step_hours, 0.01)) * 100, 3)

def max_drawdown_pct(prices):
    peak, worst = None, 0.0
    for _, p in prices:
        if not p:
            continue
        peak = p if peak is None else max(peak, p)
        worst = min(worst, (p / peak - 1) * 100)
    return round(worst, 2)

def percentile_rank(value, population):
    pop = [v for v in population if v is not None]
    if value is None or not pop:
        return None
    return round(100.0 * sum(1 for v in pop if v <= value) / len(pop), 1)

def score_token(m, onchain=None):
    """m: normalised metrics dict. Returns (score_0_100, factors, red_flags)."""
    factors, flags = [], []
    def add(name, weight, score, detail):
        if score is None:
            factors.append({"name": name, "weight": weight, "score": None,
                            "detail": detail + " (unavailable — excluded, weights renormalised)"})
        else:
            factors.append({"name": name, "weight": weight,
                            "score": round(max(0.0, min(100.0, score)), 1), "detail": detail})

    vm = m.get("volume_mcap_ratio")
    add("Liquidity (24h volume / market cap)", 20,
        _interp(math.log10(vm), [(-3, 0), (-2, 50), (-1, 100)]) if vm else None,
        f"volume/mcap = {vm:.4f}" if vm else "volume or market cap missing")
    if vm is not None and vm < 0.005:
        flags.append(f"Thin liquidity: 24h volume is only {vm*100:.2f}% of market cap — exits may move the price.")

    vol = m.get("daily_volatility_pct")
    add("Volatility (30d, daily)", 15,
        _interp(vol, [(1, 95), (2, 80), (5, 50), (10, 15), (20, 0)]),
        f"daily volatility ≈ {vol}%" if vol is not None else "no price history")
    if vol is not None and vol > 8:
        flags.append(f"Very high volatility: ≈{vol}% daily stdev over 30 days.")

    ath_dd = m.get("ath_change_pct")
    add("Distance from all-time high", 15,
        _interp(ath_dd, [(-99, 0), (-90, 15), (-50, 60), (-20, 85), (0, 100)]),
        f"{ath_dd:.1f}% vs ATH" if ath_dd is not None else "ATH unknown")
    if ath_dd is not None and ath_dd < -85:
        flags.append(f"Deep drawdown: {ath_dd:.1f}% below all-time high.")

    conc = ((onchain or {}).get("concentration") or {}).get("top10_pct")
    add("Holder concentration (top 10 accounts)", 15,
        _interp(conc, [(10, 100), (20, 90), (50, 55), (80, 15), (95, 0)]),
        f"top-10 accounts hold {conc}% of supply" if conc is not None else "onchain data unavailable")
    if conc is not None and conc > 60:
        flags.append(f"Concentrated supply: top-10 accounts hold {conc}% (note: exchanges/pools can inflate this).")

    mint_acct = (onchain or {}).get("mint_account")
    if mint_acct:
        mint_auth, freeze_auth = mint_acct.get("mint_authority"), mint_acct.get("freeze_authority")
        auth_score = 100 if not mint_auth and not freeze_auth else 30 if mint_auth and not freeze_auth else 50 if freeze_auth and not mint_auth else 10
        add("Mint / freeze authority", 10, auth_score,
            f"mint authority {'ACTIVE ' + mint_auth if mint_auth else 'revoked/none'}; "
            f"freeze authority {'ACTIVE ' + freeze_auth if freeze_auth else 'revoked/none'}")
        if mint_auth:
            flags.append("Mint authority is still active — supply can be inflated by its holder.")
        if freeze_auth:
            flags.append("Freeze authority is still active — token accounts can be frozen.")
    else:
        add("Mint / freeze authority", 10, None, "onchain data unavailable")

    pct = m.get("peer_mcap_percentile")
    add("Peer percentile (market cap in category)", 15, pct,
        f"{pct}th percentile of category peers" if pct is not None else "no peer set")

    mom_vals = [v for v in (m.get("change_7d_pct"), m.get("change_30d_pct")) if v is not None]
    mom = statistics.mean(mom_vals) if mom_vals else None
    add("Momentum (avg 7d/30d change)", 10,
        _interp(mom, [(-50, 0), (-30, 10), (0, 50), (30, 90), (60, 100)]),
        f"avg momentum {mom:.1f}%" if mom is not None else "momentum unknown")

    circ, total = m.get("circulating_supply"), m.get("total_supply")
    if circ and total and total > 0 and circ / total < 0.35:
        flags.append(f"Only {100*circ/total:.0f}% of total supply circulates — future unlocks can dilute holders.")
    if m.get("market_cap_usd") and m["market_cap_usd"] < 1_000_000:
        flags.append("Micro-cap (<$1M market cap): manipulation and delisting risk are elevated.")

    avail = [f for f in factors if f["score"] is not None]
    total_w = sum(f["weight"] for f in avail)
    score = round(sum(f["score"] * f["weight"] for f in avail) / total_w, 1) if total_w else None
    return score, factors, flags

def why_moved(m, peers, chart=None):
    """Explain a sharp move vs category peers + volume. Pure function."""
    reasons = []
    chg = m.get("change_24h_pct")
    peer_chgs = [p.get("price_change_percentage_24h") for p in peers
                 if p.get("price_change_percentage_24h") is not None and p.get("id") != m.get("id")]
    peer_med = statistics.median(peer_chgs) if peer_chgs else None
    if chg is not None and peer_med is not None:
        excess = chg - peer_med
        if abs(excess) >= 5:
            reasons.append(f"Idiosyncratic move: {chg:+.1f}% in 24h vs category median {peer_med:+.1f}% "
                           f"(excess {excess:+.1f} pts) — driven by this token, not the sector.")
        elif abs(chg) >= 5:
            reasons.append(f"Sector-wide move: {chg:+.1f}% in 24h, in line with category median {peer_med:+.1f}%.")
        else:
            reasons.append(f"No sharp move: {chg:+.1f}% in 24h vs category median {peer_med:+.1f}%.")
    vols = [v for _, v in (chart or {}).get("total_volumes", []) if v]
    if vols and len(vols) > 24:
        recent, baseline = vols[-1], statistics.median(vols[:-24])
        if baseline and recent / baseline >= 2:
            reasons.append(f"Volume spike: latest volume is {recent/baseline:.1f}× the 30d median — "
                           "unusual attention/flow behind the move.")
        elif baseline:
            reasons.append(f"Volume normal: latest volume is {recent/baseline:.1f}× the 30d median.")
    vm = m.get("volume_mcap_ratio")
    peer_vm = [p["total_volume"] / p["market_cap"] for p in peers
               if p.get("market_cap") and p.get("total_volume")]
    if vm is not None and peer_vm:
        med = statistics.median(peer_vm)
        if med and vm / med >= 3:
            reasons.append(f"Turnover is {vm/med:.1f}× the category median — speculative churn, not quiet accumulation.")
    return reasons
