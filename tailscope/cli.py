"""TailScope CLI: report / watch / demo / serve."""
from __future__ import annotations
import argparse, datetime, json, sys, time
from pathlib import Path
from .coingecko import CoinGecko, CoinGeckoError, slugify_category
from .solana import SolanaRPC
from .report import build_report, render_markdown, render_html, evidence_json
from .scoring import why_moved

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "fixtures" / "jupiter-exchange-solana.json"

def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

def pick_category(coin):
    cats = coin.get("categories") or []
    for preferred in ("Solana Ecosystem", "Decentralized Finance (DeFi)"):
        if preferred in cats:
            return slugify_category(preferred)
    return slugify_category(cats[0]) if cats else None

def live_report(query, cg=None, rpc=None, skip_onchain=False):
    cg = cg or CoinGecko()
    rpc = rpc or SolanaRPC()
    coin_id, mint, note = cg.resolve(query)
    print(f"[resolve] {note}", file=sys.stderr)
    onchain_note = None
    if mint and not coin_id:
        try:
            coin = cg.coin_by_solana_contract(mint)
            coin_id = coin["id"]
        except CoinGeckoError as e:
            raise SystemExit(f"CoinGecko has no coin for mint {mint} ({e}). "
                             "Try the coin id or ticker instead.")
        try:
            onchain_note = cg.onchain_token(mint)
        except CoinGeckoError as e:
            print(f"[onchain-api] CoinGecko onchain endpoint unavailable ({e}); "
                  "falling back to Solana RPC only.", file=sys.stderr)
    else:
        coin = cg.coin(coin_id)
        mint = mint or (coin.get("platforms") or {}).get("solana")
    chart = cg.market_chart(coin_id, days=30)
    category = pick_category(coin)
    peers = []
    if category:
        try:
            peers = cg.markets(category=category, per_page=50)
        except CoinGeckoError as e:
            print(f"[peers] category fetch failed: {e}", file=sys.stderr)
    onchain = None
    if mint and not skip_onchain:
        onchain = rpc.mint_report(mint)
        if onchain_note:
            onchain["coingecko_onchain"] = onchain_note.get("data", onchain_note)
    return build_report(coin, chart, peers, onchain, now_iso(), category, mode="live")

def demo_report():
    fx = json.loads(FIXTURE.read_text())
    eps = fx["endpoints"]
    coin = eps["/coins/jupiter-exchange-solana"]
    chart = eps["/coins/jupiter-exchange-solana/market_chart?vs_currency=usd&days=30"]
    peers = eps["/coins/markets?vs_currency=usd&category=solana-ecosystem"]
    onchain = {"mint": (coin.get("platforms") or {}).get("solana"),
               "status": "rpc_unreachable",
               "notes": ["Demo mode is offline: Solana RPC was not called. "
                         "Run a live report to populate mint authority and holder concentration."]}
    r = build_report(coin, chart, peers, onchain, fx["captured_at"],
                     "solana-ecosystem", mode=f"demo (recorded fixture, captured {fx['captured_at']})")
    return r

def write_outputs(r, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "memo.md").write_text(render_markdown(r))
    (out / "evidence.json").write_text(evidence_json(r))
    (out / "dashboard.html").write_text(render_html(r))
    return out

def print_summary(r, out=None):
    m = r["metrics"]
    print(f"\n🔭 TailScope — {m['name']} ({m['symbol']})  [{r['mode']}]")
    print(f"   Score {r['score']}/100 · price ${m['price_usd']} · mcap ${m['market_cap_usd']:,.0f} "
          f"· 24h {m['change_24h_pct']}% · vs ATH {m['ath_change_pct']}%")
    for w in r["why_moved"]:
        print(f"   • {w}")
    for f in r["red_flags"]:
        print(f"   ⚠️  {f}")
    oc = r.get("onchain") or {}
    if oc.get("status") and oc["status"] != "ok":
        print(f"   Solana onchain: {oc['status']} — {' '.join(oc.get('notes', []))}")
    print("   Data by CoinGecko. Not financial advice.")
    if out:
        print(f"   Wrote {out}/memo.md, evidence.json, dashboard.html")

def cmd_report(args):
    r = live_report(args.query, skip_onchain=args.skip_onchain)
    out = write_outputs(r, args.out or f"out/{r['metrics']['id']}")
    print_summary(r, out)

def cmd_demo(args):
    r = demo_report()
    out = write_outputs(r, args.out or "out/demo")
    print(f"Offline demo from recorded CoinGecko fixture (captured {r['captured_at']}). "
          "Numbers are real captured data, not live.")
    print_summary(r, out)

def cmd_watch(args):
    cg = CoinGecko()
    ids = []
    for q in args.ids:
        cid, mint, note = cg.resolve(q)
        if cid:
            ids.append(cid)
        print(f"[resolve] {q}: {note}", file=sys.stderr)
    while True:
        rows = cg.markets(ids=ids, per_page=len(ids))
        peers = cg.markets(category="solana-ecosystem", per_page=50)
        print(f"\n[{now_iso()}] watch {', '.join(ids)} (Data by CoinGecko)")
        for row in rows:
            chg = row.get("price_change_percentage_24h") or 0
            flag = "🚨 SHARP MOVE" if abs(chg) >= args.threshold else "  ok"
            print(f"{flag} {row['symbol'].upper():8s} ${row['current_price']}  24h {chg:+.2f}%  "
                  f"vol/mcap {(row['total_volume']/row['market_cap'] if row.get('market_cap') else 0):.4f}")
            if abs(chg) >= args.threshold:
                m = {"id": row["id"], "change_24h_pct": chg,
                     "volume_mcap_ratio": row["total_volume"] / row["market_cap"] if row.get("market_cap") else None}
                for reason in why_moved(m, peers):
                    print(f"      why: {reason}")
        if not args.interval:
            break
        time.sleep(args.interval)

def cmd_serve(args):
    from .server import serve
    def report_fn(coin, mint):
        if coin:
            return live_report(coin)
        if mint:
            return live_report(mint)
        return demo_report()
    serve(report_fn, host=args.host, port=args.port)

def main(argv=None):
    p = argparse.ArgumentParser(prog="tailscope",
        description="TailScope — grounded due-diligence agent for Solana long-tail tokens (Data by CoinGecko)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="full memo for a coin id, ticker, or Solana mint")
    r.add_argument("query"); r.add_argument("--out"); r.add_argument("--skip-onchain", action="store_true")
    r.set_defaults(fn=cmd_report)
    d = sub.add_parser("demo", help="offline demo from recorded fixture")
    d.add_argument("--out"); d.set_defaults(fn=cmd_demo)
    w = sub.add_parser("watch", help="monitor tokens, flag sharp moves, explain why")
    w.add_argument("ids", nargs="+"); w.add_argument("--threshold", type=float, default=8.0)
    w.add_argument("--interval", type=int, default=0, help="seconds between polls (0 = once)")
    w.set_defaults(fn=cmd_watch)
    s = sub.add_parser("serve", help="dashboard server + Solana Actions endpoint")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8765)
    s.set_defaults(fn=cmd_serve)
    args = p.parse_args(argv)
    try:
        args.fn(args)
    except CoinGeckoError as e:
        print(f"error: {e}\nTip: public API is rate-limited; set COINGECKO_API_KEY or retry shortly. "
              "Offline demo: python3 -m tailscope demo", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
