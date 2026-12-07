import base64, json, struct, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tailscope.solana import parse_mint_account, concentration, b58encode, SolanaRPC
from tailscope.scoring import score_token, why_moved, daily_volatility_pct, max_drawdown_pct
from tailscope.coingecko import slugify_category, MINT_RE
from tailscope.cli import demo_report
from tailscope.report import render_markdown, render_html, evidence_json

def make_mint(mint_auth=None, freeze_auth=None, supply=1_000_000_000, decimals=6):
    raw = bytearray(82)
    if mint_auth:
        struct.pack_into("<I", raw, 0, 1); raw[4:36] = mint_auth
    struct.pack_into("<Q", raw, 36, supply)
    raw[44] = decimals; raw[45] = 1
    if freeze_auth:
        struct.pack_into("<I", raw, 46, 1); raw[50:82] = freeze_auth
    return base64.b64encode(bytes(raw)).decode()

class MintParsing(unittest.TestCase):
    def test_revoked_authorities(self):
        m = parse_mint_account(make_mint())
        self.assertIsNone(m["mint_authority"]); self.assertIsNone(m["freeze_authority"])
        self.assertEqual(m["decimals"], 6); self.assertEqual(m["supply"], 1000.0)
        self.assertTrue(m["is_initialized"])
    def test_active_authorities_roundtrip(self):
        key = bytes(range(32))
        m = parse_mint_account(make_mint(mint_auth=key, freeze_auth=key))
        self.assertEqual(m["mint_authority"], b58encode(key))
        self.assertEqual(m["freeze_authority"], b58encode(key))
    def test_short_account_rejected(self):
        with self.assertRaises(ValueError):
            parse_mint_account(base64.b64encode(b"\x00" * 10).decode())
    def test_concentration(self):
        largest = [{"uiAmount": 500}, {"uiAmount": 300}] + [{"uiAmount": 10}] * 18
        c = concentration(largest, 1000)
        self.assertEqual(c["top1_pct"], 50.0); self.assertEqual(c["top10_pct"], 88.0)
        self.assertEqual(c["top20_pct"], 98.0)
    def test_rpc_degrades_gracefully(self):
        rpc = SolanaRPC(url="http://127.0.0.1:9", timeout=2)
        out = rpc.mint_report("JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN")
        self.assertEqual(out["status"], "rpc_unreachable")

class Scoring(unittest.TestCase):
    BASE = {"volume_mcap_ratio": 0.07, "daily_volatility_pct": 3.0, "ath_change_pct": -40,
            "peer_mcap_percentile": 80, "change_7d_pct": 5, "change_30d_pct": 10,
            "circulating_supply": 900, "total_supply": 1000, "market_cap_usd": 5e8}
    def test_healthy_token_scores_high(self):
        onchain = {"concentration": {"top10_pct": 25},
                   "mint_account": {"mint_authority": None, "freeze_authority": None}}
        score, factors, flags = score_token(self.BASE, onchain)
        self.assertGreater(score, 65); self.assertEqual(flags, [])
        self.assertEqual(sum(f["weight"] for f in factors), 100)
    def test_risky_token_flagged(self):
        m = dict(self.BASE, volume_mcap_ratio=0.001, ath_change_pct=-95,
                 daily_volatility_pct=12, market_cap_usd=5e5,
                 circulating_supply=100, total_supply=1000)
        onchain = {"concentration": {"top10_pct": 85},
                   "mint_account": {"mint_authority": "SomeKey", "freeze_authority": "SomeKey"}}
        score, _, flags = score_token(m, onchain)
        self.assertLess(score, 35); self.assertGreaterEqual(len(flags), 5)
    def test_missing_onchain_renormalises(self):
        score, factors, _ = score_token(self.BASE, None)
        self.assertIsNotNone(score)
        missing = [f for f in factors if f["score"] is None]
        self.assertEqual(len(missing), 2)
    def test_volatility_and_drawdown(self):
        prices = [[i * 3600000, 100 * (1.01 ** i)] for i in range(100)]
        self.assertLess(daily_volatility_pct(prices), 1)
        crash = [[0, 100], [1, 50], [2, 75]]
        self.assertEqual(max_drawdown_pct(crash), -50.0)

class WhyMoved(unittest.TestCase):
    PEERS = [{"id": f"p{i}", "price_change_percentage_24h": v, "market_cap": 1e8, "total_volume": 1e6}
             for i, v in enumerate([0.5, -0.5, 1.0, 0.0, 2.0])]
    def test_idiosyncratic(self):
        r = why_moved({"id": "x", "change_24h_pct": 25, "volume_mcap_ratio": 0.01}, self.PEERS)
        self.assertIn("Idiosyncratic", r[0])
    def test_sector_wide(self):
        peers = [dict(p, price_change_percentage_24h=12) for p in self.PEERS]
        r = why_moved({"id": "x", "change_24h_pct": 13, "volume_mcap_ratio": 0.01}, peers)
        self.assertIn("Sector-wide", r[0])
    def test_volume_spike(self):
        chart = {"total_volumes": [[i, 100] for i in range(100)] + [[101, 500]]}
        r = why_moved({"id": "x", "change_24h_pct": 1, "volume_mcap_ratio": 0.01}, self.PEERS, chart)
        self.assertTrue(any("Volume spike" in x for x in r))

class Misc(unittest.TestCase):
    def test_slug_and_mint_regex(self):
        self.assertEqual(slugify_category("Solana Ecosystem"), "solana-ecosystem")
        self.assertTrue(MINT_RE.match("JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"))
    def test_demo_end_to_end_offline(self):
        r = demo_report()
        self.assertEqual(r["metrics"]["symbol"], "JUP")
        self.assertIsNotNone(r["score"])
        self.assertIn("Data by CoinGecko", render_markdown(r))
        self.assertIn("Data by CoinGecko", render_html(r))
        ev = json.loads(evidence_json(r))
        self.assertTrue(all(e["source"] and e["captured_at"] for e in ev["evidence"]))
        self.assertIn("recorded fixture", r["mode"])

if __name__ == "__main__":
    unittest.main()
