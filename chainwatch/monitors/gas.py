"""Gas price monitor for EVM chains."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List

from chainwatch.chains.evm import EVMChain
from chainwatch.config import AppConfig

log = logging.getLogger(__name__)


@dataclass
class GasAlert:
    chain: str
    gas_price_gwei: Decimal
    threshold_gwei: float


class GasMonitor:
    """Check gas prices across EVM chains and alert when above threshold."""

    def __init__(self, cfg: AppConfig, evm_chains: Dict[str, EVMChain]) -> None:
        self.cfg = cfg
        self.evm_chains = evm_chains

    def check_all(self) -> List[GasAlert]:
        alerts: List[GasAlert] = []
        for key, evm in self.evm_chains.items():
            chain_cfg = self.cfg.chains.get(key)
            if chain_cfg is None or chain_cfg.gas_alert_threshold_gwei is None:
                continue

            try:
                gas = evm.get_gas_price_gwei()
            except Exception:
                log.exception("Failed to get gas price for %s", key)
                continue

            if gas > Decimal(str(chain_cfg.gas_alert_threshold_gwei)):
                alerts.append(
                    GasAlert(
                        chain=key,
                        gas_price_gwei=gas,
                        threshold_gwei=chain_cfg.gas_alert_threshold_gwei,
                    )
                )
        return alerts
