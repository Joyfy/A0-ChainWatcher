# ChainWatch Sentinel

A lightweight, open-source Python CLI that monitors wallet balances, RPC health, gas prices, and smart-contract events across EVM chains and Solana. Sends real-time alerts to Telegram when something changes or breaks.

![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## Features

- **Multi-Chain Support** — Ethereum, Polygon, BSC, Arbitrum, Optimism, Base, Axon, Tempo, and any EVM-compatible chain + Solana
- **Wallet Balance Monitoring** — Track any address. Alerts on incoming/outgoing transfers
- **RPC Health Checks** — Monitor endpoint latency, block height drift, sync status
- **Gas Price Alerts** — Notify when gas spikes above your threshold
- **Contract Event Watcher** — Subscribe to Transfer, Mint, or custom event signatures
- **Telegram Bot Integration** — Instant alerts with transaction links
- **Rich Terminal Dashboard** — Live TUI with colors, tables, and spinners
- **SQLite Persistence** — Stores historical data, no external DB needed
- **YAML Config** — Simple declarative setup

## Quick Start

```bash
# Clone
git clone https://github.com/yourusername/chainwatch-sentinel.git
cd chainwatch-sentinel

# Install
pip install -e .

# Copy config template
cp config.yaml.example config.yaml
# Edit config.yaml with your RPCs, wallets, Telegram bot token

# Run
chainwatch start
```

## Configuration

See `config.yaml.example` for full options. Minimal config:

```yaml
telegram:
  bot_token: "YOUR_BOT_TOKEN"
  chat_id: "YOUR_CHAT_ID"

chains:
  ethereum:
    rpc_url: "https://eth.llamarpc.com"
    chain_id: 1
    gas_alert_threshold_gwei: 50

wallets:
  - address: "0xYourAddress"
    chains: ["ethereum", "polygon"]
    alert_on_change: true

rpc_checks:
  enabled: true
  interval_seconds: 60
```

## Commands

```bash
chainwatch start          # Start monitoring daemon
chainwatch status         # Show current status snapshot
chainwatch add-wallet     # Interactive wallet add
chainwatch history        # Show alert history
chainwatch test-alert     # Send test Telegram message
```

## Architecture

```
chainwatch/
  cli.py              — Click CLI entrypoint
  config.py           — YAML config loader
  database.py         — SQLite persistence
  chains/
    evm.py            — Web3 EVM connector
    solana.py         — Solana RPC connector
  monitors/
    balance.py        — Wallet balance watcher
    rpc_health.py     — RPC endpoint health
    gas.py            — Gas price tracker
    events.py         — Contract event watcher
  notifiers/
    telegram.py       — Telegram bot alerts
  dashboard.py        — Rich terminal UI
```

## Contributing

PRs welcome. Open an issue first for big changes.

## License

MIT — see LICENSE

## Creator Note
if this script help, considering donate to this address :
0x51e4ee1acca1e1242f85ac8dbd5011b2faa13811
