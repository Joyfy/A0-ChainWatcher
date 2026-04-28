"""Rich terminal dashboard for live monitoring status."""

from __future__ import annotations

import time
from typing import Dict, List, Optional

from rich.console import Console
from rich.table import Table

from chainwatch.monitors.balance import BalanceAlert
from chainwatch.monitors.gas import GasAlert
from chainwatch.monitors.rpc_health import RPCAlert, RPCHealthResult


class Dashboard:
    """Rich-based terminal UI that refreshes on each poll cycle."""

    def __init__(self) -> None:
        self.console = Console()
        self._rpc_results: List[RPCHealthResult] = []
        self._balance_alerts: List[BalanceAlert] = []
        self._gas_alerts: List[GasAlert] = []
        self._rpc_alerts: List[RPCAlert] = []
        self._last_update: Optional[float] = None
        self._cycle = 0

    # ------------------------------------------------------------------
    # Update methods (called from the monitor loop)
    # ------------------------------------------------------------------

    def update_rpc(self, results: List[RPCHealthResult], alerts: List[RPCAlert]) -> None:
        self._rpc_results = results
        self._rpc_alerts = alerts

    def update_balances(self, alerts: List[BalanceAlert]) -> None:
        self._balance_alerts = alerts

    def update_gas(self, alerts: List[GasAlert]) -> None:
        self._gas_alerts = alerts

    def tick(self) -> None:
        self._cycle += 1
        self._last_update = time.time()

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def render(self) -> Table:
        grid = Table(title="ChainWatch Sentinel", show_lines=True)
        grid.add_column("Section", style="bold cyan", width=20)
        grid.add_column("Details", min_width=60)

        # RPC status
        rpc_lines = self._render_rpc()
        grid.add_row("RPC Health", rpc_lines)

        # Balance alerts
        bal_lines = self._render_balance_alerts()
        grid.add_row("Balance Alerts", bal_lines)

        # Gas alerts
        gas_lines = self._render_gas_alerts()
        grid.add_row("Gas Alerts", gas_lines)

        # Meta
        if self._last_update:
            ts = time.strftime("%H:%M:%S", time.localtime(self._last_update))
        else:
            ts = "—"
        grid.add_row("Status", f"Cycle #{self._cycle}  |  Last update: {ts}")

        return grid

    def _render_rpc(self) -> str:
        if not self._rpc_results:
            return "[dim]No RPC data yet[/dim]"
        lines: list[str] = []
        for r in self._rpc_results:
            icon = "[green]OK[/green]" if r.is_healthy else "[red]DOWN[/red]"
            block = f"  block={r.block_number}" if r.block_number else ""
            lines.append(f"  {icon} {r.chain:12s} {r.latency_ms:7.0f}ms{block}")
        return "\n".join(lines)

    def _render_balance_alerts(self) -> str:
        if not self._balance_alerts:
            return "[dim]No balance changes[/dim]"
        lines: list[str] = []
        for a in self._balance_alerts:
            direction = "[red]-[/red]" if a.change.startswith("-") else "[green]+[/green]"
            label = a.label or a.address[:10]
            lines.append(
                f"  {direction} {label} on {a.chain}: "
                f"{a.old_balance} -> {a.new_balance} {a.native_symbol}"
            )
        return "\n".join(lines)

    def _render_gas_alerts(self) -> str:
        if not self._gas_alerts:
            return "[dim]Gas OK[/dim]"
        lines: list[str] = []
        for g in self._gas_alerts:
            lines.append(
                f"  [yellow]![/yellow] {g.chain}: {g.gas_price_gwei:.1f} gwei "
                f"(threshold {g.threshold_gwei})"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # One-shot status print
    # ------------------------------------------------------------------

    def print_status(
        self,
        rpc_results: List[RPCHealthResult],
        rpc_alerts: List[RPCAlert],
        wallet_balances: Dict[str, Dict[str, str]],
    ) -> None:
        """Print a single snapshot to the terminal."""
        self.console.rule("[bold cyan]ChainWatch Status[/bold cyan]")

        # RPC table
        tbl = Table(title="RPC Endpoints")
        tbl.add_column("Chain")
        tbl.add_column("Healthy")
        tbl.add_column("Latency (ms)")
        tbl.add_column("Block")
        tbl.add_column("Error")
        for r in rpc_results:
            healthy = "[green]Yes[/green]" if r.is_healthy else "[red]No[/red]"
            tbl.add_row(
                r.chain,
                healthy,
                f"{r.latency_ms:.0f}",
                str(r.block_number or "—"),
                r.error or "",
            )
        self.console.print(tbl)

        # Wallets
        if wallet_balances:
            wtbl = Table(title="Wallet Balances")
            wtbl.add_column("Address")
            wtbl.add_column("Chain")
            wtbl.add_column("Balance")
            for addr, chains in wallet_balances.items():
                for chain, bal in chains.items():
                    wtbl.add_row(addr[:16] + "...", chain, bal)
            self.console.print(wtbl)
