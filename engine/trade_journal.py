#!/usr/bin/env python3
"""Automatic 24/7 continuous trade journal, per-trade 5m bar replay, gap-aware exits & lesson distiller."""
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from swarm_trader import (
    ASSET_BY_TICKER,
    ASSET_UNIVERSE,
    CLOSED_STATUSES,
    STARTING_CAPITAL_CHF,
    atomic_write_text,
    ensure_trade_book,
    fmt_zurich,
    recompute_account_summary,
)

ROOT = Path(__file__).resolve().parent.parent
PRICE_EPS_REL = 1e-5  # Absorbs IEEE-754 float noise (e.g. 92.0199966 vs 92.02)
TIME_EXIT_FRESHNESS_SEC = 45 * 60  # Only close on planned time if quote is genuinely fresh (never on stale holiday price!)
MAX_ROUTINE_CHECKPOINTS = 250  # Trim only routine check-ins; preserve ALL entries, new_trades, milestones & moves forever!

FRIENDLY_NAMES = {
    **{k: v["name"] for k, v in ASSET_BY_TICKER.items()},
    "BZ=F": "Brent Crude Oil",
    "USDCHF=X": "USD / CHF",
    "USDJPY=X": "USD / JPY",
    "NG=F": "Natural Gas",
}

STATUS_LABELS = {
    "TP3_CLOSED": "Best Out Booked (TP3)",
    "TP2_TRAIL_STOP": "Locked TP1 Profit (After TP2)",
    "BREAKEVEN_STOP": "Protected at Breakeven",
    "TP2_HIT": "Good Out Hit (TP2)",
    "TP1_HIT": "Optional Out Hit (TP1)",
    "STOPPED_OUT": "Stopped Out",
    "CLOSED_TIME": "Closed On Schedule",
}


def utc_half_hour_slot(dt_utc: datetime) -> tuple[datetime, str]:
    """Return floored UTC half-hour boundary (:00 or :30) and compact YYYYMMDDHHMM key."""
    dt = dt_utc.astimezone(timezone.utc)
    minute = 0 if dt.minute < 30 else 30
    slot_dt = dt.replace(minute=minute, second=0, microsecond=0)
    return slot_dt, slot_dt.strftime("%Y%m%d%H%M")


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


def _valid_px(val) -> Optional[float]:
    try:
        f = float(val)
        return f if (math.isfinite(f) and f > 0) else None
    except Exception:
        return None


def _load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def is_current_half_hour_fresh(
    journal_path: Path = ROOT / "data" / "trade_journal.json",
    now_utc: Optional[datetime] = None,
) -> tuple[bool, str]:
    """True when saved journal already has a checkpoint for the current UTC half-hour."""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    slot_dt, slot_key = utc_half_hour_slot(now)
    journal = _load_json(journal_path, {})
    if not isinstance(journal, dict) or not journal:
        return False, slot_key

    updated_dt = _parse_iso(journal.get("updated_utc"))
    if not updated_dt or updated_dt < slot_dt:
        return False, slot_key

    if journal.get("last_checkpoint_slot") == slot_key:
        return True, slot_key

    for note in journal.get("timeline_notes") or []:
        if isinstance(note, dict) and note.get("kind") == "checkpoint":
            ndt = _parse_iso(note.get("t_utc"))
            if ndt and utc_half_hour_slot(ndt)[1] == slot_key:
                return True, slot_key

    return False, slot_key


def _friendly(ticker: str, fallback: str = "") -> str:
    return FRIENDLY_NAMES.get(ticker) or fallback or ticker


def _pnl_at(trade: dict, price: float, apply_close_fee: bool = False) -> tuple[float, float, float]:
    """Return (pnl_chf, roe_pct, fee_chf). Modeled fee applies only on close for trades with fee_bps > 0."""
    entry = _valid_px(trade.get("entry_price"))
    px = _valid_px(price)
    alloc = float(trade.get("allocation_chf") or 0.0)
    lev = float(trade.get("leverage") or 1.0)
    if not entry or not px or alloc <= 0:
        return 0.0, 0.0, 0.0
    sign = 1.0 if trade.get("direction") == "LONG" else -1.0
    raw_roe = ((px - entry) / entry) * 100.0 * sign * lev
    gross_pnl = alloc * max(-99.5, raw_roe) / 100.0
    fee_chf = 0.0
    if apply_close_fee:
        fee_bps = float(trade.get("fee_bps") or 0.0)
        if fee_bps > 0:
            notional = float(trade.get("notional_chf") or (alloc * lev))
            fee_chf = round(notional * fee_bps / 10000.0, 2)
    net_pnl = max(-alloc * 0.995, gross_pnl - fee_chf)
    net_roe = (net_pnl / alloc) * 100.0
    return round(net_pnl, 2), round(net_roe, 2), fee_chf


def _fmt_chf(val: float, plus: bool = True) -> str:
    prefix = "+" if plus and val > 0 else ""
    return f"{prefix}{val:,.2f} CHF"


def _trade_to_state(t: dict) -> dict:
    return {
        "trade_id": t["trade_id"],
        "round_id": t.get("round_id", 1),
        "round_label": t.get("round_label", "Round 1"),
        "ticker": t["ticker"],
        "name": _friendly(t["ticker"], t.get("name") or t.get("display_name", "")),
        "direction": t["direction"],
        "leverage": float(t["leverage"]),
        "allocation_chf": float(t["allocation_chf"]),
        "status": t.get("status") or "OPEN",
        "live_price": float(t.get("live_price") or t["entry_price"]),
        "active_stop_price": float(t.get("active_stop_price") or t["stop_loss_price"]),
        "fee_chf": float(t.get("fee_chf") or 0.0),
        "current_pnl_chf": round(float(t.get("current_pnl_chf") or 0.0), 2),
        "current_roe_pct": round(float(t.get("current_roe_pct") or 0.0), 2),
        "max_pnl_chf": round(float(t.get("max_pnl_chf") or 0.0), 2),
        "min_pnl_chf": round(float(t.get("min_pnl_chf") or 0.0), 2),
        "final_pnl_chf": round(float(t["final_pnl_chf"]), 2) if t.get("final_pnl_chf") is not None else None,
        "exit_price": float(t["exit_price"]) if t.get("exit_price") is not None else None,
        "tp1_hit_cet": t.get("tp1_hit_cet"),
        "tp1_hit_utc": t.get("tp1_hit_utc"),
        "tp2_hit_cet": t.get("tp2_hit_cet"),
        "tp2_hit_utc": t.get("tp2_hit_utc"),
        "tp3_hit_cet": t.get("tp3_hit_cet"),
        "tp3_hit_utc": t.get("tp3_hit_utc"),
        "stopped_out_cet": t.get("stopped_out_cet"),
        "closed_cet": t.get("closed_cet"),
        "closed_utc": t.get("closed_utc"),
        "approve_count": int(t.get("approve_count") or 0),
    }


def _sync_state_to_trade(t: dict, st: dict):
    for k in (
        "status", "live_price", "active_stop_price", "fee_chf", "current_pnl_chf", "current_roe_pct",
        "max_pnl_chf", "min_pnl_chf", "final_pnl_chf", "exit_price",
        "tp1_hit_cet", "tp1_hit_utc", "tp2_hit_cet", "tp2_hit_utc",
        "tp3_hit_cet", "tp3_hit_utc", "stopped_out_cet", "closed_cet", "closed_utc",
    ):
        t[k] = st[k]


def _gap_stop_fill(stop_px: float, open_px: float, is_long: bool) -> float:
    """Realistic stop execution: if bar opened beyond stop (gap), fill at bar open instead of magic stop price."""
    if is_long:
        return min(stop_px, open_px) if open_px < stop_px else stop_px
    return max(stop_px, open_px) if open_px > stop_px else stop_px


def _apply_trade_tick(
    t: dict,
    st: dict,
    cur_px: float,
    hi_px: float,
    lo_px: float,
    ev_dt: datetime,
    add_note,
    open_px: Optional[float] = None,
    quote_is_fresh_for_time_exit: bool = True,
):
    """Apply one 5m bar or live quote with float tolerance, gap-aware stop fills, and fresh-quote time exits."""
    if st["status"] in CLOSED_STATUSES and st["final_pnl_chf"] is not None:
        return

    cur = _valid_px(cur_px)
    if cur is None:
        return
    op = _valid_px(open_px) or cur
    hi = max(_valid_px(hi_px) or cur, cur, op)
    lo = min(_valid_px(lo_px) or cur, cur, op)

    placed_dt = _parse_iso(t.get("placed_at_utc"))
    if placed_dt and ev_dt < placed_dt:
        return

    ev_iso = ev_dt.isoformat()
    ev_cet = fmt_zurich(ev_dt)
    is_long = t["direction"] == "LONG"
    entry = float(t["entry_price"])
    sl = float(t["stop_loss_price"])
    tp1, tp2, tp3 = float(t["tp1_price"]), float(t["tp2_price"]), float(t["tp3_price"])
    tid = t["trade_id"]
    nm = st["name"]
    be_enabled = bool(t.get("breakeven_stop_enabled", True))

    best_px = hi if is_long else lo
    worst_px = lo if is_long else hi
    max_p, _, _ = _pnl_at(t, best_px)
    min_p, _, _ = _pnl_at(t, worst_px)
    st["max_pnl_chf"] = round(max(st["max_pnl_chf"], max_p), 2)
    st["min_pnl_chf"] = round(min(st["min_pnl_chf"], min_p), 2)

    had_tp1 = bool(st["tp1_hit_cet"])
    had_tp2 = bool(st["tp2_hit_cet"])
    tp1_dt = _parse_iso(st.get("tp1_hit_utc"))
    tp2_dt = _parse_iso(st.get("tp2_hit_utc"))

    # CRITICAL H1 GUARD: NEVER trigger a raised stop against price action from AT OR BEFORE TP1/TP2 was hit!
    can_check_tp2_trail = bool(had_tp2 and be_enabled and (tp2_dt is None or ev_dt > tp2_dt))
    can_check_be_stop = bool(had_tp1 and be_enabled and (tp1_dt is None or ev_dt > tp1_dt))

    def touched_down(level: float) -> bool:
        return lo <= level * (1.0 + PRICE_EPS_REL)

    def touched_up(level: float) -> bool:
        return hi >= level * (1.0 - PRICE_EPS_REL)

    # 1. Check active protective stop BEFORE advancing targets on this bar (conservative worst-case order + gap fill!)
    if can_check_tp2_trail:
        trail_hit = touched_down(tp1) if is_long else touched_up(tp1)
        if trail_hit:
            fill_px = _gap_stop_fill(tp1, op, is_long)
            locked_pnl, locked_roe, fee_chf = _pnl_at(t, fill_px, apply_close_fee=True)
            st["status"] = "TP2_TRAIL_STOP"
            st["live_price"] = round(fill_px, 5)
            st["exit_price"] = round(fill_px, 5)
            st["active_stop_price"] = round(tp1, 5)
            st["fee_chf"] = fee_chf
            st["closed_cet"] = st["closed_cet"] or ev_cet
            st["closed_utc"] = st["closed_utc"] or ev_iso
            st["final_pnl_chf"] = locked_pnl
            st["current_pnl_chf"] = locked_pnl
            st["current_roe_pct"] = locked_roe
            add_note(
                f"ms-{tid}-tp2trail",
                ev_iso,
                st["closed_cet"],
                "milestone",
                f"{nm} booked profit at trailing stop",
                f"{nm} ({tid}) had already reached TP2 and locked in {_fmt_chf(locked_pnl)} at {fill_px:.5g} (after {fee_chf:.2f} CHF modeled fee). Slot & cash are free for the next hunt.",
            )
            return
    elif can_check_be_stop:
        be_hit = touched_down(entry) if is_long else touched_up(entry)
        if be_hit:
            fill_px = _gap_stop_fill(entry, op, is_long)
            final_pnl, final_roe, fee_chf = _pnl_at(t, fill_px, apply_close_fee=True)
            st["status"] = "BREAKEVEN_STOP"
            st["live_price"] = round(fill_px, 5)
            st["exit_price"] = round(fill_px, 5)
            st["active_stop_price"] = round(entry, 5)
            st["fee_chf"] = fee_chf
            st["closed_cet"] = st["closed_cet"] or ev_cet
            st["closed_utc"] = st["closed_utc"] or ev_iso
            st["final_pnl_chf"] = final_pnl
            st["current_pnl_chf"] = final_pnl
            st["current_roe_pct"] = final_roe
            gap_note = f" (gapped to {fill_px:.5g})" if abs(fill_px - entry) > entry * 1e-4 else ""
            add_note(
                f"ms-{tid}-be",
                ev_iso,
                st["closed_cet"],
                "milestone",
                f"{nm} protected at breakeven ({_fmt_chf(final_pnl)})",
                f"{nm} ({tid}) had hit TP1 earlier, so our moved-up breakeven stop closed it at {_fmt_chf(final_pnl)}{gap_note} instead of a full stop-out.",
            )
            return
    elif not had_tp1:
        sl_hit = touched_down(sl) if is_long else touched_up(sl)
        if sl_hit:
            fill_px = _gap_stop_fill(sl, op, is_long)
            final_pnl, final_roe, fee_chf = _pnl_at(t, fill_px, apply_close_fee=True)
            st["status"] = "STOPPED_OUT"
            st["live_price"] = round(fill_px, 5)
            st["exit_price"] = round(fill_px, 5)
            st["fee_chf"] = fee_chf
            st["stopped_out_cet"] = st["stopped_out_cet"] or ev_cet
            st["closed_cet"] = st["closed_cet"] or ev_cet
            st["closed_utc"] = st["closed_utc"] or ev_iso
            st["final_pnl_chf"] = final_pnl
            st["current_pnl_chf"] = final_pnl
            st["current_roe_pct"] = final_roe
            gap_note = f" (gap fill at {fill_px:.5g})" if abs(fill_px - sl) > sl * 1e-4 else ""
            add_note(
                f"ms-{tid}-stop",
                ev_iso,
                st["stopped_out_cet"],
                "milestone",
                f"{nm} hit its safety stop",
                f"{nm} ({tid}) touched its hard stop loss at {_fmt_chf(final_pnl)}{gap_note} so the rest of our account stays safe. Cash freed for the next hunt.",
            )
            return

    # 2. Check upside targets (with float-rounding tolerance!)
    tp1_hit = touched_up(tp1) if is_long else touched_down(tp1)
    tp2_hit = touched_up(tp2) if is_long else touched_down(tp2)
    tp3_hit = touched_up(tp3) if is_long else touched_down(tp3)

    if tp1_hit and not st["tp1_hit_cet"]:
        st["tp1_hit_cet"] = ev_cet
        st["tp1_hit_utc"] = ev_iso
        if be_enabled:
            st["active_stop_price"] = round(entry, 5)
        add_note(
            f"ms-{tid}-tp1",
            ev_iso,
            ev_cet,
            "milestone",
            f"{nm} hit Optional Out (TP1)",
            f"{nm} ({tid}) reached TP1! Safety stop automatically moved up to entry ({entry}) so this winner stays protected.",
        )
    if tp2_hit and not st["tp2_hit_cet"]:
        st["tp2_hit_cet"] = ev_cet
        st["tp2_hit_utc"] = ev_iso
        if be_enabled:
            st["active_stop_price"] = round(tp1, 5)
        add_note(
            f"ms-{tid}-tp2",
            ev_iso,
            ev_cet,
            "milestone",
            f"{nm} hit Good Out (TP2)",
            f"{nm} ({tid}) reached its main profit target (TP2)! Trailing floor moved up to TP1.",
        )
    if tp3_hit:
        st["tp3_hit_cet"] = st["tp3_hit_cet"] or ev_cet
        st["tp3_hit_utc"] = st["tp3_hit_utc"] or ev_iso
        final_pnl, final_roe, fee_chf = _pnl_at(t, tp3, apply_close_fee=True)
        st["status"] = "TP3_CLOSED"
        st["live_price"] = round(tp3, 5)
        st["exit_price"] = round(tp3, 5)
        st["fee_chf"] = fee_chf
        st["closed_cet"] = ev_cet
        st["closed_utc"] = ev_iso
        st["final_pnl_chf"] = final_pnl
        st["current_pnl_chf"] = final_pnl
        st["current_roe_pct"] = final_roe
        add_note(
            f"ms-{tid}-tp3",
            ev_iso,
            ev_cet,
            "milestone",
            f"{nm} hit Best Out (TP3) — Full Win Booked!",
            f"{nm} ({tid}) hit its top target (TP3) and automatically booked {_fmt_chf(final_pnl)} ({final_roe:+.1f}% ROE). Cash & slot are now open for the next round!",
        )
        return

    live_pnl, live_roe, _ = _pnl_at(t, cur, apply_close_fee=False)
    st["live_price"] = round(cur, 5)
    st["current_pnl_chf"] = live_pnl
    st["current_roe_pct"] = live_roe

    # 3. Planned scheduled time exit — ONLY execute on a fresh quote (never close on a stale holiday price!)
    exit_dt = _parse_iso(t.get("planned_exit_time_utc"))
    if exit_dt and ev_dt >= exit_dt and quote_is_fresh_for_time_exit:
        final_pnl, final_roe, fee_chf = _pnl_at(t, cur, apply_close_fee=True)
        st["status"] = "CLOSED_TIME"
        st["exit_price"] = round(cur, 5)
        st["fee_chf"] = fee_chf
        st["closed_cet"] = st["closed_cet"] or ev_cet
        st["closed_utc"] = st["closed_utc"] or ev_iso
        st["final_pnl_chf"] = final_pnl
        st["current_pnl_chf"] = final_pnl
        st["current_roe_pct"] = final_roe
        add_note(
            f"ms-{tid}-time",
            ev_iso,
            st["closed_cet"],
            "milestone",
            f"{nm} closed on schedule",
            f"{nm} ({tid}) reached its planned exit time and finished at {_fmt_chf(final_pnl)}. Cash & slot freed for the next hunt.",
        )
    elif st["tp2_hit_cet"]:
        st["status"] = "TP2_HIT"
    elif st["tp1_hit_cet"]:
        st["status"] = "TP1_HIT"
    else:
        st["status"] = "OPEN"


def _checkpoint_body(states: dict, book: dict) -> str:
    open_s = sorted([s for s in states.values() if s["status"] not in CLOSED_STATUSES], key=lambda x: x["current_pnl_chf"], reverse=True)
    closed_s = [s for s in states.values() if s["status"] in CLOSED_STATUSES]
    open_txt = ", ".join(f"{s['name']} ({_fmt_chf(s['current_pnl_chf'])})" for s in open_s) if open_s else "None open"
    realized = round(sum(float(s["final_pnl_chf"] or 0.0) for s in closed_s), 2)
    free_cash = book["account"]["free_cash_chf"]
    return f"Open ({len(open_s)}/{book.get('max_open_trades', 4)}): {open_txt}. Closed ({len(closed_s)}): {_fmt_chf(realized)} realized. Free cash: {free_cash:,.2f} CHF."


def _trim_notes_preserving_important(notes_by_id: dict) -> list[dict]:
    """Preserve ALL permanent notes (entry, new_trade, milestone, move) forever; only trim old routine checkpoints."""
    all_notes = list(notes_by_id.values())
    permanent = [n for n in all_notes if n.get("kind") != "checkpoint"]
    checkpoints = sorted(
        [n for n in all_notes if n.get("kind") == "checkpoint"],
        key=lambda x: x.get("t_utc", ""),
        reverse=True,
    )[:MAX_ROUTINE_CHECKPOINTS]
    combined = permanent + checkpoints
    combined.sort(key=lambda x: x.get("t_utc", ""), reverse=True)
    return combined


def _append_equity_point(book: dict, dt_utc: datetime, equity_chf: float):
    hist = book.setdefault("equity_history", [])
    bucket_ts = (int(dt_utc.timestamp()) // 300) * 300
    pt = {
        "t_utc": dt_utc.isoformat(),
        "t_cet": fmt_zurich(dt_utc),
        "equity_chf": round(equity_chf, 2),
        "pnl_chf": round(equity_chf - STARTING_CAPITAL_CHF, 2),
    }
    if hist:
        last_dt = _parse_iso(hist[-1].get("t_utc"))
        if last_dt:
            last_bucket = (int(last_dt.timestamp()) // 300) * 300
            if bucket_ts < last_bucket:
                return
            if bucket_ts == last_bucket:
                hist[-1] = pt
                return
    hist.append(pt)
    if len(hist) > 1500:
        head = hist[:1]
        older = hist[1:-900:2]
        recent = hist[-900:]
        book["equity_history"] = head + older + recent


def _replay_and_update_notes(
    book: dict,
    snap: dict,
    raw_bars: Optional[dict],
    prev_journal: dict,
    now_utc: datetime,
) -> tuple[dict, list, float, float, int]:
    trades = book.get("trades") or []
    existing = list(prev_journal.get("timeline_notes") or [])
    by_id = {n["id"]: n for n in existing if isinstance(n, dict) and "id" in n}

    existing_cp_slots = set()
    for n in by_id.values():
        if n.get("kind") == "checkpoint":
            ndt = _parse_iso(n.get("t_utc"))
            if ndt:
                existing_cp_slots.add(utc_half_hour_slot(ndt)[1])

    def add_note(nid: str, t_utc: str, t_cet: str, kind: str, title: str, body: str):
        if nid not in by_id:
            by_id[nid] = {
                "id": nid,
                "t_utc": t_utc,
                "t_cet": t_cet,
                "kind": kind,
                "title": title,
                "body": body,
            }

    add_note(
        "entry-2026-12-17",
        "2026-12-17T01:12:23+00:00",
        "17 Dec 02:12",
        "entry",
        "Round 1: 4 virtual trades placed (5,000.00 CHF)",
        "Placed Brent Crude Oil (5x), USD / CHF (10x), USD / JPY (8x), and Natural Gas (3x). Worst-case loss if all stops hit was capped at -623.98 CHF.",
    )
    # Record repaired Dec 22 13:10 UTC Brent T04 TP2 touch milestone if present on trade_book
    for t in trades:
        if t.get("trade_id") == "T04" and t.get("tp2_hit_utc"):
            add_note(
                "ms-T04-tp2",
                t["tp2_hit_utc"],
                t.get("tp2_hit_cet") or "22 Dec 14:10",
                "milestone",
                "Brent Crude Oil hit Good Out (TP2)",
                "Brent Crude Oil (T04) reached its main profit target (TP2 = 92.02; high 92.02). Trailing floor moved up to TP1 (88.27, locking +304.84 CHF).",
            )

    placed_dt = _parse_iso("2026-12-17T01:12:23+00:00") or now_utc
    last_upd_dt = _parse_iso(prev_journal.get("updated_utc")) or placed_dt
    global_prev_bar_ts = int(prev_journal.get("last_processed_bar_ts") or int(last_upd_dt.timestamp()))
    now_ts = int(now_utc.timestamp())

    bars_by_sym = {}
    for t in trades:
        sym = t["ticker"]
        if sym not in bars_by_sym:
            b_list = sorted((raw_bars or {}).get(sym) or [], key=lambda x: x["ts"])
            bars_by_sym[sym] = b_list

    states = {t["trade_id"]: _trade_to_state(t) for t in trades}
    peak_noted = float(prev_journal.get("peak_noted_chf") or STARTING_CAPITAL_CHF)
    low_noted = float(prev_journal.get("low_noted_chf") or STARTING_CAPITAL_CHF)

    def current_equity() -> float:
        return round(STARTING_CAPITAL_CHF + sum(
            float(s["final_pnl_chf"]) if (s["status"] in CLOSED_STATUSES and s["final_pnl_chf"] is not None)
            else float(s["current_pnl_chf"])
            for s in states.values()
        ), 2)

    def check_big_move(eq: float, ev_dt: datetime):
        nonlocal peak_noted, low_noted
        ev_iso = ev_dt.isoformat()
        ev_cet = fmt_zurich(ev_dt)
        if eq - peak_noted >= 25.0:
            peak_noted = round(eq, 2)
            add_note(
                f"move-hi-{ev_dt.strftime('%Y%m%d%H%M')}",
                ev_iso,
                ev_cet,
                "move",
                f"New high: {eq:,.2f} CHF",
                f"Account climbed to {eq:,.2f} CHF ({_fmt_chf(eq - STARTING_CAPITAL_CHF)} since start).",
            )
        elif low_noted - eq >= 25.0:
            low_noted = round(eq, 2)
            add_note(
                f"move-lo-{ev_dt.strftime('%Y%m%d%H%M')}",
                ev_iso,
                ev_cet,
                "move",
                f"New pullback: {eq:,.2f} CHF",
                f"Account dipped to {eq:,.2f} CHF ({_fmt_chf(eq - STARTING_CAPITAL_CHF)} vs start). All hard stops stay active.",
            )

    # Per-trade bar indexing so delayed commodity feeds NEVER get skipped by faster FX ticks!
    # Re-reads the last potentially forming bar (>= last_bar_ts), always strictly >= placed_ts!
    bar_events = {}  # ev_ts -> list of (trade, bar)
    max_bar_ts = global_prev_bar_ts
    latest_bar_ts_by_sym = {}

    for t in trades:
        tid = t["trade_id"]
        if states[tid]["status"] in CLOSED_STATUSES:
            continue
        sym = t["ticker"]
        p_dt = _parse_iso(t.get("placed_at_utc"))
        placed_ts = int(p_dt.timestamp()) if p_dt else 0
        trade_last_ts = (int(t.get("last_bar_ts") or global_prev_bar_ts) // 300) * 300
        # Process bars strictly after placed_ts and >= trade_last_ts (re-reads last forming bar safely)
        for b in bars_by_sym.get(sym, []):
            bts = int(b["ts"])
            if bts > latest_bar_ts_by_sym.get(sym, 0):
                latest_bar_ts_by_sym[sym] = bts
            if bts >= placed_ts and bts >= trade_last_ts and bts <= now_ts:
                bar_events.setdefault(bts, []).append((t, b))
                if bts > max_bar_ts:
                    max_bar_ts = bts

    last_slot_dt, _ = utc_half_hour_slot(last_upd_dt)
    cur_slot_dt, cur_slot_key = utc_half_hour_slot(now_utc)
    missed_slots = {}
    scan_dt = last_slot_dt + timedelta(minutes=30)
    capped_start = cur_slot_dt - timedelta(hours=24)
    if scan_dt < capped_start:
        scan_dt = capped_start
    while scan_dt < cur_slot_dt:
        _, skey = utc_half_hour_slot(scan_dt)
        if skey not in existing_cp_slots:
            missed_slots[int(scan_dt.timestamp())] = (scan_dt, skey)
        scan_dt += timedelta(minutes=30)

    all_ts = sorted(set(bar_events.keys()) | set(missed_slots.keys()))
    for ev_ts in all_ts:
        ev_dt = datetime.fromtimestamp(ev_ts, tz=timezone.utc)
        ev_items = bar_events.get(ev_ts) or []

        for t, b in ev_items:
            st = states[t["trade_id"]]
            if st["status"] in CLOSED_STATUSES:
                continue
            _apply_trade_tick(
                t, st,
                cur_px=b["close"], hi_px=b["high"], lo_px=b["low"], open_px=b.get("open", b["close"]),
                ev_dt=ev_dt, add_note=add_note,
                quote_is_fresh_for_time_exit=True,
            )
            t["last_bar_ts"] = max(int(t.get("last_bar_ts") or 0), int(b["ts"]))

        ev_eq = current_equity()
        if ev_items:
            check_big_move(ev_eq, ev_dt)
            _append_equity_point(book, ev_dt, ev_eq)

        if ev_ts in missed_slots:
            for t in trades:
                _sync_state_to_trade(t, states[t["trade_id"]])
            recompute_account_summary(book, ev_dt)
            slot_dt, skey = missed_slots[ev_ts]
            add_note(
                f"cp-{skey}",
                slot_dt.isoformat(),
                fmt_zurich(slot_dt),
                "checkpoint",
                f"Check-in: {ev_eq:,.2f} CHF ({_fmt_chf(ev_eq - STARTING_CAPITAL_CHF)})",
                _checkpoint_body(states, book),
            )
            existing_cp_slots.add(skey)

    # Apply live prices at now_utc (with freshness check for scheduled time exits!)
    prices = snap.get("prices") or {}
    quote_times = snap.get("quote_timestamps") or {}
    for t in trades:
        st = states[t["trade_id"]]
        if st["status"] in CLOSED_STATUSES:
            continue
        sym = t["ticker"]
        cur_px = _valid_px(prices.get(sym)) or st["live_price"]
        q_ts = max(int(quote_times.get(sym) or 0), int(latest_bar_ts_by_sym.get(sym) or 0))
        quote_fresh = bool(q_ts > 0 and (now_ts - q_ts) <= TIME_EXIT_FRESHNESS_SEC)
        _apply_trade_tick(
            t, st,
            cur_px=cur_px, hi_px=cur_px, lo_px=cur_px, open_px=cur_px,
            ev_dt=now_utc, add_note=add_note,
            quote_is_fresh_for_time_exit=quote_fresh,
        )

    for t in trades:
        _sync_state_to_trade(t, states[t["trade_id"]])
    recompute_account_summary(book, now_utc)

    live_equity = book["account"]["total_equity_chf"]
    _append_equity_point(book, now_utc, live_equity)
    check_big_move(live_equity, now_utc)

    now_cet = fmt_zurich(now_utc)
    if cur_slot_key not in existing_cp_slots:
        add_note(
            f"cp-{cur_slot_key}",
            now_utc.isoformat(),
            now_cet,
            "checkpoint",
            f"Check-in: {live_equity:,.2f} CHF ({_fmt_chf(live_equity - STARTING_CAPITAL_CHF)})",
            _checkpoint_body(states, book),
        )
        existing_cp_slots.add(cur_slot_key)

    notes = _trim_notes_preserving_important(by_id)
    return states, notes, peak_noted, low_noted, max_bar_ts


def _build_scorecard(book: dict, portfolio: dict, states: dict, snap: dict, agent_names: dict) -> dict:
    prices = snap.get("prices") or {}
    trades = book.get("trades") or []
    active_calls = []

    for t in trades:
        tid = t["trade_id"]
        st = states[tid]
        yes_names = [v["name"].replace("Dr. ", "").split(" ")[0] for v in (t.get("council_votes") or []) if v.get("vote") == "APPROVE"]
        no_names = [v["name"].replace("Dr. ", "").split(" ")[0] for v in (t.get("council_votes") or []) if v.get("vote") != "APPROVE"]
        is_open = st["status"] not in CLOSED_STATUSES

        if st["status"] in STATUS_LABELS:
            s_lbl = STATUS_LABELS[st["status"]]
        elif st["current_pnl_chf"] >= 0:
            s_lbl = "Winning"
        else:
            s_lbl = "Behind"

        if not no_names:
            note = f"All 5 Councilors approved ({t.get('round_label', 'Round 1')}) — currently {_fmt_chf(st['current_pnl_chf'])}."
        elif st["current_pnl_chf"] < 0:
            note = f"{', '.join(no_names)} voted NO to warn us — result is {_fmt_chf(st['current_pnl_chf'])}, so that caution helped."
        else:
            note = f"{', '.join(yes_names)} voted YES ({len(yes_names)}/5) — result is {_fmt_chf(st['current_pnl_chf'])}; {', '.join(no_names)} stayed cautious."

        active_calls.append({
            "trade_id": tid,
            "round_id": t.get("round_id", 1),
            "round_label": t.get("round_label", "Round 1"),
            "is_open": is_open,
            "name": st["name"],
            "ticker": st["ticker"],
            "direction": st["direction"],
            "pnl_chf": st["current_pnl_chf"],
            "roe_pct": st["current_roe_pct"],
            "status": st["status"],
            "status_label": s_lbl,
            "approve_count": t.get("approve_count", 0),
            "pitched_by": [a["name"] for a in (t.get("supporting_agents") or [])],
            "yes_councilors": yes_names,
            "no_councilors": no_names,
            "summary": note,
        })

    rejected_check = []
    seen_rej = set()
    all_rej = list(book.get("recent_rejected") or []) + list(portfolio.get("rejected_graveyard") or [])
    for r in all_rej:
        sym = r.get("ticker")
        ref = _valid_px(r.get("entry_price_at_review"))
        live_px = _valid_px(prices.get(sym))
        key = (sym, r.get("direction"), round(ref or 0, 3))
        if not sym or not ref or not live_px or key in seen_rej:
            continue
        seen_rej.add(key)
        sign = 1.0 if r.get("direction") == "LONG" else -1.0
        pct = ((live_px - ref) / ref) * 100.0 * sign
        if pct <= -0.35:
            verdict = "Good Skip (saved loss)"
        elif pct >= 0.35:
            verdict = "Missed Gain"
        else:
            verdict = "Flat"
        pitched = [agent_names.get(aid, aid) for aid in (r.get("supporting_agent_ids") or [])]
        rejected_check.append({
            "trade_id": r.get("trade_id") or r.get("scan_slot") or sym,
            "name": _friendly(sym, r.get("name") or r.get("title") or sym),
            "ticker": sym,
            "direction": r.get("direction"),
            "ref_price": round(ref, 5),
            "live_price": round(live_px, 5),
            "pct_move": round(pct, 2),
            "verdict": verdict,
            "approve_count": r.get("approve_count", 0),
            "pitched_by": pitched,
        })

    council_score = []
    for stmt in portfolio.get("council_opening_statements") or []:
        cid = stmt["council_id"]
        yes_tids, yes_green, yes_red, no_helpful = [], 0, 0, 0
        for t in trades:
            v = next((x for x in (t.get("council_votes") or []) if x.get("council_id") == cid), None)
            if not v:
                continue
            pnl = states[t["trade_id"]]["current_pnl_chf"]
            if v.get("vote") == "APPROVE":
                yes_tids.append(t["trade_id"])
                if pnl > 0:
                    yes_green += 1
                elif pnl < 0:
                    yes_red += 1
            elif pnl < 0:
                no_helpful += 1
        council_score.append({
            "council_id": cid,
            "name": stmt["name"],
            "active_yes": yes_tids,
            "active_yes_green": yes_green,
            "active_yes_red": yes_red,
            "helpful_skips": no_helpful,
        })

    # Balanced skip scoreboard: show BOTH up to 12 biggest good skips AND up to 12 biggest missed gains honestly!
    good_side = sorted([r for r in rejected_check if r["pct_move"] < 0], key=lambda x: x["pct_move"])[:12]
    missed_side = sorted([r for r in rejected_check if r["pct_move"] >= 0], key=lambda x: x["pct_move"], reverse=True)[:12]
    balanced_rej = sorted(good_side + missed_side, key=lambda x: x["pct_move"])

    active_calls.sort(key=lambda x: (0 if x["is_open"] else 1, -x["pnl_chf"]))
    return {
        "active_calls": active_calls,
        "rejected_check": balanced_rej,
        "council_score": council_score,
    }


def _distill_lessons(book: dict, states: dict, scorecard: dict) -> dict:
    acct = book["account"]
    live_equity = acct["total_equity_chf"]
    ordered = sorted(states.values(), key=lambda x: x["current_pnl_chf"], reverse=True)
    unan = [s for s in ordered if s["approve_count"] == 5]
    split = [s for s in ordered if s["approve_count"] < 5]
    unan_pnl = round(sum(s["current_pnl_chf"] for s in unan), 2)
    split_pnl = round(sum(s["current_pnl_chf"] for s in split), 2)

    rej = scorecard["rejected_check"]
    good_skips = [r for r in rej if r["verdict"] == "Good Skip (saved loss)"]
    missed = [r for r in rej if r["verdict"] == "Missed Gain"]
    be_saves = sum(1 for s in ordered if s["status"] in ("BREAKEVEN_STOP", "TP2_TRAIL_STOP"))
    tp3_wins = sum(1 for s in ordered if s["status"] == "TP3_CLOSED")
    stops = sum(1 for s in ordered if s["status"] == "STOPPED_OUT")

    what_works = [
        f"5/5 unanimous trades ({len(unan)}) are making {_fmt_chf(unan_pnl)}, vs {_fmt_chf(split_pnl)} on split-vote trades ({len(split)}) — auto-sizer puts bigger weight on 5/5 picks."
    ]
    winners = [s for s in ordered if s["current_pnl_chf"] > 0]
    if winners:
        top = winners[0]
        what_works.append(
            f"{top['name']} ({top['trade_id']}) is our #1 winner at {_fmt_chf(top['current_pnl_chf'])} (+{top['current_roe_pct']}%)."
        )
    if good_skips:
        what_works.append(
            f"Council vetoes saved losses: skipping {', '.join(r['name'] for r in good_skips[:3])} avoided moves down to {min(r['pct_move'] for r in good_skips):.1f}%."
        )
    elif be_saves or tp3_wins:
        what_works.append(f"Auto exit rules locked {tp3_wins} full TP3 win(s) and protected {be_saves} winner(s) with trailing/breakeven stops.")

    watch_out = []
    losers = [s for s in ordered if s["current_pnl_chf"] < 0]
    if losers:
        worst = losers[-1]
        watch_out.append(
            f"{worst['name']} ({worst['trade_id']}) is our weakest trade ({_fmt_chf(worst['current_pnl_chf'])}). Stopped-out tickers enter a 48h cooldown automatically."
        )
    else:
        watch_out.append("Zero losing trades right now — breakeven stops stay active after TP1 to protect gains.")
    if missed:
        top_m = max(missed, key=lambda r: r["pct_move"])
        watch_out.append(
            f"Skipped {len(missed)} idea(s) that went up anyway (biggest: {top_m['name']} +{top_m['pct_move']:.1f}%). Still better than chasing weak setups."
        )
    else:
        watch_out.append(f"Account is at {live_equity:,.2f} CHF with {stops} stop(s) across {len(ordered)} total trades.")

    rules_active = [
        f"ACTIVE RULE — Conviction sizing: 5/5 unanimous picks get 100% slot budget, 4/5 get 80%, 3/5 get 65% (live: {_fmt_chf(unan_pnl)} vs {_fmt_chf(split_pnl)}).",
        "ACTIVE RULE — Gap-aware stops & breakeven protection: once any trade hits Optional Out (TP1), its stop moves to entry; stops fill realistically on gaps plus modeled paper fees.",
        f"ACTIVE RULE — Continuous hunting: scans {len(ASSET_UNIVERSE)} liquid assets every 3h (Mon–Fri 07:00–22:00 Zurich), requires active live exchange sessions, enforces 48h stop-out cooldown & holiday/weekend guards.",
    ]

    return {
        "what_works": what_works,
        "watch_out": watch_out,
        "rules_for_next_week": rules_active,
    }


def persist_trade_journal(journal: dict, root: Path = ROOT):
    json_txt = json.dumps(journal, indent=2)
    js_txt = "window.TRADE_JOURNAL = " + json.dumps(journal) + ";\n"
    for rel in ["data/trade_journal.json", "dashboard/trade_journal.json", "docs/trade_journal.json"]:
        p = root / rel
        if p.parent.exists():
            atomic_write_text(p, json_txt)
    for rel in ["dashboard/trade_journal.js", "docs/trade_journal.js"]:
        p = root / rel
        if p.parent.exists():
            atomic_write_text(p, js_txt)


def record_hunt_in_journal(
    journal: dict,
    book: dict,
    snap: dict,
    hunt_result: dict,
    now_utc: Optional[datetime] = None,
) -> dict:
    """Lightweight post-hunt journal update: adds new_trade note & updates scorecard WITHOUT replaying bars twice!"""
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    portfolio = _load_json(ROOT / "data" / "final_portfolio.json", {})
    roster = _load_json(ROOT / "roster" / "agents.json", [])
    agent_names = {a["id"]: a["name"] for a in roster if isinstance(a, dict) and "id" in a}

    recompute_account_summary(book, now)
    states = {t["trade_id"]: _trade_to_state(t) for t in (book.get("trades") or [])}

    by_id = {n["id"]: n for n in (journal.get("timeline_notes") or []) if isinstance(n, dict) and "id" in n}
    opened = (hunt_result or {}).get("opened") or []
    if opened:
        r_id = opened[0].get("round_id", book.get("round_counter", 2))
        now_iso = now.isoformat()
        now_cet = fmt_zurich(now)
        parts = [
            f"{t['name']} ({t['direction']} {t['leverage']}x, {t['allocation_chf']:.0f} CHF, Council {t['approve_count']}/5)"
            for t in opened
        ]
        nid = f"round-open-{r_id}-{opened[0]['trade_id']}"
        by_id[nid] = {
            "id": nid,
            "t_utc": now_iso,
            "t_cet": now_cet,
            "kind": "new_trade",
            "title": f"Round {r_id}: Opened {len(opened)} new trade(s)",
            "body": "Continuous hunt approved: " + "; ".join(parts) + ". Auto breakeven stops enabled after TP1.",
        }

    scorecard = _build_scorecard(book, portfolio, states, snap, agent_names)
    lessons = _distill_lessons(book, states, scorecard)
    live_equity = book["account"]["total_equity_chf"]

    journal["round_counter"] = book.get("round_counter", 1)
    journal["live_equity_chf"] = live_equity
    journal["live_pnl_chf"] = round(live_equity - STARTING_CAPITAL_CHF, 2)
    journal["realized_pnl_chf"] = book["account"]["realized_pnl_chf"]
    journal["unrealized_pnl_chf"] = book["account"]["unrealized_pnl_chf"]
    journal["free_cash_chf"] = book["account"]["free_cash_chf"]
    journal["trade_states"] = states
    journal["scorecard"] = scorecard
    journal["next_week_lessons"] = lessons
    journal["timeline_notes"] = _trim_notes_preserving_important(by_id)
    return journal


def update_trade_journal(
    snap: dict,
    raw_bars: Optional[dict] = None,
    persist: bool = True,
    now_utc: Optional[datetime] = None,
    book: Optional[dict] = None,
    prev_journal_override: Optional[dict] = None,
) -> dict:
    """Update running diary notes, per-trade 5m backfilled events, scorecard, and active lessons (single replay!)."""
    portfolio = _load_json(ROOT / "data" / "final_portfolio.json", {})
    roster = _load_json(ROOT / "roster" / "agents.json", [])
    agent_names = {a["id"]: a["name"] for a in roster if isinstance(a, dict) and "id" in a}
    prev_journal = prev_journal_override if prev_journal_override is not None else _load_json(ROOT / "data" / "trade_journal.json", {})

    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if book is None:
        book = ensure_trade_book(now_utc=now)

    now_cet = fmt_zurich(now)
    cur_slot_dt, cur_slot_key = utc_half_hour_slot(now)

    states, notes, peak_noted, low_noted, max_bar_ts = _replay_and_update_notes(
        book, snap, raw_bars, prev_journal, now
    )
    live_equity = book["account"]["total_equity_chf"]
    scorecard = _build_scorecard(book, portfolio, states, snap, agent_names)
    lessons = _distill_lessons(book, states, scorecard)

    journal = {
        "updated_utc": now.isoformat(),
        "updated_cet": now_cet,
        "current_slot_utc": cur_slot_dt.isoformat(),
        "last_checkpoint_slot": cur_slot_key,
        "last_processed_bar_ts": max_bar_ts,
        "round_counter": book.get("round_counter", 1),
        "live_equity_chf": live_equity,
        "live_pnl_chf": round(live_equity - STARTING_CAPITAL_CHF, 2),
        "realized_pnl_chf": book["account"]["realized_pnl_chf"],
        "unrealized_pnl_chf": book["account"]["unrealized_pnl_chf"],
        "free_cash_chf": book["account"]["free_cash_chf"],
        "peak_noted_chf": peak_noted,
        "low_noted_chf": low_noted,
        "trade_states": states,
        "next_week_lessons": lessons,
        "scorecard": scorecard,
        "timeline_notes": notes,
    }

    if persist:
        persist_trade_journal(journal, ROOT)
    return journal
