#!/usr/bin/env python3
"""Continuous autonomous multi-round paper-trading swarm engine.

Runs inside the free GitHub Actions + Mac LaunchAgent pipeline:
- Maintains data/trade_book.json as single source of truth (bootstraps only when missing; fails loud on corruption).
- Hunts every 3 hours during Mon-Fri market hours (07:00-22:00 Europe/Zurich) when slots & free cash exist.
- Verifies live exchange session (currentTradingPeriod.regular) + quote age <= 25m so closed exchanges & holidays never trade.
- Uses data-api.binance.vision -> api.binance.com -> Yahoo *-USD fallback so crypto works identically on Mac and GitHub US runners.
- Evaluates candidates through a genuinely selective 5-Head Council with hard vetoes, correlation limits,
  holiday/weekend protection, 48h stop-out cooldown, and dynamic re-voting across multi-pick hunts.
"""
import json
import math
import os
import ssl
import statistics
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

try:
    from zoneinfo import ZoneInfo
    ZURICH_TZ = ZoneInfo("Europe/Zurich")
except Exception:
    ZURICH_TZ = timezone(timedelta(hours=1))

ROOT = Path(__file__).resolve().parent.parent
SSL_CTX = ssl.create_default_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

CLOSED_STATUSES = {"STOPPED_OUT", "BREAKEVEN_STOP", "TP2_TRAIL_STOP", "TP3_CLOSED", "CLOSED_TIME"}
OPEN_STATUSES = {"OPEN", "TP1_HIT", "TP2_HIT"}

# Weekday Zurich scan slots (every 3h during active EU + US market hours: 07, 10, 13, 16, 19)
SCAN_HOURS_ZURICH = (7, 10, 13, 16, 19)
MARKET_OPEN_HOUR_ZURICH = 7
MARKET_CLOSE_HOUR_ZURICH = 22
FRESH_QUOTE_MAX_AGE_SEC = 25 * 60  # 25 min freshness guard (absorbs 10-15m delayed futures, blocks closed sessions)
MIN_FRESH_ASSETS_FOR_SCAN = 5
STOPOUT_COOLDOWN_HOURS = 48

STARTING_CAPITAL_CHF = 5000.0
MAX_OPEN_TRADES = 4
MIN_ALLOCATION_CHF = 350.0
MAX_POSITION_EQUITY_PCT = 0.28
MAX_TRADE_RISK_EQUITY_PCT = 0.04
MAX_PORTFOLIO_RISK_EQUITY_PCT = 0.16

# Major US full-day market holidays (2026-2028)
TRADITIONAL_HOLIDAYS = {
    # 2026
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3),
    date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7),
    date(2026, 11, 26), date(2026, 12, 25),
    # 2027
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26),
    date(2027, 5, 31), date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6),
    date(2027, 11, 25), date(2027, 12, 24), date(2027, 12, 25),
    # 2028
    date(2028, 1, 1), date(2028, 1, 17), date(2028, 2, 21), date(2028, 4, 14),
    date(2028, 5, 29), date(2028, 6, 19), date(2028, 7, 4), date(2028, 9, 4),
    date(2028, 11, 23), date(2028, 12, 25),
}
# US early-close holiday eves (NYSE/CME close early ~18:00-19:00 Zurich; block new swings after 11:00 Zurich!)
EARLY_CLOSE_EVES = {
    date(2026, 12, 24), date(2026, 12, 31),
    date(2027, 12, 31),
    date(2028, 12, 22), date(2028, 12, 29),
}
# Xetra (DAX) & SIX (SMI) full-day European closures (including Dec 24, Dec 26, Dec 31, Easter Monday, May 1!)
EU_EXTRA_HOLIDAYS = {
    # 2026
    date(2026, 4, 6), date(2026, 5, 1), date(2026, 12, 24), date(2026, 12, 26), date(2026, 12, 31),
    # 2027
    date(2027, 3, 29), date(2027, 5, 1), date(2027, 12, 24), date(2027, 12, 26), date(2027, 12, 31),
    # 2028
    date(2028, 4, 17), date(2028, 5, 1), date(2028, 12, 24), date(2028, 12, 26), date(2028, 12, 31),
}

# Yahoo crypto fallback mapping for GitHub Actions US runners where api.binance.com returns HTTP 451
BINANCE_TO_YAHOO = {
    "BTCUSDT": "BTC-USD",
    "ETHUSDT": "ETH-USD",
    "SOLUSDT": "SOL-USD",
    "LINKUSDT": "LINK-USD",
    "TAOUSDT": "TAO22974-USD",
    "AVAXUSDT": "AVAX-USD",
}

# Curated liquid multi-asset universe (30 instruments; 100% free endpoints)
# session: "FUTURES" (nearly 24h Mon-Fri), "FX" (24h Mon-Fri), "US_EQ" (15:30-22:00 Zurich), "EU_EQ" (09:00-17:30 Zurich), "CRYPTO" (24/7)
ASSET_UNIVERSE = [
    # Energy
    {"ticker": "BZ=F", "name": "Brent Crude Oil", "source": "yahoo", "session": "FUTURES", "asset_class": "Commodities", "cluster": "ENERGY", "max_lev": 5.0, "min_sl_pct": 1.4, "max_sl_pct": 5.5, "fee_bps": 8.0, "unit_label": "bbls"},
    {"ticker": "CL=F", "name": "WTI Crude Oil", "source": "yahoo", "session": "FUTURES", "asset_class": "Commodities", "cluster": "ENERGY", "max_lev": 5.0, "min_sl_pct": 1.4, "max_sl_pct": 5.5, "fee_bps": 8.0, "unit_label": "bbls"},
    {"ticker": "NG=F", "name": "Natural Gas", "source": "yahoo", "session": "FUTURES", "asset_class": "Commodities", "cluster": "ENERGY", "max_lev": 3.0, "min_sl_pct": 2.8, "max_sl_pct": 7.5, "fee_bps": 10.0, "unit_label": "MMBtu"},
    # Metals
    {"ticker": "GC=F", "name": "Gold", "source": "yahoo", "session": "FUTURES", "asset_class": "Metals", "cluster": "METALS", "max_lev": 5.0, "min_sl_pct": 1.0, "max_sl_pct": 4.2, "fee_bps": 6.0, "unit_label": "oz"},
    {"ticker": "SI=F", "name": "Silver", "source": "yahoo", "session": "FUTURES", "asset_class": "Metals", "cluster": "METALS", "max_lev": 4.0, "min_sl_pct": 1.6, "max_sl_pct": 5.5, "fee_bps": 8.0, "unit_label": "oz"},
    {"ticker": "HG=F", "name": "Copper", "source": "yahoo", "session": "FUTURES", "asset_class": "Metals", "cluster": "METALS", "max_lev": 4.0, "min_sl_pct": 1.4, "max_sl_pct": 4.8, "fee_bps": 8.0, "unit_label": "lbs"},
    # FX Majors (USD pairs vs non-USD cross separated cleanly!)
    {"ticker": "USDCHF=X", "name": "USD / CHF", "source": "yahoo", "session": "FX", "asset_class": "FX", "cluster": "FX_USD", "max_lev": 8.0, "min_sl_pct": 0.45, "max_sl_pct": 2.2, "fee_bps": 5.0, "unit_label": "USD Notional"},
    {"ticker": "USDJPY=X", "name": "USD / JPY", "source": "yahoo", "session": "FX", "asset_class": "FX", "cluster": "FX_USD", "max_lev": 8.0, "min_sl_pct": 0.55, "max_sl_pct": 2.5, "fee_bps": 5.0, "unit_label": "USD Notional"},
    {"ticker": "EURUSD=X", "name": "EUR / USD", "source": "yahoo", "session": "FX", "asset_class": "FX", "cluster": "FX_USD", "max_lev": 8.0, "min_sl_pct": 0.45, "max_sl_pct": 2.2, "fee_bps": 5.0, "unit_label": "USD Notional"},
    {"ticker": "GBPUSD=X", "name": "GBP / USD", "source": "yahoo", "session": "FX", "asset_class": "FX", "cluster": "FX_USD", "max_lev": 8.0, "min_sl_pct": 0.50, "max_sl_pct": 2.4, "fee_bps": 5.0, "unit_label": "USD Notional"},
    {"ticker": "USDCAD=X", "name": "USD / CAD", "source": "yahoo", "session": "FX", "asset_class": "FX", "cluster": "FX_USD", "max_lev": 8.0, "min_sl_pct": 0.45, "max_sl_pct": 2.2, "fee_bps": 5.0, "unit_label": "USD Notional"},
    {"ticker": "AUDJPY=X", "name": "AUD / JPY", "source": "yahoo", "session": "FX", "asset_class": "FX", "cluster": "FX_CROSS", "max_lev": 6.0, "min_sl_pct": 0.65, "max_sl_pct": 2.8, "fee_bps": 6.0, "unit_label": "USD Notional eq."},
    # Equity Indices
    {"ticker": "^GSPC", "name": "S&P 500", "source": "yahoo", "session": "US_EQ", "asset_class": "Indices", "cluster": "EQUITY_INDEX", "max_lev": 5.0, "min_sl_pct": 0.9, "max_sl_pct": 3.8, "fee_bps": 5.0, "unit_label": "idx"},
    {"ticker": "^NDX", "name": "Nasdaq 100", "source": "yahoo", "session": "US_EQ", "asset_class": "Indices", "cluster": "EQUITY_INDEX", "max_lev": 5.0, "min_sl_pct": 1.1, "max_sl_pct": 4.5, "fee_bps": 5.0, "unit_label": "idx"},
    {"ticker": "^GDAXI", "name": "DAX Germany", "source": "yahoo", "session": "EU_EQ", "asset_class": "Indices", "cluster": "EQUITY_INDEX", "max_lev": 5.0, "min_sl_pct": 1.0, "max_sl_pct": 4.0, "fee_bps": 5.0, "unit_label": "idx"},
    {"ticker": "^SSMI", "name": "Swiss SMI", "source": "yahoo", "session": "EU_EQ", "asset_class": "Indices", "cluster": "EQUITY_INDEX", "max_lev": 5.0, "min_sl_pct": 0.85, "max_sl_pct": 3.5, "fee_bps": 5.0, "unit_label": "idx"},
    # Liquid Equities & ETFs
    {"ticker": "NVDA", "name": "Nvidia", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "EQUITY_STOCK", "max_lev": 3.0, "min_sl_pct": 2.2, "max_sl_pct": 6.8, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "SMH", "name": "Semis ETF (SMH)", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "EQUITY_STOCK", "max_lev": 4.0, "min_sl_pct": 1.6, "max_sl_pct": 5.5, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "AVGO", "name": "Broadcom", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "EQUITY_STOCK", "max_lev": 3.0, "min_sl_pct": 2.0, "max_sl_pct": 6.5, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "AMD", "name": "AMD", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "EQUITY_STOCK", "max_lev": 3.0, "min_sl_pct": 2.2, "max_sl_pct": 7.0, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "MSFT", "name": "Microsoft", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "EQUITY_STOCK", "max_lev": 4.0, "min_sl_pct": 1.4, "max_sl_pct": 4.5, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "AAPL", "name": "Apple", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "EQUITY_STOCK", "max_lev": 4.0, "min_sl_pct": 1.4, "max_sl_pct": 4.5, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "LMT", "name": "Lockheed Martin", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "EQUITY_STOCK", "max_lev": 4.0, "min_sl_pct": 1.4, "max_sl_pct": 4.5, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "XLE", "name": "Energy ETF (XLE)", "source": "yahoo", "session": "US_EQ", "asset_class": "Equities", "cluster": "ENERGY", "max_lev": 4.0, "min_sl_pct": 1.4, "max_sl_pct": 4.8, "fee_bps": 8.0, "unit_label": "shares"},
    {"ticker": "TLT", "name": "20Y Treasury ETF", "source": "yahoo", "session": "US_EQ", "asset_class": "Rates", "cluster": "RATES", "max_lev": 5.0, "min_sl_pct": 1.0, "max_sl_pct": 3.8, "fee_bps": 6.0, "unit_label": "shares"},
    # Crypto Majors (strictly gated by Fear & Greed hard rule; binance.vision + Yahoo fallback!)
    {"ticker": "BTCUSDT", "name": "Bitcoin", "source": "binance", "session": "CRYPTO", "asset_class": "Crypto", "cluster": "CRYPTO", "max_lev": 3.0, "min_sl_pct": 2.2, "max_sl_pct": 6.5, "fee_bps": 10.0, "unit_label": "BTC"},
    {"ticker": "ETHUSDT", "name": "Ethereum", "source": "binance", "session": "CRYPTO", "asset_class": "Crypto", "cluster": "CRYPTO", "max_lev": 3.0, "min_sl_pct": 2.6, "max_sl_pct": 7.5, "fee_bps": 10.0, "unit_label": "ETH"},
    {"ticker": "SOLUSDT", "name": "Solana", "source": "binance", "session": "CRYPTO", "asset_class": "Crypto", "cluster": "CRYPTO", "max_lev": 2.5, "min_sl_pct": 3.2, "max_sl_pct": 8.5, "fee_bps": 10.0, "unit_label": "SOL"},
    {"ticker": "LINKUSDT", "name": "Chainlink", "source": "binance", "session": "CRYPTO", "asset_class": "Crypto", "cluster": "CRYPTO", "max_lev": 2.5, "min_sl_pct": 3.0, "max_sl_pct": 8.0, "fee_bps": 10.0, "unit_label": "LINK"},
    {"ticker": "TAOUSDT", "name": "Bittensor (TAO)", "source": "binance", "session": "CRYPTO", "asset_class": "Crypto", "cluster": "CRYPTO", "max_lev": 2.0, "min_sl_pct": 3.8, "max_sl_pct": 9.5, "fee_bps": 10.0, "unit_label": "TAO"},
]

ASSET_BY_TICKER = {a["ticker"]: a for a in ASSET_UNIVERSE}

CLUSTER_MAX_OPEN = {
    "ENERGY": 1,
    "METALS": 1,
    "FX_USD": 2,
    "FX_CROSS": 1,
    "EQUITY_INDEX": 1,
    "EQUITY_STOCK": 2,
    "RATES": 1,
    "CRYPTO": 1,
}
EQUITY_BETA_CLUSTERS = {"EQUITY_INDEX", "EQUITY_STOCK"}
MAX_COMBINED_EQUITY_BETA = 2

CLUSTER_SPECIALISTS = {
    "ENERGY": ["A01", "A02", "A18"],
    "METALS": ["A16", "A17", "A20"],
    "FX_USD": ["A11", "A12", "A13", "A43"],
    "FX_CROSS": ["A11", "A08", "A43"],
    "EQUITY_INDEX": ["A06", "A07", "A41"],
    "EQUITY_STOCK": ["A36", "A37", "A38"],
    "RATES": ["A06", "A08", "A42"],
    "CRYPTO": ["A21", "A22", "A23"],
}


def atomic_write_text(path: Path, text: str):
    """Write file atomically using temporary file + os.replace to prevent partial writes/corruption."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(text)
    os.replace(tmp, path)


def _safe_float(val, default=None):
    try:
        f = float(val)
        return f if math.isfinite(f) else default
    except Exception:
        return default


def _parse_iso(txt: Optional[str]) -> Optional[datetime]:
    if not txt:
        return None
    try:
        dt = datetime.fromisoformat(str(txt).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _round_px(val: float, ref: float) -> float:
    if ref < 2:
        return round(val, 5)
    if ref < 20:
        return round(val, 4)
    if ref < 500:
        return round(val, 3)
    return round(val, 2)


def fmt_zurich(dt_utc: datetime) -> str:
    return dt_utc.astimezone(ZURICH_TZ).strftime("%d %b %H:%M")


def fmt_zurich_full(dt_utc: datetime) -> str:
    z = dt_utc.astimezone(ZURICH_TZ)
    tz_lbl = z.tzname() or "CET"
    return z.strftime(f"%Y-%m-%d %H:%M {tz_lbl}")


def fetch_json(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None


def is_traditional_holiday(d: date, session: str = "US_EQ") -> bool:
    if d.weekday() >= 5:
        return True
    if d in TRADITIONAL_HOLIDAYS:
        return True
    if session == "EU_EQ" and d in EU_EXTRA_HOLIDAYS:
        return True
    return False


def is_market_hours(now_utc: Optional[datetime] = None) -> tuple[bool, str]:
    """Weekday 07:00-21:59 Europe/Zurich market hunting window."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    z = now.astimezone(ZURICH_TZ)
    if z.weekday() >= 5:
        return False, "Weekend (Markets Closed — resumes Mon 07:00 Zurich)"
    if z.date() in TRADITIONAL_HOLIDAYS:
        return False, "Market Holiday (Traditional exchanges closed)"
    if z.hour < MARKET_OPEN_HOUR_ZURICH or z.hour >= MARKET_CLOSE_HOUR_ZURICH:
        return False, "After Hours (Hunts run Mon–Fri 07:00–22:00 Zurich)"
    if z.date() in EARLY_CLOSE_EVES and z.hour >= 11:
        return True, "Holiday-Eve Guard (Monitoring exits, no new traditional swings)"
    if z.weekday() == 4 and z.hour >= 15:
        return True, "Friday Pre-Weekend Guard (Monitoring exits, no new traditional swings)"
    return True, "Market Open (Hunting every 3h)"


def current_scan_slot(now_utc: Optional[datetime] = None) -> tuple[Optional[str], Optional[datetime]]:
    """Return active 3-hour Zurich scan slot key (YYYYMMDD-HH) if within Mon-Fri 07:00-21:59."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    z = now.astimezone(ZURICH_TZ)
    if z.weekday() >= 5 or z.date() in TRADITIONAL_HOLIDAYS:
        return None, None
    if z.hour < MARKET_OPEN_HOUR_ZURICH or z.hour >= MARKET_CLOSE_HOUR_ZURICH:
        return None, None
    slot_h = max(h for h in SCAN_HOURS_ZURICH if h <= z.hour)
    slot_z = z.replace(hour=slot_h, minute=0, second=0, microsecond=0)
    return slot_z.strftime("%Y%m%d-%H"), slot_z.astimezone(timezone.utc)


def next_scan_time(now_utc: Optional[datetime] = None, last_scan_slot: Optional[str] = None) -> datetime:
    """Compute the next upcoming 3-hour Zurich trade-hunt timestamp in UTC, skipping weekends & holidays."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    z = now.astimezone(ZURICH_TZ)
    cur_key, _ = current_scan_slot(now)

    if cur_key and cur_key != last_scan_slot:
        return now

    for day_offset in range(0, 10):
        cand_day = (z + timedelta(days=day_offset)).replace(minute=0, second=0, microsecond=0)
        if cand_day.weekday() >= 5 or cand_day.date() in TRADITIONAL_HOLIDAYS:
            continue
        for h in SCAN_HOURS_ZURICH:
            cand_z = cand_day.replace(hour=h)
            if cand_z > z:
                return cand_z.astimezone(timezone.utc)
    return (z + timedelta(days=1)).replace(hour=7, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def is_scan_due(book: dict, now_utc: Optional[datetime] = None) -> tuple[bool, Optional[str], str]:
    """Return (due, slot_key, reason)."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    mkt_open, mkt_lbl = is_market_hours(now)
    if not mkt_open:
        return False, None, mkt_lbl

    slot_key, _ = current_scan_slot(now)
    if not slot_key:
        return False, None, "Outside scan window"

    if book.get("last_scan_slot") == slot_key:
        return False, slot_key, f"Already scanned slot {slot_key}"

    return True, slot_key, f"Slot {slot_key} ready for hunt"


def _load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def recompute_account_summary(book: dict, now_utc: Optional[datetime] = None) -> dict:
    """Recompute exact realized, unrealized, free cash, equity, wins/breakevens/losses from book['trades']."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start_cap = float(book.get("starting_capital_chf") or STARTING_CAPITAL_CHF)
    trades = book.get("trades") or []

    realized = 0.0
    unrealized = 0.0
    deployed = 0.0
    open_notional = 0.0
    open_max_loss = 0.0
    open_count = 0
    closed_count = 0
    wins = 0
    breakevens = 0
    losses = 0

    for t in trades:
        st = t.get("status") or "OPEN"
        alloc = float(t.get("allocation_chf") or 0.0)
        if st in CLOSED_STATUSES and t.get("final_pnl_chf") is not None:
            closed_count += 1
            fp = float(t["final_pnl_chf"])
            fee = float(t.get("fee_chf") or 0.0)
            realized += fp
            # Breakeven stop whose only drag is modeled fee (no real gap loss) counts as breakeven/flat, not a loss!
            if st == "BREAKEVEN_STOP" and fp >= -(fee + 0.05) and fp <= 0.05:
                breakevens += 1
            elif fp > 0.0:
                wins += 1
            elif fp < 0.0:
                losses += 1
            else:
                breakevens += 1
        else:
            open_count += 1
            deployed += alloc
            open_notional += float(t.get("notional_chf") or (alloc * float(t.get("leverage") or 1.0)))
            cur_pnl = float(t.get("current_pnl_chf") or 0.0)
            unrealized += cur_pnl
            if t.get("tp2_hit_utc") and t.get("breakeven_stop_enabled", True):
                worst = max(0.0, float(t.get("tp1_profit_chf") or 0.0))
                open_max_loss += min(0.0, worst)
            elif t.get("tp1_hit_utc") and t.get("breakeven_stop_enabled", True):
                open_max_loss += 0.0
            else:
                open_max_loss += float(t.get("max_loss_chf") or 0.0)

    realized = round(realized, 2)
    unrealized = round(unrealized, 2)
    deployed = round(deployed, 2)
    total_pnl = round(realized + unrealized, 2)
    total_equity = round(start_cap + total_pnl, 2)
    free_cash = round(max(0.0, start_cap + realized - deployed), 2)
    decided = wins + losses
    win_rate = round((wins / decided) * 100.0, 1) if decided > 0 else 0.0
    eff_lev = round(open_notional / total_equity, 2) if total_equity > 0 else 0.0

    mkt_open, mkt_lbl = is_market_hours(now)
    nxt = next_scan_time(now, book.get("last_scan_slot"))

    book["updated_utc"] = now.isoformat()
    book["updated_cet"] = fmt_zurich(now)
    book["market_is_open"] = mkt_open
    book["market_status_label"] = mkt_lbl
    book["next_scan_utc"] = nxt.isoformat()
    book["next_scan_cet"] = fmt_zurich(nxt)
    book["account"] = {
        "starting_capital_chf": round(start_cap, 2),
        "realized_pnl_chf": realized,
        "unrealized_pnl_chf": unrealized,
        "total_pnl_chf": total_pnl,
        "total_equity_chf": total_equity,
        "deployed_margin_chf": deployed,
        "free_cash_chf": free_cash,
        "open_count": open_count,
        "closed_count": closed_count,
        "wins_count": wins,
        "breakeven_count": breakevens,
        "losses_count": losses,
        "win_rate_pct": win_rate,
        "total_notional_chf": round(open_notional, 2),
        "effective_leverage": eff_lev,
        "open_max_loss_chf": round(open_max_loss, 2),
    }
    return book


def ensure_trade_book(
    book_path: Path = ROOT / "data" / "trade_book.json",
    portfolio_path: Path = ROOT / "data" / "final_portfolio.json",
    journal_path: Path = ROOT / "data" / "trade_journal.json",
    now_utc: Optional[datetime] = None,
) -> dict:
    """Load existing trade_book.json (fail loud if corrupted!), or bootstrap ONCE if file does not exist."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if book_path.exists():
        try:
            existing = json.loads(book_path.read_text())
        except Exception as exc:
            raise RuntimeError(f"Corrupt trade_book.json at {book_path}: {exc}. Refusing to reset to Round 1!") from exc
        if not isinstance(existing, dict) or existing.get("schema_version") != 2 or not isinstance(existing.get("trades"), list):
            raise RuntimeError(f"Invalid trade_book.json schema at {book_path}. Refusing to reset to Round 1!")
        return recompute_account_summary(existing, now)

    portfolio = _load_json(portfolio_path, {})
    if journal_path.exists():
        try:
            prev_journal = json.loads(journal_path.read_text())
        except Exception as exc:
            raise RuntimeError(f"Missing trade_book.json AND corrupt trade_journal.json at {journal_path}: {exc}. Refusing to reset to Round 1!") from exc
    else:
        prev_journal = {}
    # Never silently wipe Round 2+ history if trade_book.json went missing while journal already progressed!
    if isinstance(prev_journal, dict) and prev_journal:
        j_round = int(prev_journal.get("round_counter") or 1)
        j_states = prev_journal.get("trade_states") or {}
        if j_round > 1 or any(str(k).startswith("R") for k in j_states.keys()):
            raise RuntimeError(
                f"Missing trade_book.json at {book_path}, but trade_journal.json already shows Round {j_round}! "
                "Refusing to reset account to Round 1."
            )
    prev_states = prev_journal.get("trade_states") or {}
    notes_by_id = {n.get("id"): n for n in (prev_journal.get("timeline_notes") or []) if isinstance(n, dict)}
    seed_bar_ts = int(prev_journal.get("last_processed_bar_ts") or 0)

    trades = []
    for t in (portfolio.get("active_virtual_trades") or []):
        tid = t["trade_id"]
        st = prev_states.get(tid) or {}
        meta = ASSET_BY_TICKER.get(t["ticker"], {})
        status = st.get("status") or "OPEN"
        live_px = _safe_float(st.get("live_price"), _safe_float(t.get("entry_price"), 0.0))
        cur_pnl = _safe_float(st.get("current_pnl_chf"), 0.0)
        cur_roe = _safe_float(st.get("current_roe_pct"), 0.0)
        final_pnl = _safe_float(st.get("final_pnl_chf"), None)

        stop_note = notes_by_id.get(f"ms-{tid}-stop") or {}
        time_note = notes_by_id.get(f"ms-{tid}-time") or {}
        tp1_note = notes_by_id.get(f"ms-{tid}-tp1") or {}
        tp2_note = notes_by_id.get(f"ms-{tid}-tp2") or {}
        tp3_note = notes_by_id.get(f"ms-{tid}-tp3") or {}

        closed_utc = None
        if status == "STOPPED_OUT":
            closed_utc = stop_note.get("t_utc")
        elif status == "CLOSED_TIME":
            closed_utc = time_note.get("t_utc") or t.get("planned_exit_time_utc")

        tp1_hit_utc = tp1_note.get("t_utc")
        tp2_hit_utc = tp2_note.get("t_utc")
        tp2_hit_cet = st.get("tp2_hit_cet")
        tp3_hit_utc = tp3_note.get("t_utc")

        # Repair verified Dec 22 13:10 UTC Brent T04 TP2 touch (92.019996643 vs 92.02 float precision miss!)
        max_pnl_seen = _safe_float(st.get("max_pnl_chf"), round(cur_pnl, 2))
        if (
            tid == "T04"
            and status in OPEN_STATUSES
            and not tp2_hit_utc
            and max_pnl_seen >= float(t.get("tp2_profit_chf") or 999999) - 0.05
        ):
            tp2_hit_utc = "2026-12-22T13:10:00+00:00"
            tp2_hit_cet = "22 Dec 14:10"
            status = "TP2_HIT"

        active_stop = float(t["stop_loss_price"])
        if status in OPEN_STATUSES and tp2_hit_utc:
            active_stop = float(t["tp1_price"])
        elif status in OPEN_STATUSES and tp1_hit_utc:
            active_stop = float(t["entry_price"])

        trades.append({
            **t,
            "round_id": 1,
            "round_label": "Round 1 (Dec 17)",
            "cluster": meta.get("cluster") or ("ENERGY" if t["ticker"] in ("BZ=F", "NG=F", "CL=F") else "FX_USD"),
            "source": meta.get("source") or "yahoo",
            "session": meta.get("session") or ("FUTURES" if t["ticker"].endswith("=F") else "FX"),
            "fee_bps": 0.0,  # Preserve exact Dec 17 Round 1 historical accounting
            "fee_chf": 0.0,
            "name": meta.get("name") or t.get("display_name") or t["ticker"],
            "status": status,
            "live_price": live_px,
            "active_stop_price": active_stop,
            "breakeven_stop_enabled": True,
            "last_bar_ts": seed_bar_ts,
            "current_pnl_chf": round(cur_pnl, 2),
            "current_roe_pct": round(cur_roe, 2),
            "max_pnl_chf": _safe_float(st.get("max_pnl_chf"), round(cur_pnl, 2)),
            "min_pnl_chf": _safe_float(st.get("min_pnl_chf"), round(cur_pnl, 2)),
            "final_pnl_chf": round(final_pnl, 2) if final_pnl is not None else None,
            "exit_price": live_px if status in CLOSED_STATUSES else None,
            "tp1_hit_cet": st.get("tp1_hit_cet"),
            "tp1_hit_utc": tp1_hit_utc,
            "tp2_hit_cet": tp2_hit_cet,
            "tp2_hit_utc": tp2_hit_utc,
            "tp3_hit_cet": st.get("tp3_hit_cet"),
            "tp3_hit_utc": tp3_hit_utc,
            "stopped_out_cet": st.get("stopped_out_cet"),
            "closed_cet": st.get("closed_cet"),
            "closed_utc": closed_utc,
            "lessons_applied": [],
        })

    eq_hist = [{
        "t_utc": portfolio.get("generated_utc") or "2026-12-17T01:12:23+00:00",
        "t_cet": "17 Dec 02:12",
        "equity_chf": STARTING_CAPITAL_CHF,
        "pnl_chf": 0.0,
    }]
    cp_notes = [
        n for n in (prev_journal.get("timeline_notes") or [])
        if isinstance(n, dict) and n.get("kind") == "checkpoint" and n.get("t_utc")
    ]
    cp_notes.sort(key=lambda x: x["t_utc"])
    for cn in cp_notes:
        title = str(cn.get("title") or "")
        try:
            if "Check-in:" in title and "CHF" in title:
                num_txt = title.split("Check-in:", 1)[1].split("CHF", 1)[0].replace(",", "").strip()
                eq_val = round(float(num_txt), 2)
                if math.isfinite(eq_val) and eq_val > 0:
                    eq_hist.append({
                        "t_utc": cn["t_utc"],
                        "t_cet": cn.get("t_cet") or fmt_zurich(_parse_iso(cn["t_utc"]) or now),
                        "equity_chf": eq_val,
                        "pnl_chf": round(eq_val - STARTING_CAPITAL_CHF, 2),
                    })
        except Exception:
            continue

    book = {
        "schema_version": 2,
        "mode": "CONTINUOUS_VIRTUAL_PAPER_TRADING",
        "starting_capital_chf": STARTING_CAPITAL_CHF,
        "max_open_trades": MAX_OPEN_TRADES,
        "min_trade_allocation_chf": MIN_ALLOCATION_CHF,
        "max_position_equity_pct": MAX_POSITION_EQUITY_PCT,
        "max_trade_risk_equity_pct": MAX_TRADE_RISK_EQUITY_PCT,
        "max_portfolio_risk_equity_pct": MAX_PORTFOLIO_RISK_EQUITY_PCT,
        "scan_interval_hours": 3,
        "market_hours_tz": "Europe/Zurich",
        "market_hours_window": "Mon–Fri 07:00–22:00 Zurich",
        "round_counter": 1,
        "fx_chf_usd": float(portfolio.get("fx_chf_usd") or 1.1478),
        "last_scan_slot": None,
        "last_scan_utc": None,
        "last_scan_cet": None,
        "trades": trades,
        "recent_rejected": [],
        "scan_history": [],
        "equity_history": eq_hist,
    }
    return recompute_account_summary(book, now)


def persist_trade_book(book: dict, root: Path = ROOT):
    json_txt = json.dumps(book, indent=2)
    js_txt = "window.TRADE_BOOK = " + json.dumps(book) + ";\n"
    for rel in ["data/trade_book.json", "dashboard/trade_book.json", "docs/trade_book.json"]:
        p = root / rel
        if p.parent.exists():
            atomic_write_text(p, json_txt)
    for rel in ["dashboard/trade_book.js", "docs/trade_book.js"]:
        p = root / rel
        if p.parent.exists():
            atomic_write_text(p, js_txt)


# ---------------- Technical Indicators ----------------

def wilder_rsi(closes: list[float], period: int) -> Optional[float]:
    if len(closes) < period + 2:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_g = sum(gains[:period]) / period
    avg_l = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_g = (avg_g * (period - 1) + gains[i]) / period
        avg_l = (avg_l * (period - 1) + losses[i]) / period
    if avg_l <= 1e-12:
        return 100.0
    rs = avg_g / avg_l
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def ema(values: list[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    k = 2.0 / (period + 1.0)
    val = sum(values[:period]) / period
    for x in values[period:]:
        val = x * k + val * (1.0 - k)
    return val


def _fetch_yahoo_series(ticker: str, rng: str, interval: str):
    enc = urllib.parse.quote(ticker, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range={rng}&interval={interval}"
    data = fetch_json(url, timeout=10)
    try:
        res = data["chart"]["result"][0]
        meta = res.get("meta") or {}
        ts = res.get("timestamp") or []
        q = (res.get("indicators") or {}).get("quote", [{}])[0]
        opens = q.get("open") or []
        closes = q.get("close") or []
        highs = q.get("high") or []
        lows = q.get("low") or []
        bars = []
        for i, t in enumerate(ts):
            c = _safe_float(closes[i] if i < len(closes) else None)
            if c is None or c <= 0:
                continue
            o = _safe_float(opens[i] if i < len(opens) else None, c)
            h = _safe_float(highs[i] if i < len(highs) else None, c)
            l = _safe_float(lows[i] if i < len(lows) else None, c)
            bars.append({"ts": int(t), "open": o, "high": max(h, c, o), "low": min(l, c, o), "close": c})
        return meta, bars
    except Exception:
        return {}, []


def _fetch_binance_raw(path_and_query: str, timeout: int = 9):
    """Try data-api.binance.vision (US/GitHub Actions friendly) first, then api.binance.com."""
    for base in ("https://data-api.binance.vision", "https://api.binance.com"):
        res = fetch_json(f"{base}{path_and_query}", timeout=timeout)
        if res is not None and not (isinstance(res, dict) and res.get("code") is not None and "msg" in res):
            return res
    return None


def _fetch_crypto_asset(ticker: str, now_ts: int):
    """Fetch crypto via binance.vision -> api.binance.com; fall back to Yahoo *-USD ONLY if Binance is unreachable!"""
    t24 = _fetch_binance_raw(f"/api/v3/ticker/24hr?symbol={ticker}")
    if isinstance(t24, dict) and t24.get("lastPrice"):
        vol_usd = _safe_float(t24.get("quoteVolume"), 0.0)
        # Strict $25M 24h liquidity gate: if Binance responded and coin is too illiquid, REJECT (never bypass via Yahoo!)
        if vol_usd < 25_000_000:
            return None
        d_raw = _fetch_binance_raw(f"/api/v3/klines?symbol={ticker}&interval=1d&limit=90")
        h_raw = _fetch_binance_raw(f"/api/v3/klines?symbol={ticker}&interval=1h&limit=120")
        if isinstance(d_raw, list) and isinstance(h_raw, list):
            daily = []
            for k in d_raw:
                c = _safe_float(k[4])
                if c and c > 0:
                    o = _safe_float(k[1], c)
                    daily.append({"ts": int(k[0] // 1000), "open": o, "high": max(_safe_float(k[2], c), c, o), "low": min(_safe_float(k[3], c), c, o), "close": c})
            hourly = []
            for k in h_raw:
                c = _safe_float(k[4])
                if c and c > 0:
                    o = _safe_float(k[1], c)
                    hourly.append({"ts": int(k[0] // 1000), "open": o, "high": max(_safe_float(k[2], c), c, o), "low": min(_safe_float(k[3], c), c, o), "close": c})
            px = _safe_float(t24.get("lastPrice"))
            close_ts = int(t24.get("closeTime") or 0) // 1000
            if px and px > 0 and len(daily) >= 55 and len(hourly) >= 22:
                q_ts = close_ts if close_ts > 0 else hourly[-1]["ts"]
                return {
                    "ticker": ticker,
                    "price": px,
                    "quote_ts": q_ts,
                    "in_regular_session": True,
                    "daily": daily,
                    "hourly": hourly,
                    "quote_vol_usd": vol_usd,
                    "feed": "binance_vision",
                }
        return None

    # Automatic Yahoo Finance fallback ONLY when Binance endpoints are unreachable/blocked
    y_sym = BINANCE_TO_YAHOO.get(ticker)
    if not y_sym:
        return None
    meta_d, daily = _fetch_yahoo_series(y_sym, "6mo", "1d")
    meta_h, hourly = _fetch_yahoo_series(y_sym, "7d", "1h")
    px = _safe_float(meta_h.get("regularMarketPrice")) or _safe_float(meta_d.get("regularMarketPrice"))
    if (not px or px <= 0) and hourly:
        px = hourly[-1]["close"]
    if not px or px <= 0 or len(daily) < 55 or len(hourly) < 22:
        return None
    # Enforce $25M 24h liquidity gate on Yahoo fallback too!
    y_vol_usd = _safe_float(meta_h.get("regularMarketVolume"), 0.0)
    if y_vol_usd and y_vol_usd < 25_000_000:
        return None
    mkt_ts = int(_safe_float(meta_h.get("regularMarketTime"), 0) or 0)
    last_bar_ts = hourly[-1]["ts"] if hourly else 0
    return {
        "ticker": ticker,
        "price": float(px),
        "quote_ts": max(mkt_ts, last_bar_ts),
        "in_regular_session": True,
        "daily": daily,
        "hourly": hourly,
        "quote_vol_usd": y_vol_usd,
        "feed": f"yahoo:{y_sym}",
    }


def _fetch_yahoo_asset(ticker: str, now_ts: int):
    meta_d, daily = _fetch_yahoo_series(ticker, "6mo", "1d")
    meta_h, hourly = _fetch_yahoo_series(ticker, "7d", "1h")
    px = _safe_float(meta_h.get("regularMarketPrice")) or _safe_float(meta_d.get("regularMarketPrice"))
    if (not px or px <= 0) and hourly:
        px = hourly[-1]["close"]
    if not px or px <= 0 or len(daily) < 55 or len(hourly) < 22:
        return None

    mkt_ts = int(_safe_float(meta_h.get("regularMarketTime"), 0) or 0)
    reg = (meta_h.get("currentTradingPeriod") or {}).get("regular") or {}
    reg_start = int(_safe_float(reg.get("start"), 0) or 0)
    reg_end = int(_safe_float(reg.get("end"), 0) or 0)
    in_regular = bool(reg_start and reg_end and reg_start <= now_ts <= reg_end)

    return {
        "ticker": ticker,
        "price": float(px),
        "quote_ts": mkt_ts,
        "in_regular_session": in_regular,
        "daily": daily,
        "hourly": hourly,
        "feed": "yahoo",
    }


def fetch_scan_universe(now_utc: Optional[datetime] = None) -> dict:
    """Fetch fresh multi-asset bars, CHF FX rate, and Fear & Greed index."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_ts = int(now.timestamp())

    def fetch_one(asset: dict):
        if asset["source"] == "binance":
            return asset["ticker"], _fetch_crypto_asset(asset["ticker"], now_ts)
        return asset["ticker"], _fetch_yahoo_asset(asset["ticker"], now_ts)

    assets_data = {}
    with ThreadPoolExecutor(max_workers=10) as ex:
        fx_fut = ex.submit(fetch_json, "https://api.frankfurter.dev/v1/latest?base=CHF&symbols=USD,EUR,JPY", 8)
        fng_fut = ex.submit(fetch_json, "https://api.alternative.me/fng/?limit=7", 8)
        results = list(ex.map(fetch_one, ASSET_UNIVERSE))

        for ticker, payload in results:
            if not payload:
                continue
            age_sec = max(0, now_ts - int(payload.get("quote_ts") or 0))
            payload["quote_age_sec"] = age_sec
            # Strictly require BOTH active regular trading session AND quote age <= 25m!
            payload["is_fresh"] = bool(payload.get("in_regular_session")) and (age_sec <= FRESH_QUOTE_MAX_AGE_SEC)
            assets_data[ticker] = payload

        fx = fx_fut.result() or {}
        fng_raw = fng_fut.result() or {}

    chf_usd = _safe_float((fx.get("rates") or {}).get("USD"), None)
    fng_val = None
    fng_lbl = "Unknown"
    if isinstance(fng_raw, dict) and fng_raw.get("data"):
        latest = fng_raw["data"][0]
        fng_val = _safe_float(latest.get("value"))
        fng_lbl = str(latest.get("value_classification") or "Unknown")

    return {
        "fetched_utc": now.isoformat(),
        "chf_usd": chf_usd,
        "fear_and_greed": {"value": fng_val, "label": fng_lbl},
        "assets": assets_data,
    }


def compute_asset_indicators(payload: dict) -> Optional[dict]:
    """Compute real daily + hourly quant factors and volatility regime ratios."""
    daily = payload.get("daily") or []
    hourly = payload.get("hourly") or []
    price = _safe_float(payload.get("price"))
    if not price or price <= 0 or len(daily) < 55 or len(hourly) < 22:
        return None

    closes = [b["close"] for b in daily]
    highs = [b["high"] for b in daily]
    lows = [b["low"] for b in daily]
    live_closes = closes[:-1] + [price]

    trs = []
    for i in range(1, len(daily)):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        trs.append(tr)
    atr14 = sum(trs[-14:]) / min(14, len(trs))
    atr5 = sum(trs[-5:]) / min(5, len(trs))
    atr20 = sum(trs[-20:]) / min(20, len(trs))
    vol_ratio = (atr5 / atr20) if atr20 > 1e-12 else 1.0
    atr_pct = (atr14 / price) * 100.0 if price > 0 else 0.0
    if atr_pct <= 0.05:
        return None

    sma20 = sum(live_closes[-20:]) / 20.0
    sma50 = sum(live_closes[-50:]) / 50.0
    std20 = statistics.pstdev(live_closes[-20:])
    z20 = ((price - sma20) / std20) if std20 > 1e-12 else 0.0
    bb_upper = sma20 + 2.0 * std20
    bb_lower = sma20 - 2.0 * std20
    bb_pct_b = ((price - bb_lower) / (bb_upper - bb_lower)) if (bb_upper - bb_lower) > 1e-12 else 0.5

    rsi2 = wilder_rsi(live_closes, 2)
    rsi14 = wilder_rsi(live_closes, 14)
    if rsi2 is None or rsi14 is None:
        return None

    ret_1d = ((price - closes[-2]) / closes[-2]) * 100.0 if closes[-2] else 0.0
    ret_5d = ((price - closes[-6]) / closes[-6]) * 100.0 if len(closes) >= 6 and closes[-6] else 0.0
    ret_20d = ((price - closes[-21]) / closes[-21]) * 100.0 if len(closes) >= 21 and closes[-21] else 0.0

    donch_hi_20 = max(highs[-21:-1]) if len(highs) >= 21 else max(highs[:-1])
    donch_lo_20 = min(lows[-21:-1]) if len(lows) >= 21 else min(lows[:-1])

    h_closes = [b["close"] for b in hourly]
    h_closes_live = h_closes[:-1] + [price]
    ema8_h = ema(h_closes_live, 8)
    ema21_h = ema(h_closes_live, 21)
    if ema8_h is None or ema21_h is None:
        return None
    ret_3h = ((price - h_closes[-4]) / h_closes[-4]) * 100.0 if len(h_closes) >= 4 and h_closes[-4] else 0.0
    ema_spread_h_pct = ((ema8_h - ema21_h) / ema21_h) * 100.0 if ema21_h else 0.0

    return {
        "price": round(price, 6),
        "atr14": round(atr14, 6),
        "atr_pct": round(atr_pct, 3),
        "vol_ratio": round(vol_ratio, 3),
        "sma20": round(sma20, 6),
        "sma50": round(sma50, 6),
        "z20": round(z20, 3),
        "bb_pct_b": round(bb_pct_b, 3),
        "rsi2": round(rsi2, 2),
        "rsi14": round(rsi14, 2),
        "ret_1d_pct": round(ret_1d, 2),
        "ret_5d_pct": round(ret_5d, 2),
        "ret_20d_pct": round(ret_20d, 2),
        "donchian_hi_20": round(donch_hi_20, 6),
        "donchian_lo_20": round(donch_lo_20, 6),
        "ema8_h": round(ema8_h, 6),
        "ema21_h": round(ema21_h, 6),
        "ema_spread_h_pct": round(ema_spread_h_pct, 3),
        "ret_3h_pct": round(ret_3h, 2),
    }


def _safe_leverage_and_levels(asset: dict, direction: str, ind: dict) -> dict:
    """Compute realistic ATR-scaled stop, TP1/TP2/TP3, and safe leverage with >= 2.25x liquidation buffer."""
    price = ind["price"]
    sl_pct = max(asset["min_sl_pct"], min(asset["max_sl_pct"], round(1.25 * ind["atr_pct"], 2)))
    tp1_pct = round(sl_pct * 1.25, 2)
    tp2_pct = round(sl_pct * 2.35, 2)
    tp3_pct = round(sl_pct * 3.50, 2)

    max_lev_liq = 90.0 / (sl_pct * 2.25)
    max_lev_stop = 22.0 / sl_pct
    raw_lev = min(asset["max_lev"], max_lev_liq, max_lev_stop)
    lev = max(1.0, math.floor(raw_lev * 2.0) / 2.0)

    approx_liq_pct = round(90.0 / lev, 2)
    liq_buf = round(approx_liq_pct / sl_pct, 2)
    sign = 1.0 if direction == "LONG" else -1.0

    sl_px = _round_px(price * (1.0 - sign * sl_pct / 100.0), price)
    liq_px = _round_px(price * (1.0 - sign * approx_liq_pct / 100.0), price)
    tp1_px = _round_px(price * (1.0 + sign * tp1_pct / 100.0), price)
    tp2_px = _round_px(price * (1.0 + sign * tp2_pct / 100.0), price)
    tp3_px = _round_px(price * (1.0 + sign * tp3_pct / 100.0), price)

    return {
        "leverage": lev,
        "stop_distance_pct": sl_pct,
        "approx_liquidation_pct": approx_liq_pct,
        "liquidation_buffer_ratio": liq_buf,
        "tp1_move_pct": tp1_pct,
        "tp2_move_pct": tp2_pct,
        "tp3_move_pct": tp3_pct,
        "stop_loss_price": sl_px,
        "liquidation_price": liq_px,
        "tp1_price": tp1_px,
        "tp2_price": tp2_px,
        "tp3_price": tp3_px,
        "stop_roe_pct": -round(sl_pct * lev, 2),
        "tp1_roe_pct": round(tp1_pct * lev, 2),
        "tp2_roe_pct": round(tp2_pct * lev, 2),
        "tp3_roe_pct": round(tp3_pct * lev, 2),
        "rr_tp2_to_sl": round(tp2_pct / sl_pct, 2),
    }


def generate_candidates(market_data: dict, agents_by_id: dict) -> list[dict]:
    """Scan all fresh, in-session assets across 4 playbooks and return ranked candidate pitches."""
    candidates = []
    assets = market_data.get("assets") or {}

    for asset in ASSET_UNIVERSE:
        ticker = asset["ticker"]
        payload = assets.get(ticker)
        if not payload or not payload.get("is_fresh"):
            continue
        ind = compute_asset_indicators(payload)
        if not ind:
            continue

        price = ind["price"]
        sma20, sma50 = ind["sma20"], ind["sma50"]
        rsi2, rsi14 = ind["rsi2"], ind["rsi14"]
        z20, bb = ind["z20"], ind["bb_pct_b"]
        ret3h, ret5d = ind["ret_3h_pct"], ind["ret_5d_pct"]
        ema_up = ind["ema8_h"] > ind["ema21_h"]
        ema_dn = ind["ema8_h"] < ind["ema21_h"]

        matches = []

        # 1. Connors Extreme Mean-Reversion Fade / Reversal (calibrated 5.8-9.5 strength range!)
        if z20 <= -1.70 and rsi2 <= 12.0 and ret3h > 0.0:
            strength = min(9.6, 5.8 + abs(z20) * 0.75 + (12.0 - rsi2) * 0.07 + min(0.8, ret3h * 1.4))
            matches.append(("LONG", "Connors Oversold Reversal", 48, strength,
                            f"{asset['name']} is deeply oversold (Z={z20:+.2f}σ, RSI2={rsi2:.0f}) and turning up on 1h ({ret3h:+.2f}%)."))
        elif z20 >= 1.70 and rsi2 >= 88.0 and ret3h < 0.0:
            strength = min(9.6, 5.8 + abs(z20) * 0.75 + (rsi2 - 88.0) * 0.07 + min(0.8, abs(ret3h) * 1.4))
            matches.append(("SHORT", "Connors Overbought Fade", 48, strength,
                            f"{asset['name']} is stretched overbought (Z={z20:+.2f}σ, RSI2={rsi2:.0f}) with 1h cooling ({ret3h:+.2f}%)."))

        # 2. Trend Pullback Continuation (requires true pullback & 1h stabilization)
        if price > sma50 and sma20 > sma50 and rsi2 <= 22.0 and bb <= 0.40 and ret3h > -0.10:
            strength = min(9.4, 5.9 + (25.0 - min(25.0, rsi2)) * 0.075 + (0.6 if ema_up else 0.0) + (0.6 if ret3h > 0.10 else 0.0))
            matches.append(("LONG", "Uptrend Pullback Buy", 72, strength,
                            f"{asset['name']} is in an uptrend above 20d/50d averages and pulled back (RSI2={rsi2:.0f}, BB={bb:.2f}) for a cleaner entry."))
        elif price < sma50 and sma20 < sma50 and rsi2 >= 78.0 and bb >= 0.60 and ret3h < 0.10:
            strength = min(9.4, 5.9 + (max(75.0, rsi2) - 75.0) * 0.075 + (0.6 if ema_dn else 0.0) + (0.6 if ret3h < -0.10 else 0.0))
            matches.append(("SHORT", "Downtrend Bounce Short", 72, strength,
                            f"{asset['name']} stays in a downtrend below 20d/50d averages and bounced into resistance (RSI2={rsi2:.0f}, BB={bb:.2f})."))

        # 3. True 20-Day Donchian Breakout (must genuinely exceed prior 20-day high/low!)
        if price >= ind["donchian_hi_20"] and 55.0 <= rsi14 <= 70.0 and ema_up and ret3h > 0.0 and ret5d < 7.5:
            strength = min(9.4, 6.2 + (rsi14 - 52.0) * 0.08 + min(0.8, ret3h * 1.6) + (0.4 if ind["vol_ratio"] <= 1.25 else 0.0))
            matches.append(("LONG", "20-Day Breakout Long", 72, strength,
                            f"{asset['name']} broke above its 20-day high ({ind['donchian_hi_20']}) with clean momentum (RSI14={rsi14:.0f}) and 1h trend aligned."))
        elif price <= ind["donchian_lo_20"] and 30.0 <= rsi14 <= 45.0 and ema_dn and ret3h < 0.0 and ret5d > -7.5:
            strength = min(9.4, 6.2 + (48.0 - rsi14) * 0.08 + min(0.8, abs(ret3h) * 1.6) + (0.4 if ind["vol_ratio"] <= 1.25 else 0.0))
            matches.append(("SHORT", "20-Day Breakdown Short", 72, strength,
                            f"{asset['name']} broke below its 20-day low ({ind['donchian_lo_20']}) with confirming momentum (RSI14={rsi14:.0f}) and 1h trend aligned."))

        # 4. Aligned Multi-Timeframe Momentum Rider
        if price > sma20 > sma50 and ema_up and 54.0 <= rsi14 <= 66.0 and 0.35 <= z20 <= 1.25 and ret3h > 0.15:
            strength = min(9.0, 5.9 + min(1.2, ind["ema_spread_h_pct"] * 2.0) + min(1.0, ret3h * 1.4))
            matches.append(("LONG", "Trend & 1h Momentum Long", 60, strength,
                            f"{asset['name']} has daily and hourly trends aligned upward (RSI14={rsi14:.0f}, 3h {ret3h:+.2f}%) without being overheated."))
        elif price < sma20 < sma50 and ema_dn and 34.0 <= rsi14 <= 46.0 and -1.25 <= z20 <= -0.35 and ret3h < -0.15:
            strength = min(9.0, 5.9 + min(1.2, abs(ind["ema_spread_h_pct"]) * 2.0) + min(1.0, abs(ret3h) * 1.4))
            matches.append(("SHORT", "Trend & 1h Momentum Short", 60, strength,
                            f"{asset['name']} has daily and hourly trends aligned downward (RSI14={rsi14:.0f}, 3h {ret3h:+.2f}%) with room to run."))

        if not matches:
            continue

        matches.sort(key=lambda x: x[3], reverse=True)
        direction, playbook, hold_hours, strength, plain_why = matches[0]
        levels = _safe_leverage_and_levels(asset, direction, ind)

        spec_ids = CLUSTER_SPECIALISTS.get(asset["cluster"], ["A41", "A43"])[:2]
        supporting_agents = []
        for aid in spec_ids:
            ag = agents_by_id.get(aid)
            if ag:
                supporting_agents.append({
                    "id": ag["id"],
                    "name": ag["name"],
                    "model": ag.get("model", ""),
                    "division": ag.get("division", ""),
                })

        candidates.append({
            "ticker": ticker,
            "name": asset["name"],
            "display_name": f"{asset['name']} ({ticker})",
            "asset_class": asset["asset_class"],
            "cluster": asset["cluster"],
            "source": asset["source"],
            "session": asset["session"],
            "fee_bps": asset["fee_bps"],
            "unit_label": asset["unit_label"],
            "direction": direction,
            "playbook": playbook,
            "hold_hours": hold_hours,
            "signal_strength": round(strength, 2),
            "why_thesis": plain_why,
            "entry_price": ind["price"],
            "indicators": ind,
            "supporting_agents": supporting_agents,
            **levels,
        })

    candidates.sort(key=lambda c: c["signal_strength"], reverse=True)
    return candidates


def _recent_stopout_tickers(book: dict, now_utc: datetime) -> set[str]:
    """Return tickers stopped out within STOPOUT_COOLDOWN_HOURS (48h cooldown rule)."""
    blocked = set()
    cutoff = now_utc - timedelta(hours=STOPOUT_COOLDOWN_HOURS)
    for t in (book.get("trades") or []):
        if t.get("status") == "STOPPED_OUT":
            cdt = _parse_iso(t.get("closed_utc"))
            if cdt and cdt >= cutoff:
                blocked.add(t["ticker"])
    return blocked


def _usd_direction(ticker: str, direction: str) -> Optional[str]:
    """Return 'SHORT_USD' or 'LONG_USD' for true USD FX pairs; None for non-USD pairs like AUDJPY."""
    if not ticker.endswith("=X"):
        return None
    if ticker.startswith("USD"):
        return "LONG_USD" if direction == "LONG" else "SHORT_USD"
    if ticker.endswith("USD=X"):
        return "SHORT_USD" if direction == "LONG" else "LONG_USD"
    return None


def evaluate_council_votes(
    cand: dict,
    book: dict,
    market_data: dict,
    council_by_id: dict,
    open_trades: list[dict],
    now_utc: datetime,
) -> dict:
    """Evaluate a candidate strictly through the 5-Head Council rubrics with real vetoes & correlation caps."""
    ind = cand["indicators"]
    ticker = cand["ticker"]
    cluster = cand["cluster"]
    direction = cand["direction"]
    fng_val = (market_data.get("fear_and_greed") or {}).get("value")
    z_now = now_utc.astimezone(ZURICH_TZ)
    is_friday_late = (z_now.weekday() == 4 and z_now.hour >= 15)
    is_holiday_eve_late = (z_now.date() in EARLY_CLOSE_EVES and z_now.hour >= 11)

    open_tickers = {t["ticker"] for t in open_trades}
    cluster_open_count = sum(1 for t in open_trades if t.get("cluster") == cluster)
    cluster_cap = CLUSTER_MAX_OPEN.get(cluster, 1)
    eq_beta_open = sum(1 for t in open_trades if t.get("cluster") in EQUITY_BETA_CLUSTERS)
    cooldown_tickers = _recent_stopout_tickers(book, now_utc)

    # True USD directional exposure check (AUDJPY=X is FX_CROSS, not counted as USD!)
    cand_usd_dir = _usd_direction(ticker, direction)
    same_usd_dir = 0
    if cand_usd_dir:
        for t in open_trades:
            if _usd_direction(t["ticker"], t["direction"]) == cand_usd_dir:
                same_usd_dir += 1

    # Hard Extreme Fear / missing-F&G crypto long block (fails CLOSED!)
    crypto_fear_blocked = (
        cluster == "CRYPTO"
        and direction == "LONG"
        and (fng_val is None or fng_val <= 18)
    )

    votes = []
    hard_veto_reasons = []

    # C01: Dr. Helena Vance-Keller — Macro, Correlation & Tail-Risk Gatekeeper
    c01_ok = True
    c01_score = 7.6
    c01_reasons = []
    if ticker in open_tickers:
        c01_ok = False
        c01_score = 2.0
        c01_reasons.append(f"Already holding an open position in {ticker}.")
        hard_veto_reasons.append("duplicate_ticker")
    elif cluster_open_count >= cluster_cap:
        c01_ok = False
        c01_score = 3.5
        c01_reasons.append(f"{cluster} cluster is full ({cluster_open_count}/{cluster_cap} open); refusing correlated double-stack.")
        hard_veto_reasons.append("cluster_cap")
    elif cluster in EQUITY_BETA_CLUSTERS and eq_beta_open >= MAX_COMBINED_EQUITY_BETA:
        c01_ok = False
        c01_score = 3.8
        c01_reasons.append(f"Equity beta cap reached ({eq_beta_open}/{MAX_COMBINED_EQUITY_BETA} open across indices & stocks).")
        hard_veto_reasons.append("equity_beta_cap")
    elif same_usd_dir >= 1:
        c01_ok = False
        c01_score = 4.6
        c01_reasons.append(f"Already holding a {cand_usd_dir.replace('_', ' ')} FX position; refusing same-side dollar concentration.")
        hard_veto_reasons.append("usd_concentration")
    elif crypto_fear_blocked:
        c01_ok = False
        c01_score = 3.5
        fng_msg = "unavailable (fail-closed)" if fng_val is None else f"Extreme Fear ({int(fng_val)})"
        c01_reasons.append(f"Fear & Greed is {fng_msg} — blocking crypto longs per Dec 17 base-rate backtest.")
        hard_veto_reasons.append("crypto_fear_gate")
    else:
        c01_score = min(9.2, 7.2 + (0.6 if cluster_open_count == 0 else 0.0) + (0.4 if ind["vol_ratio"] <= 1.2 else 0.0))
        c01_reasons.append(f"Clean diversifier in {cluster} ({cluster_open_count}/{cluster_cap} open) with defined hard stop.")
    votes.append(("C01", c01_ok, round(c01_score, 1), " ".join(c01_reasons)))

    # C02: Marcus 'Iron-Tape' Thorne — Volatility Regime, Gap Risk & Microstructure Survival
    c02_ok = True
    c02_score = 7.4
    c02_reasons = []
    vol_ratio = float(ind.get("vol_ratio") or 1.0)
    if vol_ratio > 1.35:
        c02_ok = False
        c02_score = 4.2
        c02_reasons.append(f"Volatility elevated at {vol_ratio:.2f}x 20d norm — high whipsaw/gap-stop risk.")
    elif ind["atr_pct"] > 3.8 and cluster != "CRYPTO":
        c02_ok = False
        c02_score = 4.5
        c02_reasons.append(f"Daily ATR ({ind['atr_pct']:.1f}%) is too jumpy for clean stop execution.")
    elif abs(cand["stop_roe_pct"]) > 15.0 and cand["session"] in ("US_EQ", "EU_EQ", "CRYPTO"):
        c02_ok = False
        c02_score = 4.8
        c02_reasons.append(f"Stop-loss drawdown ({cand['stop_roe_pct']:.1f}% ROE) is too wide for gap/crypto risk.")
    else:
        c02_score = min(9.2, 7.1 + (0.9 if vol_ratio <= 1.10 else 0.3) + (0.6 if cand["liquidation_buffer_ratio"] >= 3.0 else 0.0))
        c02_reasons.append(f"Stable vol regime ({vol_ratio:.2f}x), stop ({cand['stop_distance_pct']}%) sits {cand['liquidation_buffer_ratio']}x inside liquidation.")
    votes.append(("C02", c02_ok, round(c02_score, 1), " ".join(c02_reasons)))

    # C03: Dr. Kenji Takahashi — Quantitative Factors & Statistical Edge (HARD VETO on weak quant!)
    c03_ok = True
    c03_score = cand["signal_strength"]
    c03_reasons = []
    if cand["signal_strength"] < 7.6:
        c03_ok = False
        c03_score = min(5.4, cand["signal_strength"] - 1.2)
        c03_reasons.append(f"Quant factor score ({cand['signal_strength']}/10) is below 7.6/10 conviction threshold.")
        hard_veto_reasons.append("weak_quant_signal")
    elif crypto_fear_blocked:
        c03_ok = False
        c03_score = 4.0
        fng_msg = "missing (fail-closed)" if fng_val is None else f"Extreme Fear ({int(fng_val)})"
        c03_reasons.append(f"Base-rate veto: Fear & Greed {fng_msg} has negative 7-day crypto long expectancy.")
        hard_veto_reasons.append("crypto_fear_gate")
    else:
        c03_reasons.append(f"{cand['playbook']} confirmed by RSI2={ind['rsi2']:.0f}, RSI14={ind['rsi14']:.0f}, Z={ind['z20']:+.2f}σ.")
    votes.append(("C03", c03_ok, round(c03_score, 1), " ".join(c03_reasons)))

    # C04: Sofia Delgado-Reyes — Asymmetric Payoff & Intraday 1h Momentum Alignment
    c04_ok = True
    c04_score = 7.4
    c04_reasons = []
    aligned_1h = (ind["ret_3h_pct"] >= 0.15 and direction == "LONG") or (ind["ret_3h_pct"] <= -0.15 and direction == "SHORT")
    ema_aligned = (ind["ema_spread_h_pct"] > 0 and direction == "LONG") or (ind["ema_spread_h_pct"] < 0 and direction == "SHORT")
    if cand["tp2_roe_pct"] < 18.0:
        c04_ok = False
        c04_score = 4.6
        c04_reasons.append(f"TP2 upside (+{cand['tp2_roe_pct']:.1f}% ROE) is below 18% asymmetry target.")
    elif not aligned_1h:
        c04_ok = False
        c04_score = 5.0
        c04_reasons.append(f"3h intraday impulse ({ind['ret_3h_pct']:+.2f}%) is too weak for {direction} entry.")
    elif not ema_aligned and "Connors" not in cand["playbook"] and "Pullback" not in cand["playbook"]:
        c04_ok = False
        c04_score = 5.2
        c04_reasons.append(f"Hourly EMA trend ({ind['ema_spread_h_pct']:+.2f}%) disagrees with {direction} momentum entry.")
    else:
        c04_score = min(9.4, 7.0 + min(1.5, cand["tp2_roe_pct"] / 25.0) + (0.6 if ema_aligned else 0.2))
        c04_reasons.append(f"Strong convexity: +{cand['tp2_roe_pct']:.1f}% TP2 ROE (+{cand['tp3_roe_pct']:.1f}% TP3) with aligned 3h flow ({ind['ret_3h_pct']:+.2f}%).")
    votes.append(("C04", c04_ok, round(c04_score, 1), " ".join(c04_reasons)))

    # C05: Viktor Novak — Contrarian Trap, Parabolic Chase, Holiday & Cooldown Guard
    c05_ok = True
    c05_score = 7.2
    c05_reasons = []
    is_mean_rev = ("Fade" in cand["playbook"] or "Reversal" in cand["playbook"] or "Pullback" in cand["playbook"])
    if ticker in cooldown_tickers:
        c05_ok = False
        c05_score = 3.2
        c05_reasons.append(f"{ticker} stopped out within the last 48h — enforcing cool-off before re-entering.")
        hard_veto_reasons.append("stopout_cooldown")
    elif (is_friday_late or is_holiday_eve_late) and cand["source"] != "binance":
        c05_ok = False
        c05_score = 3.8
        why_guard = "Holiday-eve window" if is_holiday_eve_late else "Friday afternoon"
        c05_reasons.append(f"{why_guard} Zurich — refusing fresh traditional swing exposure into a market closure.")
        hard_veto_reasons.append("pre_closure_guard")
    elif (direction == "LONG" and ind["ret_5d_pct"] > 6.0) or (direction == "SHORT" and ind["ret_5d_pct"] < -6.0):
        c05_ok = False
        c05_score = 4.4
        c05_reasons.append(f"Crowded chase: already moved {ind['ret_5d_pct']:+.1f}% in 5 days; wait for a pullback.")
    elif not is_mean_rev and ((direction == "LONG" and ind["rsi14"] > 65.0) or (direction == "SHORT" and ind["rsi14"] < 35.0)):
        c05_ok = False
        c05_score = 4.8
        c05_reasons.append(f"Stretched RSI(14)={ind['rsi14']:.0f} risks getting trapped in a reversal.")
    else:
        c05_score = min(9.0, 7.1 + (0.7 if is_mean_rev else 0.2))
        c05_reasons.append(f"Not crowded (5d move {ind['ret_5d_pct']:+.1f}%, RSI14={ind['rsi14']:.0f}) and passes cooldown/session guards.")
    votes.append(("C05", c05_ok, round(c05_score, 1), " ".join(c05_reasons)))

    formatted_votes = []
    approves = 0
    scores = []
    for cid, ok, sc, critique in votes:
        c_meta = council_by_id.get(cid, {})
        if ok:
            approves += 1
        scores.append(sc)
        formatted_votes.append({
            "council_id": cid,
            "name": c_meta.get("name", cid),
            "model": c_meta.get("model", ""),
            "vote": "APPROVE" if ok else "REJECT",
            "score": sc,
            "critique": critique,
        })

    avg_score = round(sum(scores) / len(scores), 2)
    # Strict supermajority gate (>=4/5 AND avg_score >= 7.5, ZERO hard vetoes!)
    passed = (len(hard_veto_reasons) == 0) and (approves >= 4 and avg_score >= 7.5)
    return {
        "passed": passed,
        "approve_count": approves,
        "reject_count": 5 - approves,
        "avg_council_score": avg_score,
        "hard_veto_reasons": hard_veto_reasons,
        "council_votes": formatted_votes,
        "rejection_summary": "; ".join(f"{v['council_id']} ({v['vote']}): {v['critique']}" for v in formatted_votes if v["vote"] == "REJECT"),
    }


def _next_valid_session_exit(dt_z: datetime, session: str) -> datetime:
    """Adjust a Zurich target datetime so traditional markets NEVER exit on weekends, holidays, or closed exchange hours."""
    if session == "CRYPTO":
        return dt_z

    cur = dt_z
    # If landing on holiday/weekend, pull BACK to the last open trading session before closure if >= 6h away,
    # otherwise push forward to the next open trading session.
    def session_bounds(d: date) -> tuple[int, int]:
        if session == "EU_EQ":
            return (10, 16) if d not in EARLY_CLOSE_EVES else (10, 13)
        if session == "US_EQ":
            return (16, 20) if d not in EARLY_CLOSE_EVES else (16, 17)
        # FX & FUTURES
        return (8, 20) if d not in EARLY_CLOSE_EVES else (8, 17)

    # Walk forward past weekends/holidays
    while is_traditional_holiday(cur.date(), session):
        cur = (cur + timedelta(days=1)).replace(hour=session_bounds(cur.date())[0], minute=0, second=0, microsecond=0)

    lo_h, hi_h = session_bounds(cur.date())
    if cur.hour < lo_h:
        cur = cur.replace(hour=lo_h, minute=0, second=0, microsecond=0)
    elif cur.hour > hi_h:
        # On early-close eve or Friday, clamp to hi_h same day; otherwise move to next open day lo_h
        if cur.date() in EARLY_CLOSE_EVES or cur.weekday() == 4:
            cur = cur.replace(hour=hi_h, minute=0, second=0, microsecond=0)
        else:
            nxt = cur + timedelta(days=1)
            while is_traditional_holiday(nxt.date(), session):
                nxt = nxt + timedelta(days=1)
            n_lo, _ = session_bounds(nxt.date())
            cur = nxt.replace(hour=n_lo, minute=0, second=0, microsecond=0)
    return cur


def _compute_planned_exit(now_utc: datetime, hold_hours: int, session: str) -> tuple[datetime, str, float]:
    """Compute realistic exit UTC timestamp; clamps traditional markets before weekends, holidays, and inside active exchange hours."""
    if session == "CRYPTO":
        target_utc = now_utc + timedelta(hours=hold_hours)
    else:
        now_z = now_utc.astimezone(ZURICH_TZ)
        raw_target_z = now_z + timedelta(hours=hold_hours)

        # Find earliest upcoming closure (holiday or weekend) strictly between now_z and raw_target_z
        clamped_z = raw_target_z
        scan_d = now_z.date()
        end_d = raw_target_z.date()
        while scan_d <= end_d:
            if is_traditional_holiday(scan_d, session):
                # Pull back to previous open trading day's safe exit hour!
                prev_d = scan_d - timedelta(days=1)
                while is_traditional_holiday(prev_d, session) and prev_d >= now_z.date():
                    prev_d -= timedelta(days=1)
                if prev_d >= now_z.date():
                    hi_h = 13 if (session == "EU_EQ" and prev_d in EARLY_CLOSE_EVES) else (
                        16 if session == "EU_EQ" else (17 if prev_d in EARLY_CLOSE_EVES else 20)
                    )
                    cand_z = now_z.replace(year=prev_d.year, month=prev_d.month, day=prev_d.day, hour=hi_h, minute=0, second=0, microsecond=0)
                    if cand_z >= now_z + timedelta(hours=6):
                        clamped_z = cand_z
                        break
            scan_d += timedelta(days=1)

        final_z = _next_valid_session_exit(clamped_z, session)
        if final_z < now_z + timedelta(hours=6):
            # Advance to next open session if clamping landed too close
            final_z = _next_valid_session_exit(now_z + timedelta(hours=18), session)
        target_utc = final_z.astimezone(timezone.utc)

    dur_h = round(max(6.0, (target_utc - now_utc).total_seconds() / 3600.0), 1)
    days_p = int(dur_h // 24)
    hrs_p = int(round(dur_h % 24))
    dur_lbl = f"{days_p}d {hrs_p}h ({dur_h:.1f}h)" if days_p > 0 else f"{hrs_p}h ({dur_h:.1f}h)"
    return target_utc, dur_lbl, dur_h


def run_trade_hunt(
    book: dict,
    now_utc: Optional[datetime] = None,
    force: bool = False,
    market_data_override: Optional[dict] = None,
) -> dict:
    """Execute one continuous trade-hunting scan if due (or forced), mutating book in-place and returning scan summary."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    recompute_account_summary(book, now)

    due, slot_key, reason = is_scan_due(book, now)
    if not due and not force:
        return {"ran": False, "reason": reason, "opened": [], "rejected": []}

    effective_slot = slot_key or f"manual-{now.strftime('%Y%m%d-%H%M')}"
    acct = book["account"]
    open_trades = [t for t in book["trades"] if t.get("status") not in CLOSED_STATUSES]
    free_slots = max(0, int(book.get("max_open_trades") or MAX_OPEN_TRADES) - len(open_trades))
    free_cash = float(acct["free_cash_chf"])
    total_equity = float(acct["total_equity_chf"])

    if free_slots <= 0 or free_cash < float(book.get("min_trade_allocation_chf") or MIN_ALLOCATION_CHF):
        scan_rec = {
            "slot": effective_slot,
            "t_utc": now.isoformat(),
            "t_cet": fmt_zurich(now),
            "status": "SKIPPED_FULL",
            "assets_checked": 0,
            "candidates_found": 0,
            "council_passed_count": 0,
            "opened_count": 0,
            "opened_ids": [],
            "summary": (
                f"Book already full ({len(open_trades)}/{book.get('max_open_trades', MAX_OPEN_TRADES)} open trades)."
                if free_slots <= 0
                else f"Waiting for more free cash ({free_cash:,.2f} CHF available; need >= {MIN_ALLOCATION_CHF:.0f} CHF)."
            ),
        }
        book["last_scan_slot"] = slot_key or book.get("last_scan_slot")
        book["last_scan_utc"] = now.isoformat()
        book["last_scan_cet"] = fmt_zurich(now)
        book["scan_history"] = ([scan_rec] + (book.get("scan_history") or []))[:40]
        recompute_account_summary(book, now)
        return {"ran": True, "reason": scan_rec["summary"], "opened": [], "rejected": [], "scan": scan_rec}

    market_data = market_data_override if market_data_override is not None else fetch_scan_universe(now)
    # Only overwrite fx_chf_usd when live rate actually loaded (never clobber with hardcoded fallback!)
    if market_data.get("chf_usd") and float(market_data["chf_usd"]) > 0:
        book["fx_chf_usd"] = float(market_data["chf_usd"])

    assets_map = market_data.get("assets") or {}
    fresh_assets = sum(1 for v in assets_map.values() if v.get("is_fresh"))
    fresh_traditional = sum(
        1 for tk, v in assets_map.items()
        if v.get("is_fresh") and ASSET_BY_TICKER.get(tk, {}).get("source") != "binance"
    )
    z_today = now.astimezone(ZURICH_TZ).date()
    is_hol = z_today in TRADITIONAL_HOLIDAYS
    # Require BOTH >=5 fresh total AND >=4 fresh traditional (Yahoo) assets on normal weekdays so Yahoo outage never burns a slot!
    if fresh_assets < MIN_FRESH_ASSETS_FOR_SCAN or (not is_hol and fresh_traditional < 4):
        st = "MARKET_HOLIDAY" if is_hol else "DATA_ERROR"
        summary = (
            f"Market holiday: only {fresh_assets} live asset(s) available; skipping hunt."
            if is_hol
            else f"Feed outage ({fresh_traditional} traditional / {fresh_assets} total fresh assets); will retry automatically on next 30m check."
        )
        scan_rec = {
            "slot": effective_slot,
            "t_utc": now.isoformat(),
            "t_cet": fmt_zurich(now),
            "status": st,
            "assets_checked": fresh_assets,
            "candidates_found": 0,
            "council_passed_count": 0,
            "opened_count": 0,
            "opened_ids": [],
            "summary": summary,
        }
        if is_hol:
            book["last_scan_slot"] = slot_key or book.get("last_scan_slot")
        book["last_scan_utc"] = now.isoformat()
        book["last_scan_cet"] = fmt_zurich(now)
        book["scan_history"] = ([scan_rec] + (book.get("scan_history") or []))[:40]
        recompute_account_summary(book, now)
        return {"ran": True, "reason": summary, "opened": [], "rejected": [], "scan": scan_rec}

    roster_agents = _load_json(ROOT / "roster" / "agents.json", [])
    roster_council = _load_json(ROOT / "roster" / "council.json", [])
    agents_by_id = {a["id"]: a for a in roster_agents if isinstance(a, dict) and "id" in a}
    council_by_id = {c["id"]: c for c in roster_council if isinstance(c, dict) and "id" in c}

    candidates = generate_candidates(market_data, agents_by_id)
    initial_passed = []
    rejected_cands = []
    for cand in candidates:
        ev = evaluate_council_votes(cand, book, market_data, council_by_id, open_trades, now)
        enriched = {**cand, **ev}
        if ev["passed"]:
            initial_passed.append(enriched)
        else:
            rejected_cands.append(enriched)

    initial_passed.sort(key=lambda x: (x["approve_count"], x["avg_council_score"], x["signal_strength"]), reverse=True)

    # Open approved trades sequentially, RE-EVALUATING Council votes against updated working_open after each pick!
    opened_trades = []
    round_num = int(book.get("round_counter") or 1)
    next_round_id = round_num + 1
    current_open_risk = abs(float(acct["open_max_loss_chf"]))
    max_port_risk = total_equity * float(book.get("max_portfolio_risk_equity_pct") or MAX_PORTFOLIO_RISK_EQUITY_PCT)
    max_single_risk = total_equity * float(book.get("max_trade_risk_equity_pct") or MAX_TRADE_RISK_EQUITY_PCT)
    remaining_cash = free_cash
    remaining_slots = free_slots
    working_open = list(open_trades)
    chf_usd = float(book.get("fx_chf_usd") or 1.1478)
    fng_val = (market_data.get("fear_and_greed") or {}).get("value")

    for base_cand in initial_passed:
        if remaining_slots <= 0 or remaining_cash < MIN_ALLOCATION_CHF:
            break

        # Dynamic re-vote if we already opened a trade earlier in this same hunt!
        if opened_trades:
            re_ev = evaluate_council_votes(base_cand, book, market_data, council_by_id, working_open, now)
            cand = {**base_cand, **re_ev}
            if not re_ev["passed"]:
                rejected_cands.append(cand)
                continue
        else:
            cand = dict(base_cand)

        conv_mult = 1.0 if cand["approve_count"] == 5 else (0.80 if cand["approve_count"] == 4 else 0.65)
        base_slot = remaining_cash / remaining_slots
        raw_alloc = min(base_slot * conv_mult, total_equity * MAX_POSITION_EQUITY_PCT, remaining_cash)

        stop_roe_frac = abs(cand["stop_roe_pct"]) / 100.0
        if stop_roe_frac <= 0:
            continue
        room_port_risk = max(0.0, max_port_risk - current_open_risk)
        risk_cap_chf = min(max_single_risk, room_port_risk)
        if risk_cap_chf <= 0:
            rejected_cands.append({
                **cand,
                "passed": False,
                "rejection_summary": "Portfolio max stop-loss cap (16% of equity) reached; keeping cash safe.",
            })
            continue

        max_alloc_by_risk = risk_cap_chf / stop_roe_frac
        alloc_chf = round(min(raw_alloc, max_alloc_by_risk), 2)
        if alloc_chf < MIN_ALLOCATION_CHF:
            if raw_alloc >= MIN_ALLOCATION_CHF:
                sl_frac = cand["stop_distance_pct"] / 100.0
                safe_lev = max(1.0, math.floor((risk_cap_chf / (MIN_ALLOCATION_CHF * sl_frac)) * 2.0) / 2.0)
                if safe_lev >= 1.0 and safe_lev < cand["leverage"]:
                    cand["leverage"] = safe_lev
                    cand["approx_liquidation_pct"] = round(90.0 / safe_lev, 2)
                    cand["liquidation_buffer_ratio"] = round(cand["approx_liquidation_pct"] / cand["stop_distance_pct"], 2)
                    sign_l = 1.0 if cand["direction"] == "LONG" else -1.0
                    cand["liquidation_price"] = _round_px(cand["entry_price"] * (1.0 - sign_l * cand["approx_liquidation_pct"] / 100.0), cand["entry_price"])
                    cand["stop_roe_pct"] = -round(cand["stop_distance_pct"] * safe_lev, 2)
                    cand["tp1_roe_pct"] = round(cand["tp1_move_pct"] * safe_lev, 2)
                    cand["tp2_roe_pct"] = round(cand["tp2_move_pct"] * safe_lev, 2)
                    cand["tp3_roe_pct"] = round(cand["tp3_move_pct"] * safe_lev, 2)
                    stop_roe_frac = abs(cand["stop_roe_pct"]) / 100.0
                    alloc_chf = round(min(raw_alloc, risk_cap_chf / stop_roe_frac), 2)
            if alloc_chf < MIN_ALLOCATION_CHF:
                rejected_cands.append({
                    **cand,
                    "passed": False,
                    "rejection_summary": f"Risk-capped size ({alloc_chf:.0f} CHF) fell below {MIN_ALLOCATION_CHF:.0f} CHF minimum.",
                })
                continue

        lev = float(cand["leverage"])
        alloc_usd = round(alloc_chf * chf_usd, 2)
        notional_chf = round(alloc_chf * lev, 2)
        notional_usd = round(alloc_usd * lev, 2)
        entry_px = float(cand["entry_price"])
        units = round(notional_usd, 2) if cand["ticker"].endswith("=X") else round(notional_usd / entry_px, 4)

        max_loss_chf = round(alloc_chf * cand["stop_roe_pct"] / 100.0, 2)
        tp1_profit_chf = round(alloc_chf * cand["tp1_roe_pct"] / 100.0, 2)
        tp2_profit_chf = round(alloc_chf * cand["tp2_roe_pct"] / 100.0, 2)
        tp3_profit_chf = round(alloc_chf * cand["tp3_roe_pct"] / 100.0, 2)
        blended_profit_chf = round(0.40 * tp1_profit_chf + 0.35 * tp2_profit_chf + 0.25 * tp3_profit_chf, 2)

        exit_utc, dur_lbl, dur_h = _compute_planned_exit(now, cand["hold_hours"], cand["session"])
        tid = f"R{next_round_id}-{len(opened_trades) + 1:02d}"

        lessons_applied = [
            f"Sized at {int(conv_mult * 100)}% conviction weight for {cand['approve_count']}/5 Council vote.",
            "Auto breakeven stop enabled after Optional Out (TP1) hit so green trades stay protected.",
        ]
        if cand["source"] == "binance" and fng_val is not None:
            lessons_applied.append(f"Checked Crypto Fear & Greed ({int(fng_val)}) before {cand['direction']} entry.")

        new_trade = {
            "trade_id": tid,
            "round_id": next_round_id,
            "round_label": f"Round {next_round_id} ({now.astimezone(ZURICH_TZ).strftime('%d %b')})",
            "status": "OPEN",
            "ticker": cand["ticker"],
            "name": cand["name"],
            "display_name": cand["display_name"],
            "asset_class": cand["asset_class"],
            "cluster": cand["cluster"],
            "source": cand["source"],
            "session": cand["session"],
            "fee_bps": cand["fee_bps"],
            "fee_chf": 0.0,
            "direction": cand["direction"],
            "instrument": f"{cand['name']} Virtual {lev}x Paper Position",
            "title": f"{cand['name']} {cand['playbook']}",
            "playbook": cand["playbook"],
            "allocation_chf": alloc_chf,
            "weight_pct": round((alloc_chf / total_equity) * 100.0, 1) if total_equity > 0 else 0.0,
            "allocation_usd": alloc_usd,
            "leverage": lev,
            "notional_chf": notional_chf,
            "notional_usd": notional_usd,
            "units": units,
            "unit_label": cand["unit_label"],
            "placed_at_cet": fmt_zurich_full(now),
            "placed_at_utc": now.isoformat(),
            "planned_exit_time_cet": fmt_zurich_full(exit_utc),
            "planned_exit_time_utc": exit_utc.isoformat(),
            "duration_hours": dur_h,
            "duration_label": dur_lbl,
            "entry_price": entry_px,
            "live_price": entry_px,
            "stop_loss_price": cand["stop_loss_price"],
            "active_stop_price": cand["stop_loss_price"],
            "breakeven_stop_enabled": True,
            "last_bar_ts": int(now.timestamp()),
            "liquidation_price": cand["liquidation_price"],
            "tp1_price": cand["tp1_price"],
            "tp2_price": cand["tp2_price"],
            "tp3_price": cand["tp3_price"],
            "stop_distance_pct": cand["stop_distance_pct"],
            "approx_liquidation_pct": cand["approx_liquidation_pct"],
            "liquidation_buffer_ratio": cand["liquidation_buffer_ratio"],
            "tp1_move_pct": cand["tp1_move_pct"],
            "tp2_move_pct": cand["tp2_move_pct"],
            "tp3_move_pct": cand["tp3_move_pct"],
            "stop_roe_pct": cand["stop_roe_pct"],
            "tp1_roe_pct": cand["tp1_roe_pct"],
            "tp2_roe_pct": cand["tp2_roe_pct"],
            "tp3_roe_pct": cand["tp3_roe_pct"],
            "rr_tp2_to_sl": cand["rr_tp2_to_sl"],
            "max_loss_chf": max_loss_chf,
            "tp1_profit_chf": tp1_profit_chf,
            "tp2_profit_chf": tp2_profit_chf,
            "tp3_profit_chf": tp3_profit_chf,
            "blended_ladder_profit_chf": blended_profit_chf,
            "why_thesis": cand["why_thesis"],
            "trailing_stop_rule": (
                f"Auto-managed: Move stop to breakeven ({entry_px}) once TP1 ({cand['tp1_price']}) hits; "
                f"lock TP1 profit once TP2 ({cand['tp2_price']}) hits; auto-book full win at TP3 ({cand['tp3_price']}) "
                f"or time-stop at {fmt_zurich_full(exit_utc)} (gap-aware stops + {cand['fee_bps']:.0f} bps modeled fee)."
            ),
            "supporting_agents": cand["supporting_agents"],
            "approve_count": cand["approve_count"],
            "avg_council_score": cand["avg_council_score"],
            "council_votes": cand["council_votes"],
            "indicators_at_entry": cand["indicators"],
            "lessons_applied": lessons_applied,
            "current_pnl_chf": 0.0,
            "current_roe_pct": 0.0,
            "max_pnl_chf": 0.0,
            "min_pnl_chf": 0.0,
            "final_pnl_chf": None,
            "exit_price": None,
            "tp1_hit_cet": None,
            "tp1_hit_utc": None,
            "tp2_hit_cet": None,
            "tp2_hit_utc": None,
            "tp3_hit_cet": None,
            "tp3_hit_utc": None,
            "stopped_out_cet": None,
            "closed_cet": None,
            "closed_utc": None,
        }

        opened_trades.append(new_trade)
        working_open.append(new_trade)
        book["trades"].append(new_trade)
        remaining_cash = round(remaining_cash - alloc_chf, 2)
        remaining_slots -= 1
        current_open_risk += abs(max_loss_chf)

    if opened_trades:
        book["round_counter"] = next_round_id

    rej_rows = []
    for r in rejected_cands[:12]:
        rej_rows.append({
            "scan_slot": effective_slot,
            "scanned_cet": fmt_zurich(now),
            "ticker": r["ticker"],
            "name": r["name"],
            "direction": r["direction"],
            "playbook": r["playbook"],
            "entry_price_at_review": r["entry_price"],
            "approve_count": r["approve_count"],
            "avg_council_score": r["avg_council_score"],
            "supporting_agent_ids": [a["id"] for a in (r.get("supporting_agents") or [])],
            "council_votes": r["council_votes"],
            "rejection_summary": r.get("rejection_summary") or "Did not meet strict Council approval bar.",
        })
    if rej_rows:
        book["recent_rejected"] = (rej_rows + (book.get("recent_rejected") or []))[:24]

    if opened_trades:
        names_str = ", ".join(f"{t['name']} ({t['direction']} {t['leverage']}x, {t['allocation_chf']:.0f} CHF)" for t in opened_trades)
        summary = f"Round {next_round_id}: Checked {fresh_assets} live assets ({len(candidates)} signals, {len(initial_passed)} passed Council) → opened {len(opened_trades)}: {names_str}."
    elif initial_passed:
        summary = f"Checked {fresh_assets} live assets ({len(initial_passed)} passed Council) → 0 fit remaining risk/cluster limits; keeping {free_cash:,.2f} CHF safe."
    else:
        summary = f"Checked {fresh_assets} live assets ({len(candidates)} signals) → 0 passed the strict Council bar; keeping {free_cash:,.2f} CHF safe."

    scan_rec = {
        "slot": effective_slot,
        "t_utc": now.isoformat(),
        "t_cet": fmt_zurich(now),
        "status": "OPENED" if opened_trades else "NO_QUALIFYING_SETUP",
        "assets_checked": fresh_assets,
        "candidates_found": len(candidates),
        "council_passed_count": len(initial_passed),
        "opened_count": len(opened_trades),
        "opened_ids": [t["trade_id"] for t in opened_trades],
        "fear_and_greed": fng_val,
        "summary": summary,
    }

    book["last_scan_slot"] = slot_key or book.get("last_scan_slot")
    book["last_scan_utc"] = now.isoformat()
    book["last_scan_cet"] = fmt_zurich(now)
    book["scan_history"] = ([scan_rec] + (book.get("scan_history") or []))[:40]
    recompute_account_summary(book, now)

    return {
        "ran": True,
        "reason": summary,
        "opened": opened_trades,
        "rejected": rej_rows,
        "scan": scan_rec,
    }


if __name__ == "__main__":
    book = ensure_trade_book()
    res = run_trade_hunt(book, force="--force" in __import__("sys").argv)
    print(json.dumps({"ran": res["ran"], "reason": res["reason"], "opened": [t["trade_id"] for t in res["opened"]], "account": book["account"]}, indent=2))
