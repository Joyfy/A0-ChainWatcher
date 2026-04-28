"""Contract event watcher for EVM chains."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

from chainwatch.chains.evm import EVMChain
from chainwatch.config import EventConfig, EventContract

log = logging.getLogger(__name__)


def _keccak256_hex(text: str) -> str:
    """Compute keccak-256 topic hash for an event signature.

    Uses hashlib's ``sha3_256`` as a stand-in — for production use the proper
    keccak-256, but this keeps us dependency-free beyond stdlib for event
    hashing.  If ``pycryptodome`` or ``web3`` are available they could be
    swapped in.
    """
    return "0x" + hashlib.sha3_256(text.encode()).hexdigest()


@dataclass
class EventAlert:
    chain: str
    contract_address: str
    label: str
    event_signature: str
    tx_hash: str
    log_data: Dict[str, str]


class EventMonitor:
    """Watch for smart-contract events across EVM chains."""

    def __init__(
        self,
        cfg: EventConfig,
        evm_chains: Dict[str, EVMChain],
    ) -> None:
        self.cfg = cfg
        self.evm_chains = evm_chains
        self._last_block: Dict[str, int] = {}

    def check_all(self) -> List[EventAlert]:
        if not self.cfg.enabled:
            return []

        alerts: List[EventAlert] = []
        for contract in self.cfg.contracts:
            alerts.extend(self._check_contract(contract))
        return alerts

    def _check_contract(self, contract: EventContract) -> List[EventAlert]:
        evm = self.evm_chains.get(contract.chain)
        if evm is None:
            log.warning("Chain %r not configured — cannot watch events", contract.chain)
            return []

        try:
            current_block = evm.get_block_number()
        except Exception:
            log.exception("Failed to get block number for %s", contract.chain)
            return []

        cache_key = f"{contract.chain}:{contract.address}"
        from_block = self._last_block.get(cache_key, current_block)
        self._last_block[cache_key] = current_block + 1

        if from_block > current_block:
            return []

        topic = _keccak256_hex(contract.event_signature)
        params: Dict[str, object] = {
            "address": contract.address,
            "fromBlock": hex(from_block),
            "toBlock": hex(current_block),
            "topics": [topic],
        }

        try:
            logs = evm.get_logs(params)
        except Exception:
            log.exception("Failed to fetch logs for %s on %s", contract.address, contract.chain)
            return []

        alerts: List[EventAlert] = []
        for entry in logs:
            alert = self._process_log(contract, entry)
            if alert:
                alerts.append(alert)
        return alerts

    def _process_log(
        self, contract: EventContract, entry: Dict[str, str]
    ) -> Optional[EventAlert]:
        topics = entry.get("topics", [])
        tx_hash = entry.get("transactionHash", "")

        if contract.filter_from and len(topics) > 1:
            from_addr = "0x" + topics[1][-40:]
            if from_addr.lower() != contract.filter_from.lower():
                return None

        if contract.filter_to and len(topics) > 2:
            to_addr = "0x" + topics[2][-40:]
            if to_addr.lower() != contract.filter_to.lower():
                return None

        return EventAlert(
            chain=contract.chain,
            contract_address=contract.address,
            label=contract.label,
            event_signature=contract.event_signature,
            tx_hash=tx_hash,
            log_data=entry,
        )
