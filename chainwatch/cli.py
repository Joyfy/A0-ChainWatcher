"""Click CLI entrypoint for ChainWatch Sentinel."""

from __future__ import annotations

import logging
import signal
import sys
import time
from pathlib import Path
from typing import Dict, Optional

import click
from rich.console import Console
from rich.live import Live

from chainwatch import __version__
from chainwatch.chains.evm import EVMChain
from chainwatch.chains.solana import SolanaChain
from chainwatch.config import AppConfig, load_config
from chainwatch.dashboard import Dashboard
from chainwatch.database import Database
from chainwatch.monitors.balance import BalanceAlert, BalanceMonitor
from chainwatch.monitors.events import EventAlert, EventMonitor
from chainwatch.monitors.gas import GasAlert, GasMonitor
from chainwatch.monitors.rpc_health import RPCAlert, RPCHealthMonitor
from chainwatch.notifiers.telegram import TelegramNotifier

console = Console()
log = logging.getLogger("chainwatch")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _build_evm_chains(cfg: AppConfig) -> Dict[str, EVMChain]:
    chains: Dict[str, EVMChain] = {}
    for key, cc in cfg.chains.items():
        chains[key] = EVMChain(
            name=cc.name,
            rpc_url=cc.rpc_url,
            chain_id=cc.chain_id,
            native_symbol=cc.native_symbol,
            explorer_url=cc.explorer_url,
        )
    return chains


def _build_solana(cfg: AppConfig) -> Optional[SolanaChain]:
    if cfg.solana is None:
        return None
    return SolanaChain(
        rpc_url=cfg.solana.rpc_url,
        native_symbol=cfg.solana.native_symbol,
        explorer_url=cfg.solana.explorer_url,
    )


def _send_balance_alerts(
    alerts: list[BalanceAlert],
    notifier: TelegramNotifier,
    db: Database,
) -> None:
    for a in alerts:
        direction = "decreased" if a.change.startswith("-") else "increased"
        label = a.label or a.address[:12]
        body = (
            f"{label} on {a.chain} {direction}\n"
            f"{a.old_balance} -> {a.new_balance} {a.native_symbol}\n"
            f"Change: {a.change} {a.native_symbol}"
        )
        notifier.send_alert(title="Balance Change", body=body, chain=a.chain)
        db.save_alert("balance", body, chain=a.chain, address=a.address)
        log.info("Balance alert: %s on %s: %s -> %s", label, a.chain, a.old_balance, a.new_balance)


def _send_rpc_alerts(alerts: list[RPCAlert], notifier: TelegramNotifier, db: Database) -> None:
    for a in alerts:
        notifier.send_alert(title="RPC Alert", body=a.reason, chain=a.chain)
        db.save_alert("rpc", a.reason, chain=a.chain)
        log.warning("RPC alert: %s — %s", a.chain, a.reason)


def _send_gas_alerts(alerts: list[GasAlert], notifier: TelegramNotifier, db: Database) -> None:
    for a in alerts:
        body = f"Gas at {a.gas_price_gwei:.1f} gwei (threshold {a.threshold_gwei})"
        notifier.send_alert(title="Gas Spike", body=body, chain=a.chain)
        db.save_alert("gas", body, chain=a.chain)
        log.warning("Gas alert: %s — %s", a.chain, body)


def _send_event_alerts(
    alerts: list[EventAlert], notifier: TelegramNotifier, db: Database
) -> None:
    for a in alerts:
        body = f"Event {a.event_signature} on {a.label or a.contract_address[:12]}"
        notifier.send_alert(title="Contract Event", body=body, chain=a.chain)
        db.save_alert("event", body, chain=a.chain, address=a.contract_address)
        log.info("Event alert: %s on %s tx=%s", a.event_signature, a.chain, a.tx_hash)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


@click.group()
@click.option("-c", "--config", "config_path", default="config.yaml", help="Path to config YAML")
@click.option("-v", "--verbose", is_flag=True, help="Enable debug logging")
@click.version_option(__version__)
@click.pass_context
def main(ctx: click.Context, config_path: str, verbose: bool) -> None:
    """ChainWatch Sentinel — multi-chain wallet & RPC monitor."""
    _setup_logging(verbose)
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path
    ctx.obj["verbose"] = verbose


@main.command()
@click.option("--no-dashboard", is_flag=True, help="Disable live Rich dashboard")
@click.pass_context
def start(ctx: click.Context, no_dashboard: bool) -> None:
    """Start the monitoring daemon."""
    cfg = load_config(ctx.obj["config_path"])
    db = Database(cfg.database)
    evm_chains = _build_evm_chains(cfg)
    solana = _build_solana(cfg)
    notifier = TelegramNotifier(cfg.telegram)

    balance_mon = BalanceMonitor(cfg, db, evm_chains, solana)
    rpc_mon = RPCHealthMonitor(cfg.rpc_checks, db, evm_chains, solana)
    gas_mon = GasMonitor(cfg, evm_chains)
    event_mon = EventMonitor(cfg.events, evm_chains)

    dashboard = Dashboard()
    running = True

    def _stop(signum: int, frame: object) -> None:
        nonlocal running
        running = False
        console.print("\n[yellow]Shutting down…[/yellow]")

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    console.print(f"[bold green]ChainWatch Sentinel v{__version__}[/bold green]")
    console.print(
        f"Monitoring {len(cfg.wallets)} wallet(s) across "
        f"{len(evm_chains)} EVM chain(s)"
        + (" + Solana" if solana else "")
    )
    if notifier.configured:
        console.print("[green]Telegram alerts enabled[/green]")
    else:
        console.print(
            "[yellow]Telegram not configured — alerts only in terminal[/yellow]"
        )
    console.print(f"Poll interval: {cfg.poll_interval}s\n")

    rpc_counter = 0
    rpc_interval = cfg.rpc_checks.interval_seconds // cfg.poll_interval or 1

    if no_dashboard:
        while running:
            _run_cycle(
                cfg, balance_mon, rpc_mon, gas_mon, event_mon, notifier, db,
                dashboard, rpc_counter, rpc_interval,
            )
            rpc_counter += 1
            dashboard.tick()
            _sleep_interruptible(cfg.poll_interval, lambda: running)
    else:
        with Live(dashboard.render(), console=console, refresh_per_second=1) as live:
            while running:
                _run_cycle(
                    cfg, balance_mon, rpc_mon, gas_mon, event_mon, notifier, db,
                    dashboard, rpc_counter, rpc_interval,
                )
                rpc_counter += 1
                dashboard.tick()
                live.update(dashboard.render())
                _sleep_interruptible(cfg.poll_interval, lambda: running)

    db.close()
    console.print("[bold]Goodbye.[/bold]")


def _run_cycle(
    cfg: AppConfig,
    balance_mon: BalanceMonitor,
    rpc_mon: RPCHealthMonitor,
    gas_mon: GasMonitor,
    event_mon: EventMonitor,
    notifier: TelegramNotifier,
    db: Database,
    dashboard: Dashboard,
    rpc_counter: int,
    rpc_interval: int,
) -> None:
    # Balance checks
    bal_alerts = balance_mon.check_all()
    if bal_alerts:
        _send_balance_alerts(bal_alerts, notifier, db)
    dashboard.update_balances(bal_alerts)

    # RPC checks (less frequent)
    if cfg.rpc_checks.enabled and rpc_counter % rpc_interval == 0:
        rpc_results, rpc_alerts = rpc_mon.check_all()
        if rpc_alerts:
            _send_rpc_alerts(rpc_alerts, notifier, db)
        dashboard.update_rpc(rpc_results, rpc_alerts)

    # Gas checks
    gas_alerts = gas_mon.check_all()
    if gas_alerts:
        _send_gas_alerts(gas_alerts, notifier, db)
    dashboard.update_gas(gas_alerts)

    # Event checks
    event_alerts = event_mon.check_all()
    if event_alerts:
        _send_event_alerts(event_alerts, notifier, db)


def _sleep_interruptible(seconds: int, alive_fn: object) -> None:
    """Sleep in small increments so Ctrl-C is responsive."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not alive_fn():  # type: ignore[operator]
            break
        time.sleep(0.5)


@main.command()
@click.pass_context
def status(ctx: click.Context) -> None:
    """Show a one-shot status snapshot."""
    cfg = load_config(ctx.obj["config_path"])
    db = Database(cfg.database)
    evm_chains = _build_evm_chains(cfg)
    solana = _build_solana(cfg)

    rpc_mon = RPCHealthMonitor(cfg.rpc_checks, db, evm_chains, solana)
    rpc_results, rpc_alerts = rpc_mon.check_all()

    # Fetch current balances
    wallet_balances: Dict[str, Dict[str, str]] = {}
    for wallet in cfg.wallets:
        wbal: Dict[str, str] = {}
        for chain_key in wallet.chains:
            if chain_key == "solana" and solana:
                try:
                    wbal["solana"] = str(solana.get_balance(wallet.address))
                except Exception as exc:
                    wbal["solana"] = f"error: {exc}"
            elif chain_key in evm_chains:
                try:
                    wbal[chain_key] = str(evm_chains[chain_key].get_balance(wallet.address))
                except Exception as exc:
                    wbal[chain_key] = f"error: {exc}"
        wallet_balances[wallet.address] = wbal

    dashboard = Dashboard()
    dashboard.print_status(rpc_results, rpc_alerts, wallet_balances)
    db.close()


@main.command("add-wallet")
@click.option("--address", prompt="Wallet address", help="Wallet address to monitor")
@click.option("--label", prompt="Label", default="", help="Friendly label")
@click.option(
    "--chains",
    prompt="Chains (comma-separated)",
    default="ethereum",
    help="Chains to monitor",
)
@click.pass_context
def add_wallet(ctx: click.Context, address: str, label: str, chains: str) -> None:
    """Interactively add a wallet to the config file."""
    import yaml

    config_path = Path(ctx.obj["config_path"])
    if not config_path.exists():
        console.print(f"[red]Config file not found: {config_path}[/red]")
        sys.exit(1)

    with open(config_path, "r") as fh:
        raw = yaml.safe_load(fh) or {}

    chain_list = [c.strip() for c in chains.split(",")]
    new_wallet = {
        "address": address,
        "label": label,
        "chains": chain_list,
        "alert_on_change": True,
        "min_change_threshold": "0.0",
    }
    raw.setdefault("wallets", []).append(new_wallet)

    with open(config_path, "w") as fh:
        yaml.dump(raw, fh, default_flow_style=False, sort_keys=False)

    console.print(f"[green]Added wallet {address} ({label}) on {chain_list}[/green]")


@main.command()
@click.option("-n", "--limit", default=20, help="Number of alerts to show")
@click.pass_context
def history(ctx: click.Context, limit: int) -> None:
    """Show recent alert history from the database."""
    cfg = load_config(ctx.obj["config_path"])
    db = Database(cfg.database)
    alerts = db.get_alerts(limit=limit)

    if not alerts:
        console.print("[dim]No alerts recorded yet.[/dim]")
        db.close()
        return

    from rich.table import Table

    tbl = Table(title="Alert History")
    tbl.add_column("Time")
    tbl.add_column("Category")
    tbl.add_column("Chain")
    tbl.add_column("Message", max_width=60)

    for a in alerts:
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(a["timestamp"]))
        tbl.add_row(ts, a["category"], a.get("chain") or "—", a["message"][:60])

    console.print(tbl)
    db.close()


@main.command("test-alert")
@click.pass_context
def test_alert(ctx: click.Context) -> None:
    """Send a test message to Telegram."""
    cfg = load_config(ctx.obj["config_path"])
    notifier = TelegramNotifier(cfg.telegram)

    if not notifier.configured:
        msg = "[red]Telegram not configured. Set bot_token and chat_id in config.yaml[/red]"
        console.print(msg)
        sys.exit(1)

    ok = notifier.send_alert(
        title="Test Alert",
        body="ChainWatch Sentinel is connected and working!",
    )
    if ok:
        console.print("[green]Test alert sent successfully![/green]")
    else:
        console.print("[red]Failed to send test alert. Check your bot token and chat ID.[/red]")
