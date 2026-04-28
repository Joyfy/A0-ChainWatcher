"""Wallet balance monitor — polls balances and emits alerts on change."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional

from chainwatch.chains.evm import EVMChain
from chainwatch.chains.solana import SolanaChain
from chainwatch.config import AppConfig, WalletConfig
from chainwatch.database import Database

log = logging.getLogger(__name__)


@dataclass
class BalanceAlert:
    address: str
    label: str
    chain: str
    old_balance: Optional[str]
    new_balance: str
    change: str
    native_symbol: str


class BalanceMonitor:
    """Check wallet balances across configured chains and return alerts."""

    def __init__(
        self,
        cfg: AppConfig,
        db: Database,
        evm_chains: Dict[str, EVMChain],
        solana_chain: Optional[SolanaChain],
    ) -> None:
        self.cfg = cfg
        self.db = db
        self.evm_chains = evm_chains
        self.solana = solana_chain

    def check_all(self) -> List[BalanceAlert]:
        """Poll every wallet on every chain and return any balance-change alerts."""
        alerts: List[BalanceAlert] = []
        for wallet in self.cfg.wallets:
            alerts.extend(self._check_wallet(wallet))
        return alerts

    def _check_wallet(self, wallet: WalletConfig) -> List[BalanceAlert]:
        alerts: List[BalanceAlert] = []
        for chain_key in wallet.chains:
            if chain_key == "solana":
                alert = self._check_solana(wallet)
                if alert:
                    alerts.append(alert)
                continue

            evm = self.evm_chains.get(chain_key)
            if evm is None:
                log.warning("Chain %r not configured — skipping", chain_key)
                continue

            try:
                balance = evm.get_balance(wallet.address)
            except Exception:
                log.exception("Failed to get balance for %s on %s", wallet.address, chain_key)
                continue

            alert = self._compare_and_store(
                wallet,
                chain_key,
                str(balance),
                evm.native_symbol,
            )
            if alert:
                alerts.append(alert)
        return alerts

    def _check_solana(self, wallet: WalletConfig) -> Optional[BalanceAlert]:
        if self.solana is None:
            return None
        try:
            balance = self.solana.get_balance(wallet.address)
        except Exception:
            log.exception("Failed to get Solana balance for %s", wallet.address)
            return None
        return self._compare_and_store(
            wallet,
            "solana",
            str(balance),
            self.solana.native_symbol,
        )

    def _compare_and_store(
        self,
        wallet: WalletConfig,
        chain: str,
        new_balance_str: str,
        native_symbol: str,
    ) -> Optional[BalanceAlert]:
        old = self.db.get_last_balance(wallet.address, chain)
        self.db.save_balance(wallet.address, chain, new_balance_str)

        if not wallet.alert_on_change:
            return None

        if old is None:
            log.info(
                "First balance for %s on %s: %s",
                wallet.address, chain, new_balance_str,
            )
            return None

        new_dec = Decimal(new_balance_str)
        old_dec = Decimal(old)
        change = new_dec - old_dec
        threshold = Decimal(wallet.min_change_threshold)

        if abs(change) <= threshold:
            return None

        return BalanceAlert(
            address=wallet.address,
            label=wallet.label,
            chain=chain,
            old_balance=old,
            new_balance=new_balance_str,
            change=str(change),
            native_symbol=native_symbol,
        )
