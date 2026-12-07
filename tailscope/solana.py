"""Solana JSON-RPC client + SPL mint parsing (stdlib only, read-only).

No wallet, no signing, no transactions: only getAccountInfo,
getTokenSupply and getTokenLargestAccounts. Every call degrades
gracefully — if the RPC is unreachable the report says so explicitly
instead of fabricating onchain numbers.
"""
from __future__ import annotations
import base64, json, os, struct, urllib.error, urllib.request

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def b58encode(raw: bytes) -> str:
    n = int.from_bytes(raw, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    pad = len(raw) - len(raw.lstrip(b"\x00"))
    return "1" * pad + (out or "")

def parse_mint_account(data_b64: str) -> dict:
    """Parse the 82-byte SPL Token mint layout from base64 account data."""
    raw = base64.b64decode(data_b64)
    if len(raw) < 82:
        raise ValueError(f"mint account too short: {len(raw)} bytes (expected 82)")
    mint_auth_tag = struct.unpack_from("<I", raw, 0)[0]
    supply_raw = struct.unpack_from("<Q", raw, 36)[0]
    decimals = raw[44]
    is_initialized = raw[45] != 0
    freeze_tag = struct.unpack_from("<I", raw, 46)[0]
    return {
        "mint_authority": b58encode(raw[4:36]) if mint_auth_tag else None,
        "freeze_authority": b58encode(raw[50:82]) if freeze_tag else None,
        "supply_raw": supply_raw,
        "decimals": decimals,
        "supply": supply_raw / (10 ** decimals) if decimals else float(supply_raw),
        "is_initialized": is_initialized,
    }

def concentration(largest: list, supply_ui: float) -> dict:
    """Holder concentration from getTokenLargestAccounts value list."""
    amounts = sorted((float(a.get("uiAmount") or 0) for a in largest), reverse=True)
    if not supply_ui:
        return {"top1_pct": None, "top10_pct": None, "top20_pct": None, "accounts_returned": len(amounts)}
    def pct(n):
        return round(100.0 * sum(amounts[:n]) / supply_ui, 4)
    return {"top1_pct": pct(1), "top10_pct": pct(10), "top20_pct": pct(20),
            "accounts_returned": len(amounts)}

class SolanaRPC:
    def __init__(self, url=None, timeout=10):
        self.url = url or os.environ.get("SOLANA_RPC_URL", "").strip() or DEFAULT_RPC
        self.timeout = timeout

    def call(self, method, params):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        req = urllib.request.Request(self.url, data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            payload = json.load(resp)
        if "error" in payload:
            raise RuntimeError(f"Solana RPC error: {payload['error']}")
        return payload.get("result")

    def mint_report(self, mint: str) -> dict:
        """Best-effort onchain section. Never raises; reports its own status."""
        out = {"mint": mint, "rpc_url": self.url, "status": "ok", "notes": []}
        try:
            info = self.call("getAccountInfo", [mint, {"encoding": "base64"}])
            value = (info or {}).get("value")
            if not value:
                out.update(status="not_found",
                           notes=["getAccountInfo returned no account for this mint"])
                return out
            out["owner_program"] = value.get("owner")
            out["lamports"] = value.get("lamports")
            data = value.get("data") or []
            if data and data[1] == "base64":
                out["mint_account"] = parse_mint_account(data[0])
        except Exception as e:  # network, timeout, parse — degrade, don't die
            out.update(status="rpc_unreachable",
                       notes=[f"RPC unreachable, onchain section skipped ({type(e).__name__}: {e})"])
            return out
        try:
            supply = self.call("getTokenSupply", [mint])
            out["token_supply"] = (supply or {}).get("value")
        except Exception as e:
            out["notes"].append(f"getTokenSupply failed: {e}")
        try:
            largest = self.call("getTokenLargestAccounts", [mint])
            accounts = (largest or {}).get("value") or []
            supply_ui = None
            if out.get("token_supply"):
                supply_ui = out["token_supply"].get("uiAmount")
            if supply_ui is None and out.get("mint_account"):
                supply_ui = out["mint_account"]["supply"]
            out["largest_accounts"] = accounts
            out["concentration"] = concentration(accounts, supply_ui or 0)
        except Exception as e:
            out["notes"].append(f"getTokenLargestAccounts failed: {e}")
        return out
