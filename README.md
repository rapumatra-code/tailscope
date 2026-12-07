# 🔭 TailScope — grounded due-diligence agent for Solana long-tail tokens

**Data by CoinGecko.** TailScope turns CoinGecko market data + Solana onchain
state into a transparent, evidence-backed due-diligence memo for any Solana
token — built for the Superteam Earn *"Long Tail: AI Agents with Coingecko
Data"* hackathon. Every figure in the memo cites its source endpoint and
capture timestamp; nothing is fabricated, and missing data is labelled
missing instead of being guessed.

Long-tail Solana tokens are where retail gets hurt: thin liquidity, active
mint authorities, concentrated holders, and 90%-below-ATH charts dressed up
as "opportunities". TailScope scores those risks with rules you can read,
recompute, and argue with — no black-box LLM verdict.

## Quickstart (zero dependencies, Python 3.10+ stdlib only)

```bash
# 1. Offline demo — real CoinGecko data recorded 2026-12-07, clearly labelled
python3 -m tailscope demo
#    → out/demo/memo.md, out/demo/evidence.json, out/demo/dashboard.html

# 2. Live report by ticker, coin id, or Solana mint address
python3 -m tailscope report JUP
python3 -m tailscope report raydium
python3 -m tailscope report JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN

# 3. Watch mode — flags sharp moves and explains why (vs category peers)
python3 -m tailscope watch JUP RAY BONK --threshold 8 --interval 300

# 4. Dashboard server + Solana Actions (Blink) metadata endpoint
python3 -m tailscope serve --port 8765
#    http://127.0.0.1:8765/                       dashboard
#    http://127.0.0.1:8765/api/report?coin=JUP    JSON evidence bundle
#    http://127.0.0.1:8765/api/actions/diligence?mint=<mint>   Action metadata
#    http://127.0.0.1:8765/actions.json           Actions rules

# Tests
python3 -m unittest discover -s tests -v
```

Optional configuration (see `.env.example` — copy values into your shell
environment; no real keys are committed to this repo):

```bash
export COINGECKO_API_KEY=...   # Analyst/Pro plan key → pro-api.coingecko.com
export SOLANA_RPC_URL=https://api.mainnet-beta.solana.com
```

Without a key, TailScope uses the public CoinGecko API and caches responses
on disk (`.tailscope_cache/`, 5-minute TTL) to stay well inside rate limits.

## Screenshots

| Dashboard | Score decomposition | Why it moved / peers |
|---|---|---|
| ![Dashboard](screenshots/1-dashboard.png) | ![Score factors](screenshots/2-score-factors.png) | ![Why it moved](screenshots/3-why-moved-peers.png) |

Screenshots are rendered from the recorded demo fixture (Jupiter, captured
2026-12-07). `python3 -m tailscope demo` regenerates the same report as a
self-contained HTML dashboard (`out/demo/dashboard.html`, inline CSS/SVG, no
CDN) that you can open in any browser.

## How CoinGecko API is used

CoinGecko is the core data source — the memo cannot exist without it:

| Endpoint | What TailScope derives from it |
|---|---|
| `GET /search?query=` | Resolves tickers (e.g. `JUP`) to coin ids, preferring exact symbol matches by market-cap rank |
| `GET /coins/{id}` | Price, market cap, 24h volume, ATH + distance from ATH, 24h/7d/30d change, circulating/total/max supply, categories, Solana mint address (`platforms.solana`) |
| `GET /coins/{id}/market_chart?vs_currency=usd&days=30` | 30-day price/volume series → daily volatility (stdev of log returns), max drawdown, volume-spike detection, dashboard chart |
| `GET /coins/markets?category=…` | Category peer set (stablecoins excluded) → market-cap percentile, peer-median 24h move for "why it moved", turnover comparison |
| `GET /coins/solana/contract/{mint}` | Resolves a raw Solana mint address to its CoinGecko coin |
| `GET /onchain/networks/solana/tokens/{address}` | Onchain DEX token data when a mint is given (graceful fallback if plan-gated) |

With `COINGECKO_API_KEY` set, requests go to
`https://pro-api.coingecko.com/api/v3` with the `x-cg-pro-api-key` header;
otherwise to `https://api.coingecko.com/api/v3`. The key is only ever sent
as a header — never logged, cached, or committed. "Data by CoinGecko"
attribution appears in the CLI output, the Markdown memo, the HTML
dashboard, and the JSON evidence bundle.

## How Solana is used

Meaningful, read-only Solana integration — no wallet, no signing, no
transactions, no funds:

1. **SPL mint inspection via JSON-RPC** (`SOLANA_RPC_URL`, default
   mainnet-beta): `getAccountInfo` fetches the mint account and TailScope
   parses the 82-byte SPL mint layout itself (mint authority, freeze
   authority, supply, decimals). An active mint authority (supply can be
   inflated) or freeze authority is a first-class red flag in the score.
2. **Holder concentration**: `getTokenSupply` + `getTokenLargestAccounts`
   → top-1/top-10/top-20 share of supply, scored and flagged when
   concentrated (with the caveat that exchange/pool accounts inflate it).
3. **Solana Actions (Blinks)**: the dashboard server exposes
   `GET /api/actions/diligence?mint=<mint>` returning Action metadata JSON
   plus `GET /actions.json`, so a wallet/Blink client can surface a
   "Run due diligence" action that links to the read-only report for that
   mint.
4. **Mint-first workflow**: paste any Solana mint address into
   `report` and TailScope resolves it through CoinGecko's contract endpoint
   and runs the onchain checks against that exact mint.

If the RPC is unreachable, the report says so explicitly
("RPC unreachable, onchain section skipped"), excludes the onchain factors,
and renormalises the remaining weights — it never invents onchain numbers.

## Scoring methodology (transparent rules, 0–100)

| Factor | Weight | Signal |
|---|---:|---|
| Liquidity | 20 | 24h volume / market cap (log scale) |
| Volatility | 15 | 30-day daily volatility from `market_chart` |
| Distance from ATH | 15 | `ath_change_percentage` |
| Holder concentration | 15 | Top-10 accounts' share of supply (Solana RPC) |
| Mint / freeze authority | 10 | Revoked = 100; active mint authority heavily penalised |
| Peer percentile | 15 | Market-cap percentile within its CoinGecko category |
| Momentum | 10 | Average 7d/30d price change |

Each factor prints its raw inputs next to its score, weights renormalise
when data is unavailable, and threshold breaches become explicit red flags
(thin liquidity, deep drawdown, concentrated supply, active authorities,
low circulating share, micro-cap). "Why it moved" separates idiosyncratic
moves from sector-wide ones using the category median, and checks for
volume spikes (latest volume vs 30-day median) and abnormal turnover.

## Architecture

```
tailscope/
  coingecko.py  CoinGecko client (public/Pro, disk cache, ticker/mint resolution)
  solana.py     Solana JSON-RPC client + SPL mint-layout parser + concentration
  scoring.py    Rule-based score, red flags, why-it-moved (pure functions)
  report.py     Memo (Markdown), evidence bundle (JSON), HTML dashboard (inline SVG)
  server.py     Dashboard HTTP server + Solana Actions endpoints
  cli.py        report / watch / demo / serve
fixtures/       Recorded real CoinGecko responses for the offline demo
tests/          unittest suite (scoring, mint parsing, concentration, why-moved, demo e2e)
```

## Limitations & honesty notes

- The demo fixture is a snapshot captured 2026-12-07 and is labelled as
  such everywhere; live mode always fetches fresh data.
- The public CoinGecko API is rate-limited; an Analyst-plan key (hackathon
  access) raises limits and unlocks the onchain endpoint. TailScope works
  either way and degrades gracefully.
- Holder concentration counts token accounts, so exchanges, pools, and
  vesting contracts can make a healthy token look concentrated — the memo
  says so next to the flag.
- Category peer sets come from CoinGecko categories and are capped at the
  top 50 by market cap; percentile is within that set.
- This is an informational due-diligence aid, **not financial advice**.

## License

MIT — see `LICENSE`. Market data by CoinGecko.
