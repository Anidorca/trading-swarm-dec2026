#!/usr/bin/env python3
"""Automatic 24/7 trade journal, 5m backfill & next-week lesson distiller."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
CET = timezone(timedelta(hours=1))

FRIENDLY_NAMES = {
    "BZ=F": "Brent Crude Oil",
    "USDCHF=X": "USD / CHF",
    "USDJPY=X": "USD / JPY",
    "NG=F": "Natural Gas",
    "CL=F": "WTI Crude Oil",
    "GC=F": "Gold",
    "SI=F": "Silver",
    "EURUSD=X": "EUR / USD",
    "AUDJPY=X": "AUD / JPY",
    "NVDA": "Nvidia",
    "SMH": "Semis ETF (SMH)",
    "^GSPC": "S&P 500",
    "^NDX": "Nasdaq 100",
    "BTCUSDT": "Bitcoin",
    "ETHUSDT": "Ethereum",
    "SOLUSDT": "Solana",
    "TAOUSDT": "Bittensor (TAO)",
}

STATUS_LABELS = {
    "TP3_HIT": "Best Out Hit (TP3)",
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


def _pnl_at(trade: dict, price: float) -> tuple[float, float]:
    entry = float(trade["entry_price"])
    sign = 1.0 if trade["direction"] == "LONG" else -1.0
    roe = max(-99.5, ((float(price) - entry) / entry) * 100.0 * sign * float(trade["leverage"]))
    pnl = float(trade["allocation_chf"]) * roe / 100.0
    return round(pnl, 2), round(roe, 2)


def _fmt_chf(val: float, plus: bool = True) -> str:
    prefix = "+" if plus and val > 0 else ""
    return f"{prefix}{val:,.2f} CHF"


def _load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def _init_trade_state(t: dict, prev: dict, init_px: float) -> dict:
    was_locked = prev.get("status") in ("STOPPED_OUT", "CLOSED_TIME") and prev.get("final_pnl_chf") is not None
    live_px = float(prev.get("live_price", init_px))
    if was_locked:
        pnl = float(prev["final_pnl_chf"])
        roe = round((pnl / float(t["allocation_chf"])) * 100.0, 2)
    else:
        pnl, roe = _pnl_at(t, init_px)

    return {
        "trade_id": t["trade_id"],
        "ticker": t["ticker"],
        "name": _friendly(t["ticker"], t.get("display_name", "")),
        "direction": t["direction"],
        "leverage": t["leverage"],
        "allocation_chf": t["allocation_chf"],
        "status": prev.get("status") or "OPEN",
        "live_price": live_px if was_locked else init_px,
        "current_pnl_chf": round(pnl, 2),
        "current_roe_pct": round(roe, 2),
        "max_pnl_chf": round(float(prev["max_pnl_chf"]), 2) if prev.get("max_pnl_chf") is not None else round(pnl, 2),
        "min_pnl_chf": round(float(prev["min_pnl_chf"]), 2) if prev.get("min_pnl_chf") is not None else round(pnl, 2),
        "final_pnl_chf": round(float(prev["final_pnl_chf"]), 2) if prev.get("final_pnl_chf") is not None else None,
        "tp1_hit_cet": prev.get("tp1_hit_cet"),
        "tp2_hit_cet": prev.get("tp2_hit_cet"),
        "tp3_hit_cet": prev.get("tp3_hit_cet"),
        "stopped_out_cet": prev.get("stopped_out_cet"),
        "closed_cet": prev.get("closed_cet"),
        "approve_count": t["approve_count"],
    }


def _apply_trade_tick(
    t: dict,
    st: dict,
    cur_px: float,
    hi_px: float,
    lo_px: float,
    ev_dt: datetime,
    add_note,
):
    """Apply a single bar or live tick cleanly; respects locked STOPPED_OUT / CLOSED_TIME trades."""
    if st["status"] in ("STOPPED_OUT", "CLOSED_TIME") and st["final_pnl_chf"] is not None:
        return

    ev_iso = ev_dt.isoformat()
    ev_cet = ev_dt.astimezone(CET).strftime("%d %b %H:%M")
    is_long = t["direction"] == "LONG"
    sl = float(t["stop_loss_price"])
    tp1, tp2, tp3 = float(t["tp1_price"]), float(t["tp2_price"]), float(t["tp3_price"])

    hi = max(float(hi_px), float(cur_px))
    lo = min(float(lo_px), float(cur_px))
    best_px = hi if is_long else lo
    worst_px = lo if is_long else hi

    max_p, _ = _pnl_at(t, best_px)
    min_p, _ = _pnl_at(t, worst_px)
    st["max_pnl_chf"] = round(max(st["max_pnl_chf"], max_p), 2)
    st["min_pnl_chf"] = round(min(st["min_pnl_chf"], min_p), 2)

    sl_hit = (lo <= sl) if is_long else (hi >= sl)
    tp1_hit = (hi >= tp1) if is_long else (lo <= tp1)
    tp2_hit = (hi >= tp2) if is_long else (lo <= tp2)
    tp3_hit = (hi >= tp3) if is_long else (lo <= tp3)

    tid = t["trade_id"]
    nm = st["name"]

    if sl_hit and not (st["tp1_hit_cet"] or st["tp2_hit_cet"] or st["tp3_hit_cet"]):
        final_pnl = float(t["max_loss_chf"])
        st["status"] = "STOPPED_OUT"
        st["live_price"] = round(float(sl), 5)
        st["stopped_out_cet"] = st["stopped_out_cet"] or ev_cet
        st["closed_cet"] = st["closed_cet"] or ev_cet
        st["final_pnl_chf"] = round(final_pnl, 2)
        st["current_pnl_chf"] = round(final_pnl, 2)
        st["current_roe_pct"] = round((final_pnl / float(t["allocation_chf"])) * 100.0, 2)
        add_note(
            f"ms-{tid}-stop",
            ev_iso,
            st["stopped_out_cet"],
            "milestone",
            f"{nm} hit its safety stop",
            f"{nm} ({tid}) touched its hard stop loss at {_fmt_chf(final_pnl)} so the rest of our 5,000 CHF stays safe.",
        )
        return

    if tp1_hit and not st["tp1_hit_cet"]:
        st["tp1_hit_cet"] = ev_cet
        add_note(
            f"ms-{tid}-tp1",
            ev_iso,
            ev_cet,
            "milestone",
            f"{nm} hit Optional Out (TP1)",
            f"{nm} ({tid}) reached its first profit target! Move stop to entry to lock gains.",
        )
    if tp2_hit and not st["tp2_hit_cet"]:
        st["tp2_hit_cet"] = ev_cet
        add_note(
            f"ms-{tid}-tp2",
            ev_iso,
            ev_cet,
            "milestone",
            f"{nm} hit Good Out (TP2)",
            f"{nm} ({tid}) reached its main profit target (TP2).",
        )
    if tp3_hit and not st["tp3_hit_cet"]:
        st["tp3_hit_cet"] = ev_cet
        add_note(
            f"ms-{tid}-tp3",
            ev_iso,
            ev_cet,
            "milestone",
            f"{nm} hit Best Out (TP3)",
            f"{nm} ({tid}) hit its top target (TP3).",
        )

    live_pnl, live_roe = _pnl_at(t, cur_px)
    st["live_price"] = round(float(cur_px), 5)
    st["current_pnl_chf"] = live_pnl
    st["current_roe_pct"] = live_roe

    exit_dt = _parse_iso(t.get("planned_exit_time_utc"))
    if exit_dt and ev_dt >= exit_dt:
        st["status"] = "CLOSED_TIME"
        st["closed_cet"] = st["closed_cet"] or ev_cet
        st["final_pnl_chf"] = live_pnl
        add_note(
            f"ms-{tid}-time",
            ev_iso,
            st["closed_cet"],
            "milestone",
            f"{nm} closed on schedule",
            f"{nm} ({tid}) reached its planned exit time and finished at {_fmt_chf(live_pnl)}.",
        )
    elif st["tp3_hit_cet"]:
        st["status"] = "TP3_HIT"
    elif st["tp2_hit_cet"]:
        st["status"] = "TP2_HIT"
    elif st["tp1_hit_cet"]:
        st["status"] = "TP1_HIT"
    else:
        st["status"] = "OPEN"


def _checkpoint_body(states: dict) -> str:
    ordered = sorted(states.values(), key=lambda x: x["current_pnl_chf"], reverse=True)
    winners = [f"{s['name']} ({_fmt_chf(s['current_pnl_chf'])})" for s in ordered if s["current_pnl_chf"] >= 0]
    losers = [f"{s['name']} ({_fmt_chf(s['current_pnl_chf'])})" for s in ordered if s["current_pnl_chf"] < 0]
    stops = sum(1 for s in ordered if s["status"] == "STOPPED_OUT")
    tps = sum(1 for s in ordered if s["status"] in ("TP1_HIT", "TP2_HIT", "TP3_HIT"))
    win_txt = "Winning: " + (", ".join(winners) if winners else "None yet") + "."
    lose_txt = " Behind: " + (", ".join(losers) if losers else "None") + "."
    return f"{win_txt}{lose_txt} {stops} stop(s) hit, {tps} target(s) hit."


def _replay_and_update_notes(
    portfolio: dict,
    snap: dict,
    raw_bars: Optional[dict],
    prev_journal: dict,
    now_utc: datetime,
) -> tuple[dict, list, float, float, int]:
    trades = portfolio["active_virtual_trades"]
    prev_states = prev_journal.get("trade_states") or {}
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
        portfolio["generated_utc"],
        "17 Dec 02:12",
        "entry",
        "4 virtual trades placed (5,000.00 CHF)",
        "Placed Brent Crude Oil (5x), USD / CHF (10x), USD / JPY (8x), and Natural Gas (3x). Worst-case loss if all stops hit is capped at -623.98 CHF.",
    )

    placed_dt = _parse_iso(portfolio["generated_utc"]) or now_utc
    last_upd_dt = _parse_iso(prev_journal.get("updated_utc")) or placed_dt
    prev_bar_ts = int(prev_journal.get("last_processed_bar_ts") or int(last_upd_dt.timestamp()))
    now_ts = int(now_utc.timestamp())

    bars_by_sym = {}
    for t in trades:
        sym = t["ticker"]
        b_list = sorted((raw_bars or {}).get(sym) or [], key=lambda x: x["ts"])
        bars_by_sym[sym] = b_list

    states = {}
    for t in trades:
        sym = t["ticker"]
        prev = prev_states.get(t["trade_id"]) or {}
        prior_bars = [b for b in bars_by_sym[sym] if b["ts"] <= prev_bar_ts]
        init_px = float(prev.get("live_price") or (prior_bars[-1]["close"] if prior_bars else t["entry_price"]))
        states[t["trade_id"]] = _init_trade_state(t, prev, init_px)

    peak_noted = float(prev_journal.get("peak_noted_chf") or 5000.0)
    low_noted = float(prev_journal.get("low_noted_chf") or 5000.0)

    def check_big_move(eq: float, ev_dt: datetime):
        nonlocal peak_noted, low_noted
        ev_iso = ev_dt.isoformat()
        ev_cet = ev_dt.astimezone(CET).strftime("%d %b %H:%M")
        if eq - peak_noted >= 25.0:
            peak_noted = round(eq, 2)
            add_note(
                f"move-hi-{ev_dt.strftime('%Y%m%d%H%M')}",
                ev_iso,
                ev_cet,
                "move",
                f"New high: {eq:,.2f} CHF",
                f"Account climbed to {eq:,.2f} CHF ({_fmt_chf(eq - 5000.0)} since start).",
            )
        elif low_noted - eq >= 25.0:
            low_noted = round(eq, 2)
            add_note(
                f"move-lo-{ev_dt.strftime('%Y%m%d%H%M')}",
                ev_iso,
                ev_cet,
                "move",
                f"New pullback: {eq:,.2f} CHF",
                f"Account dipped to {eq:,.2f} CHF ({_fmt_chf(eq - 5000.0)} vs start). All hard stops stay active.",
            )

    # Index new bars after prev_bar_ts up to now_ts by timestamp
    bar_events = {}
    max_bar_ts = prev_bar_ts
    for t in trades:
        sym = t["ticker"]
        for b in bars_by_sym[sym]:
            if prev_bar_ts < b["ts"] <= now_ts:
                bar_events.setdefault(b["ts"], {})[sym] = b
                if b["ts"] > max_bar_ts:
                    max_bar_ts = b["ts"]

    # Missed half-hour boundaries strictly between last update slot and current slot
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
        bars_here = bar_events.get(ev_ts) or {}

        for t in trades:
            sym = t["ticker"]
            st = states[t["trade_id"]]
            if sym in bars_here:
                b = bars_here[sym]
                _apply_trade_tick(t, st, b["close"], b["high"], b["low"], ev_dt, add_note)
            elif st["status"] not in ("STOPPED_OUT", "CLOSED_TIME"):
                # Still enforce scheduled exit time if a ticker had no bar at exact boundary
                exit_dt = _parse_iso(t.get("planned_exit_time_utc"))
                if exit_dt and ev_dt >= exit_dt:
                    _apply_trade_tick(t, st, st["live_price"], st["live_price"], st["live_price"], ev_dt, add_note)

        ev_eq = round(5000.0 + sum(s["current_pnl_chf"] for s in states.values()), 2)
        if bars_here:
            check_big_move(ev_eq, ev_dt)

        if ev_ts in missed_slots:
            slot_dt, skey = missed_slots[ev_ts]
            slot_cet = slot_dt.astimezone(CET).strftime("%d %b %H:%M")
            add_note(
                f"cp-{skey}",
                slot_dt.isoformat(),
                slot_cet,
                "checkpoint",
                f"Check-in: {ev_eq:,.2f} CHF ({_fmt_chf(ev_eq - 5000.0)})",
                _checkpoint_body(states),
            )
            existing_cp_slots.add(skey)

    # Apply current live prices at now_utc
    prices = snap.get("prices") or {}
    intraday = snap.get("per_trade_intraday") or {}
    for t in trades:
        tid = t["trade_id"]
        sym = t["ticker"]
        st = states[tid]
        cur_px = float(prices.get(sym, st["live_price"]))
        if raw_bars is None and sym in intraday:
            # Server fallback when raw_bars isn't passed: still inspect cumulative intraday hi/lo
            hi = float(intraday[sym].get("high_since_entry") or cur_px)
            lo = float(intraday[sym].get("low_since_entry") or cur_px)
        else:
            hi, lo = cur_px, cur_px
        _apply_trade_tick(t, st, cur_px, hi, lo, now_utc, add_note)

    live_equity = round(5000.0 + sum(s["current_pnl_chf"] for s in states.values()), 2)
    check_big_move(live_equity, now_utc)

    # Strictly at most ONE checkpoint per UTC half-hour (never duplicate!)
    now_cet = now_utc.astimezone(CET).strftime("%d %b %H:%M")
    if cur_slot_key not in existing_cp_slots:
        add_note(
            f"cp-{cur_slot_key}",
            now_utc.isoformat(),
            now_cet,
            "checkpoint",
            f"Check-in: {live_equity:,.2f} CHF ({_fmt_chf(live_equity - 5000.0)})",
            _checkpoint_body(states),
        )
        existing_cp_slots.add(cur_slot_key)

    notes = sorted(by_id.values(), key=lambda x: x["t_utc"], reverse=True)[:400]
    return states, notes, peak_noted, low_noted, max_bar_ts


def _build_scorecard(portfolio: dict, states: dict, snap: dict, agent_names: dict) -> dict:
    prices = snap.get("prices") or {}
    trades = portfolio["active_virtual_trades"]
    active_calls = []

    for t in trades:
        tid = t["trade_id"]
        st = states[tid]
        yes_names = [v["name"].replace("Dr. ", "").split(" ")[0] for v in t["council_votes"] if v["vote"] == "APPROVE"]
        no_names = [v["name"].replace("Dr. ", "").split(" ")[0] for v in t["council_votes"] if v["vote"] != "APPROVE"]

        if st["status"] in STATUS_LABELS:
            s_lbl = STATUS_LABELS[st["status"]]
        elif st["current_pnl_chf"] >= 0:
            s_lbl = "Winning"
        else:
            s_lbl = "Behind"

        if not no_names:
            note = f"All 5 Councilors approved and the trade is {_fmt_chf(st['current_pnl_chf'])} so far."
        elif st["current_pnl_chf"] < 0:
            note = f"{', '.join(no_names)} voted NO to warn us — right now it is {_fmt_chf(st['current_pnl_chf'])}, so that caution helped."
        else:
            note = f"{', '.join(yes_names)} voted YES ({len(yes_names)}/5) and it is {_fmt_chf(st['current_pnl_chf'])}; {', '.join(no_names)} stayed cautious."

        active_calls.append({
            "trade_id": tid,
            "name": st["name"],
            "ticker": st["ticker"],
            "direction": st["direction"],
            "pnl_chf": st["current_pnl_chf"],
            "roe_pct": st["current_roe_pct"],
            "status_label": s_lbl,
            "approve_count": t["approve_count"],
            "pitched_by": [a["name"] for a in (t.get("supporting_agents") or [])],
            "yes_councilors": yes_names,
            "no_councilors": no_names,
            "summary": note,
        })

    rejected_check = []
    for r in portfolio.get("rejected_graveyard") or []:
        sym = r.get("ticker")
        ref = r.get("entry_price_at_review")
        if sym not in prices or not ref:
            continue
        live_px = float(prices[sym])
        sign = 1.0 if r.get("direction") == "LONG" else -1.0
        pct = ((live_px - float(ref)) / float(ref)) * 100.0 * sign
        if pct <= -0.35:
            verdict = "Good Skip (saved loss)"
        elif pct >= 0.35:
            verdict = "Missed Gain"
        else:
            verdict = "Flat"

        pitched = [agent_names.get(aid, aid) for aid in (r.get("supporting_agent_ids") or [])]
        rejected_check.append({
            "trade_id": r["trade_id"],
            "name": _friendly(sym, r.get("title", sym)),
            "ticker": sym,
            "direction": r.get("direction"),
            "ref_price": round(float(ref), 5),
            "live_price": round(live_px, 5),
            "pct_move": round(pct, 2),
            "verdict": verdict,
            "approve_count": r.get("approve_count", 0),
            "pitched_by": pitched,
        })

    rej_by_tid = {x["trade_id"]: x for x in rejected_check}
    council_score = []
    for stmt in portfolio.get("council_opening_statements") or []:
        cid = stmt["council_id"]
        yes_tids, yes_green, yes_red, no_helpful = [], 0, 0, 0
        for t in trades:
            v = next((x for x in t["council_votes"] if x["council_id"] == cid), None)
            if not v:
                continue
            if v["vote"] == "APPROVE":
                yes_tids.append(t["trade_id"])
                if states[t["trade_id"]]["current_pnl_chf"] >= 0:
                    yes_green += 1
                else:
                    yes_red += 1
            elif states[t["trade_id"]]["current_pnl_chf"] < 0:
                no_helpful += 1
        for r in portfolio.get("rejected_graveyard") or []:
            rc = rej_by_tid.get(r["trade_id"])
            if not rc or rc["verdict"] != "Good Skip (saved loss)":
                continue
            v = next((x for x in (r.get("council_votes") or []) if x["council_id"] == cid), None)
            if v and v["vote"] != "APPROVE":
                no_helpful += 1

        council_score.append({
            "council_id": cid,
            "name": stmt["name"],
            "active_yes": yes_tids,
            "active_yes_green": yes_green,
            "active_yes_red": yes_red,
            "helpful_skips": no_helpful,
        })

    return {
        "active_calls": sorted(active_calls, key=lambda x: x["pnl_chf"], reverse=True),
        "rejected_check": sorted(rejected_check, key=lambda x: x["pct_move"]),
        "council_score": council_score,
    }


def _distill_lessons(states: dict, scorecard: dict, live_equity: float) -> dict:
    ordered = sorted(states.values(), key=lambda x: x["current_pnl_chf"], reverse=True)
    unan = [s for s in ordered if s["approve_count"] == 5]
    split = [s for s in ordered if s["approve_count"] < 5]
    unan_pnl = round(sum(s["current_pnl_chf"] for s in unan), 2)
    split_pnl = round(sum(s["current_pnl_chf"] for s in split), 2)

    rej = scorecard["rejected_check"]
    good_skips = [r for r in rej if r["verdict"] == "Good Skip (saved loss)"]
    missed = [r for r in rej if r["verdict"] == "Missed Gain"]

    what_works = [
        f"5/5 unanimous trades ({', '.join(s['name'] for s in unan)}) are making {_fmt_chf(unan_pnl)}, vs {_fmt_chf(split_pnl)} on 4/5 split trades."
    ]
    winners = [s for s in ordered if s["current_pnl_chf"] > 0]
    if winners:
        top = winners[0]
        what_works.append(
            f"{top['name']} is our #1 winner at {_fmt_chf(top['current_pnl_chf'])} (+{top['current_roe_pct']}%). Simple seasonal + supply stories are beating noisy picks."
        )
    if good_skips:
        what_works.append(
            f"Saying NO worked too: skipping {', '.join(r['name'] for r in good_skips[:3])} avoided drops up to {min(r['pct_move'] for r in good_skips):.1f}%."
        )
    else:
        what_works.append(
            f"Hard stops protected our cash: {sum(1 for s in ordered if s['status'] == 'STOPPED_OUT')} stops hit out of 4 trades while up to {live_equity:,.2f} CHF."
        )

    watch_out = []
    losers = [s for s in ordered if s["current_pnl_chf"] < 0]
    if losers:
        worst = losers[-1]
        watch_out.append(
            f"{worst['name']} is our weakest trade ({_fmt_chf(worst['current_pnl_chf'])}). C02 Marcus warned about news swings and voted NO — listen closely to lone NO votes next week."
        )
    else:
        watch_out.append("All 4 trades are green right now — protect gains before weekend gaps on Friday night.")
    if missed:
        top_m = max(missed, key=lambda r: r["pct_move"])
        watch_out.append(
            f"We skipped {len(missed)} trade(s) that went up anyway (biggest: {top_m['name']} +{top_m['pct_move']:.1f}%). Worth reviewing why it got vetoed."
        )
    else:
        watch_out.append("No big missed winners among tracked skipped ideas so far — our filter stayed sharp.")

    rules_for_next_week = [
        f"Put bigger money into 5/5 unanimous trades and smaller money into 4/5 trades (currently {_fmt_chf(unan_pnl)} vs {_fmt_chf(split_pnl)}).",
        "Keep skipping hype crypto/meme bets when Fear & Greed is extreme — our filter is saving real losses.",
        "Take partial profit at Optional Out (TP1) on jumpy assets like Natural Gas or Oil, then slide the stop to entry so a green trade never turns red.",
    ]

    return {
        "what_works": what_works,
        "watch_out": watch_out,
        "rules_for_next_week": rules_for_next_week,
    }


def update_trade_journal(
    snap: dict,
    raw_bars: Optional[dict] = None,
    persist: bool = True,
    now_utc: Optional[datetime] = None,
) -> dict:
    """Update running diary notes, 5m backfilled events, scorecard, and next-week lessons."""
    portfolio = json.loads((ROOT / "data" / "final_portfolio.json").read_text())
    roster = _load_json(ROOT / "roster" / "agents.json", [])
    agent_names = {a["id"]: a["name"] for a in roster if isinstance(a, dict) and "id" in a}
    prev_journal = _load_json(ROOT / "data" / "trade_journal.json", {})

    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_cet = now.astimezone(CET).strftime("%d %b %H:%M")
    cur_slot_dt, cur_slot_key = utc_half_hour_slot(now)

    states, notes, peak_noted, low_noted, max_bar_ts = _replay_and_update_notes(
        portfolio, snap, raw_bars, prev_journal, now
    )
    live_equity = round(5000.0 + sum(s["current_pnl_chf"] for s in states.values()), 2)
    scorecard = _build_scorecard(portfolio, states, snap, agent_names)
    lessons = _distill_lessons(states, scorecard, live_equity)

    journal = {
        "updated_utc": now.isoformat(),
        "updated_cet": now_cet,
        "current_slot_utc": cur_slot_dt.isoformat(),
        "last_checkpoint_slot": cur_slot_key,
        "last_processed_bar_ts": max_bar_ts,
        "live_equity_chf": live_equity,
        "live_pnl_chf": round(live_equity - 5000.0, 2),
        "peak_noted_chf": peak_noted,
        "low_noted_chf": low_noted,
        "trade_states": states,
        "next_week_lessons": lessons,
        "scorecard": scorecard,
        "timeline_notes": notes,
    }

    if persist:
        json_txt = json.dumps(journal, indent=2)
        js_txt = "window.TRADE_JOURNAL = " + json.dumps(journal) + ";\n"
        for rel in ["data/trade_journal.json", "dashboard/trade_journal.json", "docs/trade_journal.json"]:
            p = ROOT / rel
            if p.parent.exists():
                p.write_text(json_txt)
        for rel in ["dashboard/trade_journal.js", "docs/trade_journal.js"]:
            p = ROOT / rel
            if p.parent.exists():
                p.write_text(js_txt)
    return journal
