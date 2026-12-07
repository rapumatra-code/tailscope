"""CoinGecko API client (stdlib only).

Uses the Pro/Analyst base URL when COINGECKO_API_KEY is set, otherwise the
public API. Responses are cached on disk with a TTL to respect rate limits.
The API key is sent only as a header and is never written to cache or logs.
"""
from __future__ import annotations
import hashlib, json, os, re, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

PUBLIC_BASE = "https://api.coingecko.com/api/v3"
PRO_BASE = "https://pro-api.coingecko.com/api/v3"
MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

class CoinGeckoError(RuntimeError):
    pass

def slugify_category(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

class CoinGecko:
    def __init__(self, api_key=None, cache_dir=None, ttl=300, timeout=25):
        self.api_key = api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY", "").strip()
        self.base = PRO_BASE if self.api_key else PUBLIC_BASE
        self.cache_dir = Path(cache_dir or os.environ.get("TAILSCOPE_CACHE", ".tailscope_cache"))
        self.ttl, self.timeout = ttl, timeout
        self.calls = []  # endpoint paths actually fetched (for evidence)

    def _get(self, path, params=None):
        qs = urllib.parse.urlencode(params or {})
        url = f"{self.base}{path}" + (f"?{qs}" if qs else "")
        key = hashlib.sha256(url.encode()).hexdigest()[:24]
        cache_file = self.cache_dir / f"{key}.json"
        if self.ttl and cache_file.exists() and time.time() - cache_file.stat().st_mtime < self.ttl:
            return json.loads(cache_file.read_text())["data"]
        headers = {"Accept": "application/json", "User-Agent": "TailScope/1.0"}
        if self.api_key:
            headers["x-cg-pro-api-key"] = self.api_key
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            raise CoinGeckoError(f"CoinGecko HTTP {e.code} for {path}: {body}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise CoinGeckoError(f"CoinGecko unreachable for {path}: {e}") from e
        self.calls.append(path)
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps({"fetched_at": time.time(), "path": path, "data": data}))
        except OSError:
            pass
        return data

    def search(self, query):
        return self._get("/search", {"query": query})

    def coin(self, coin_id):
        return self._get(f"/coins/{coin_id}", {
            "localization": "false", "tickers": "false", "market_data": "true",
            "community_data": "false", "developer_data": "false", "sparkline": "false"})

    def market_chart(self, coin_id, days=30):
        return self._get(f"/coins/{coin_id}/market_chart",
                         {"vs_currency": "usd", "days": days})

    def markets(self, ids=None, category=None, per_page=50):
        params = {"vs_currency": "usd", "order": "market_cap_desc",
                  "per_page": per_page, "page": 1,
                  "price_change_percentage": "24h,7d,30d"}
        if ids:
            params["ids"] = ",".join(ids)
        if category:
            params["category"] = category
        return self._get("/coins/markets", params)

    def onchain_token(self, mint):
        """CoinGecko onchain (GeckoTerminal) token data; may be plan-gated."""
        return self._get(f"/onchain/networks/solana/tokens/{mint}")

    def coin_by_solana_contract(self, mint):
        return self._get(f"/coins/solana/contract/{mint}", {
            "localization": "false", "tickers": "false", "market_data": "true",
            "community_data": "false", "developer_data": "false", "sparkline": "false"})

    def resolve(self, query):
        """Resolve a coin id, ticker, or Solana mint address to a coin id.

        Returns (coin_id_or_None, mint_or_None, note)."""
        q = query.strip()
        if MINT_RE.match(q) and not q.islower():
            return None, q, "input treated as Solana mint address"
        try:
            data = self.search(q)
        except CoinGeckoError:
            return q.lower(), None, "search unavailable; treating input as coin id"
        coins = data.get("coins", [])
        exact_id = [c for c in coins if c["id"] == q.lower()]
        if exact_id:
            return exact_id[0]["id"], None, "exact coin id match via /search"
        exact_sym = [c for c in coins if c.get("symbol", "").lower() == q.lower()]
        if exact_sym:
            exact_sym.sort(key=lambda c: c.get("market_cap_rank") or 10**9)
            return exact_sym[0]["id"], None, f"ticker resolved via /search to {exact_sym[0]['id']}"
        if coins:
            return coins[0]["id"], None, f"best /search match: {coins[0]['id']}"
        return q.lower(), None, "no /search match; treating input as coin id"
