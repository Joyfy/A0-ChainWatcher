"""YAML configuration loader with validation and defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

# ---------------------------------------------------------------------------
# Data-classes that mirror config.yaml structure
# ---------------------------------------------------------------------------


@dataclass
class TelegramConfig:
    bot_token: str = ""
    chat_id: str = ""
    message_thread_id: Optional[int] = None


@dataclass
class ChainConfig:
    name: str = ""
    rpc_url: str = ""
    chain_id: int = 0
    native_symbol: str = "ETH"
    explorer_url: str = ""
    gas_alert_threshold_gwei: Optional[float] = None


@dataclass
class SolanaConfig:
    rpc_url: str = "https://api.mainnet-beta.solana.com"
    native_symbol: str = "SOL"
    explorer_url: str = "https://solscan.io/tx/"


@dataclass
class WalletConfig:
    address: str = ""
    label: str = ""
    chains: List[str] = field(default_factory=list)
    alert_on_change: bool = True
    min_change_threshold: str = "0.0"


@dataclass
class RPCCheckConfig:
    enabled: bool = True
    interval_seconds: int = 60
    latency_threshold_ms: int = 5000
    block_drift_threshold: int = 10


@dataclass
class EventContract:
    chain: str = ""
    address: str = ""
    label: str = ""
    event_signature: str = "Transfer(address,address,uint256)"
    min_value: str = "0"
    filter_from: Optional[str] = None
    filter_to: Optional[str] = None


@dataclass
class EventConfig:
    enabled: bool = False
    contracts: List[EventContract] = field(default_factory=list)


@dataclass
class AppConfig:
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    poll_interval: int = 30
    database: str = "chainwatch.db"
    chains: Dict[str, ChainConfig] = field(default_factory=dict)
    solana: Optional[SolanaConfig] = None
    wallets: List[WalletConfig] = field(default_factory=list)
    rpc_checks: RPCCheckConfig = field(default_factory=RPCCheckConfig)
    events: EventConfig = field(default_factory=EventConfig)


# ---------------------------------------------------------------------------
# Loader helpers
# ---------------------------------------------------------------------------


def _build_chain(key: str, raw: Dict[str, Any]) -> ChainConfig:
    return ChainConfig(
        name=raw.get("name", key),
        rpc_url=raw.get("rpc_url", ""),
        chain_id=raw.get("chain_id", 0),
        native_symbol=raw.get("native_symbol", "ETH"),
        explorer_url=raw.get("explorer_url", ""),
        gas_alert_threshold_gwei=raw.get("gas_alert_threshold_gwei"),
    )


def _build_wallet(raw: Dict[str, Any]) -> WalletConfig:
    return WalletConfig(
        address=raw.get("address", ""),
        label=raw.get("label", ""),
        chains=raw.get("chains", []),
        alert_on_change=raw.get("alert_on_change", True),
        min_change_threshold=str(raw.get("min_change_threshold", "0.0")),
    )


def _build_event_contract(raw: Dict[str, Any]) -> EventContract:
    return EventContract(
        chain=raw.get("chain", ""),
        address=raw.get("address", ""),
        label=raw.get("label", ""),
        event_signature=raw.get("event_signature", "Transfer(address,address,uint256)"),
        min_value=str(raw.get("min_value", "0")),
        filter_from=raw.get("filter_from"),
        filter_to=raw.get("filter_to"),
    )


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load and validate a YAML config file.

    Falls back to ``config.yaml`` in the current directory, or the path given
    by the ``CHAINWATCH_CONFIG`` environment variable.
    """
    if path is None:
        path = os.environ.get("CHAINWATCH_CONFIG", "config.yaml")
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path, "r") as fh:
        raw: Dict[str, Any] = yaml.safe_load(fh) or {}

    # Telegram
    tg_raw = raw.get("telegram", {})
    telegram = TelegramConfig(
        bot_token=tg_raw.get("bot_token", ""),
        chat_id=str(tg_raw.get("chat_id", "")),
        message_thread_id=tg_raw.get("message_thread_id"),
    )

    # Chains
    chains: Dict[str, ChainConfig] = {}
    for key, val in raw.get("chains", {}).items():
        chains[key] = _build_chain(key, val)

    # Solana
    solana: Optional[SolanaConfig] = None
    if "solana" in raw and raw["solana"] is not None:
        s = raw["solana"]
        solana = SolanaConfig(
            rpc_url=s.get("rpc_url", "https://api.mainnet-beta.solana.com"),
            native_symbol=s.get("native_symbol", "SOL"),
            explorer_url=s.get("explorer_url", "https://solscan.io/tx/"),
        )

    # Wallets
    wallets = [_build_wallet(w) for w in raw.get("wallets", [])]

    # RPC checks
    rpc_raw = raw.get("rpc_checks", {})
    rpc_checks = RPCCheckConfig(
        enabled=rpc_raw.get("enabled", True),
        interval_seconds=rpc_raw.get("interval_seconds", 60),
        latency_threshold_ms=rpc_raw.get("latency_threshold_ms", 5000),
        block_drift_threshold=rpc_raw.get("block_drift_threshold", 10),
    )

    # Events
    ev_raw = raw.get("events", {})
    events = EventConfig(
        enabled=ev_raw.get("enabled", False),
        contracts=[_build_event_contract(c) for c in ev_raw.get("contracts", [])],
    )

    return AppConfig(
        telegram=telegram,
        poll_interval=raw.get("poll_interval", 30),
        database=raw.get("database", "chainwatch.db"),
        chains=chains,
        solana=solana,
        wallets=wallets,
        rpc_checks=rpc_checks,
        events=events,
    )
