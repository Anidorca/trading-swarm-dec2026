# Apex Swarm 50 — Always-Live 5,000 CHF Virtual Trading Desk (Dec 17–24, 2026)

> **VIRTUAL / PAPER TRADING SIMULATION ONLY** — All placements, sizing, leverage, and P&L calculations represent simulated research trades strictly gated by the 5-Head Council.

## Live Dashboard URLs
- **Live GitHub Pages Desk (24/7)**: https://anidorca.github.io/trading-swarm-dec2026/
- **Local Always-Live Server**: `http://localhost:8765` (`python3 dashboard/server.py`)

## Summary of Virtually Placed Trades (5,000.00 CHF · 100% Deployed)

| ID | Asset | Side & Lev | Margin (CHF) | Notional (CHF) | Entry Price & Time (CET) | Expected Take-Out (CET) | Exact Duration | Stop-Loss | TP1 / TP2 / TP3 | Council |
|---|---|---|---:|---:|---|---|---|---|---|---|
| **T04** | **Brent Crude (`BZ=F`)** | **LONG 5x** | 1,600.00 | 8,000.00 | `85.03` (Dec 17 02:12) | **Dec 23 18:00 CET** *(35% trim Dec 18)* | **6d 16h (159.8h)** | `82.26` (-260.8 CHF) | `88.27` / `92.02` / `95.68` | **5/5** (8.0) |
| **T02** | **USD/CHF (`USDCHF=X`)** | **SHORT 10x** | 1,400.00 | 14,000.00 | `0.8725` (Dec 17 02:12) | **Dec 23 17:00 CET** | **6d 15h (158.8h)** | `0.8803` (-124.6 CHF) | `0.8626` / `0.8543` / `0.8443` | **5/5** (7.2) |
| **T01** | **USD/JPY (`USDJPY=X`)** | **SHORT 8x** | 1,100.00 | 8,800.00 | `162.109` (Dec 17 02:12) | **Dec 18 21:00 CET** | **1d 19h (42.8h)** | `163.21` (-59.8 CHF) | `160.88` / `159.28` / `157.63` | **4/5** (7.5) |
| **T14** | **Henry Hub NatGas (`NG=F`)** | **LONG 3x** | 900.00 | 2,700.00 | `3.928` (Dec 17 02:12) | **Dec 21 18:00 CET** | **4d 16h (111.8h)** | `3.668` (-178.7 CHF) | `4.158` / `4.358` / `4.947` | **4/5** (7.0) |

See [TRADE_PLAN_DEC17_24_2026.md](./TRADE_PLAN_DEC17_24_2026.md) for the complete 50-agent + 5-council dossier, GitHub quant mining, legendary non-luck playbooks, and scenario tables.
