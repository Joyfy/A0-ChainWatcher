"""RPC health monitor — checks latency, block height, and sync status."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

from chainwatch.chains.evm import EVMChain
from chainwatch.chains.solana import SolanaChain
from chainwatch.config import RPCCheckConfig
from chainwatch.database import Database

log = logging.getLogger(__name__)


@dataclass
class RPCHealthResult:
    chain: str
    rpc_url: str
    is_healthy: bool
    latency_ms: float
    block_number: Optional[int]
    error: Optional[str]


@dataclass
class RPCAlert:
    chain: str
    rpc_url: str
    reason: str


class RPCHealthMonitor:
    """Ping every configured RPC endpoint and raise alerts for unhealthy ones."""

    def __init__(
        self,
        cfg: RPCCheckConfig,
        db: Database,
        evm_chains: Dict[str, EVMChain],
        solana_chain: Optional[SolanaChain],
    ) -> None:
        self.cfg = cfg
        self.db = db
        self.evm_chains = evm_chains
        self.solana = solana_chain
        self._reference_blocks: Dict[str, int] = {}

    def check_all(self) -> tuple[List[RPCHealthResult], List[RPCAlert]]:
        """Check all RPCs. Returns (results, alerts)."""
        results: List[RPCHealthResult] = []
        alerts: List[RPCAlert] = []

        for key, evm in self.evm_chains.items():
            result, alert = self._check_evm(key, evm)
            results.append(result)
            if alert:
                alerts.append(alert)

        if self.solana:
            result, alert = self._check_solana()
            results.append(result)
            if alert:
                alerts.append(alert)

        return results, alerts

    def _check_evm(self, key: str, evm: EVMChain) -> tuple[RPCHealthResult, Optional[RPCAlert]]:
        healthy, latency, block, error = evm.check_health()
        result = RPCHealthResult(
            chain=key,
            rpc_url=evm.rpc_url,
            is_healthy=healthy,
            latency_ms=latency,
            block_number=block,
            error=error,
        )
        self.db.save_rpc_check(key, evm.rpc_url, latency, block, healthy, error)

        alert = self._evaluate(result)
        return result, alert

    def _check_solana(self) -> tuple[RPCHealthResult, Optional[RPCAlert]]:
        assert self.solana is not None
        healthy, latency, block, error = self.solana.check_health()
        result = RPCHealthResult(
            chain="solana",
            rpc_url=self.solana.rpc_url,
            is_healthy=healthy,
            latency_ms=latency,
            block_number=block,
            error=error,
        )
        self.db.save_rpc_check("solana", self.solana.rpc_url, latency, block, healthy, error)

        alert = self._evaluate(result)
        return result, alert

    def _evaluate(self, result: RPCHealthResult) -> Optional[RPCAlert]:
        if not result.is_healthy:
            return RPCAlert(
                chain=result.chain,
                rpc_url=result.rpc_url,
                reason=f"RPC down: {result.error}",
            )

        if result.latency_ms > self.cfg.latency_threshold_ms:
            return RPCAlert(
                chain=result.chain,
                rpc_url=result.rpc_url,
                reason=(
                    f"High latency: {result.latency_ms:.0f}ms "
                    f"(threshold {self.cfg.latency_threshold_ms}ms)"
                ),
            )

        if result.block_number is not None:
            prev = self._reference_blocks.get(result.chain)
            if prev is not None:
                drift = prev - result.block_number
                if drift > self.cfg.block_drift_threshold:
                    return RPCAlert(
                        chain=result.chain,
                        rpc_url=result.rpc_url,
                        reason=f"Block drift: {drift} blocks behind reference",
                    )
            self._reference_blocks[result.chain] = result.block_number

        return None
