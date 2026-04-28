"""EVM-compatible chain connector using JSON-RPC over HTTP."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple

import requests

WEI_PER_ETH = Decimal("1000000000000000000")
WEI_PER_GWEI = Decimal("1000000000")


class EVMChain:
    """Lightweight wrapper around an EVM JSON-RPC endpoint."""

    def __init__(
        self,
        name: str,
        rpc_url: str,
        chain_id: int = 0,
        native_symbol: str = "ETH",
        explorer_url: str = "",
        timeout: int = 15,
    ) -> None:
        self.name = name
        self.rpc_url = rpc_url
        self.chain_id = chain_id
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
            raise RuntimeError(f"RPC error on {self.name}: {data['error']}")
        return data.get("result")

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def get_balance(self, address: str) -> Decimal:
        """Return the native-token balance in human-readable units (e.g. ETH)."""
        raw = self._rpc("eth_getBalance", [address, "latest"])
        wei = int(raw, 16)
        return Decimal(wei) / WEI_PER_ETH

    def get_block_number(self) -> int:
        raw = self._rpc("eth_blockNumber")
        return int(raw, 16)

    def get_gas_price_gwei(self) -> Decimal:
        raw = self._rpc("eth_gasPrice")
        return Decimal(int(raw, 16)) / WEI_PER_GWEI

    def check_health(self) -> Tuple[bool, float, Optional[int], Optional[str]]:
        """Ping the RPC and return (is_healthy, latency_ms, block_number, error)."""
        start = time.monotonic()
        try:
            block = self.get_block_number()
            latency = (time.monotonic() - start) * 1000
            return True, latency, block, None
        except Exception as exc:
            latency = (time.monotonic() - start) * 1000
            return False, latency, None, str(exc)

    def format_explorer_link(self, tx_hash: str) -> str:
        if self.explorer_url:
            return f"{self.explorer_url}{tx_hash}"
        return tx_hash

    # ------------------------------------------------------------------
    # Contract event helpers
    # ------------------------------------------------------------------

    def get_logs(self, params: Dict[str, Any]) -> list[Dict[str, Any]]:
        """Thin wrapper around ``eth_getLogs``."""
        return self._rpc("eth_getLogs", [params]) or []

    def __repr__(self) -> str:
        return f"EVMChain(name={self.name!r}, chain_id={self.chain_id})"
