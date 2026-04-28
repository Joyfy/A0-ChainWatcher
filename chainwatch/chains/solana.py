"""Solana RPC connector using raw JSON-RPC over HTTP."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any, Optional, Tuple

import requests

LAMPORTS_PER_SOL = Decimal("1000000000")


class SolanaChain:
    """Lightweight wrapper around a Solana JSON-RPC endpoint."""

    def __init__(
        self,
        rpc_url: str = "https://api.mainnet-beta.solana.com",
        native_symbol: str = "SOL",
        explorer_url: str = "https://solscan.io/tx/",
        timeout: int = 15,
    ) -> None:
        self.rpc_url = rpc_url
        self.native_symbol = native_symbol
        self.explorer_url = explorer_url
        self.timeout = timeout
        self._id = 0

    # ------------------------------------------------------------------
    # Low-level JSON-RPC
    # ------------------------------------------------------------------

    def _rpc(self, method: str, params: list[Any] | None = None) -> Any:
        self._id += 1
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or [],
            "id": self._id,
        }
        resp = requests.post(
            self.rpc_url,
            json=payload,
            timeout=self.timeout,
            headers={"Content-Type": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise RuntimeError(f"Solana RPC error: {data['error']}")
        return data.get("result")

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def get_balance(self, address: str) -> Decimal:
        """Return the SOL balance for *address*."""
        result = self._rpc("getBalance", [address])
        lamports = result.get("value", 0) if isinstance(result, dict) else 0
        return Decimal(lamports) / LAMPORTS_PER_SOL

    def get_slot(self) -> int:
        return self._rpc("getSlot") or 0

    def get_block_height(self) -> int:
        return self._rpc("getBlockHeight") or 0

    def check_health(self) -> Tuple[bool, float, Optional[int], Optional[str]]:
        """Ping the RPC and return (is_healthy, latency_ms, block_height, error)."""
        start = time.monotonic()
        try:
            height = self.get_block_height()
            latency = (time.monotonic() - start) * 1000
            return True, latency, height, None
        except Exception as exc:
            latency = (time.monotonic() - start) * 1000
            return False, latency, None, str(exc)

    def format_explorer_link(self, tx_hash: str) -> str:
        if self.explorer_url:
            return f"{self.explorer_url}{tx_hash}"
        return tx_hash

    def __repr__(self) -> str:
        return f"SolanaChain(rpc_url={self.rpc_url!r})"
