#!/usr/bin/env python3
"""Automatic 24/7 trade journal and next-week lesson distiller for the 5,000 CHF virtual desk."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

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


def _compute_trade_states(trades: list, snap: dict, prev_states: dict, now_utc: datetime, now_cet: str) -> dict:
    prices = snap.get("prices") or {}
    intraday = snap.get("per_trade_intraday") or {}
    states = {}

    for t in trades:
        tid = t["trade_id"]
        sym = t["ticker"]
        prev = prev_states.get(tid) or {}
        was_locked = prev.get("status") in ("STOPPED_OUT", "CLOSED_TIME")

        cur_px = float(prices.get(sym, prev.get("live_price", t["live_price"])))
        intra = intraday.get(sym) or {}
        hi = float(intra.get("high_since_entry") or max(cur_px, float(t["entry_price"])))
        lo = float(intra.get("low_since_entry") or min(cur_px, float(t["entry_price"])))
        hi = max(hi, cur_px)
        lo = min(lo, cur_px)

        is_long = t["direction"] == "LONG"
        sl = float(t["stop_loss_price"])
        tp1, tp2, tp3 = float(t["tp1_price"]), float(t["tp2_price"]), float(t["tp3_price"])

        sl_hit_now = (lo <= sl) if is_long else (hi >= sl)
        tp1_hit_now = (hi >= tp1) if is_long else (lo <= tp1)
        tp2_hit_now = (hi >= tp2) if is_long else (lo <= tp2)
        tp3_hit_now = (hi >= tp3) if is_long else (lo <= tp3)

        best_px = hi if is_long else lo
        worst_px = lo if is_long else hi
        max_pnl, _ = _pnl_at(t, best_px)
        min_pnl, _ = _pnl_at(t, worst_px)
        if prev.get("max_pnl_chf") is not None:
            max_pnl = max(max_pnl, float(prev["max_pnl_chf"]))
        if prev.get("min_pnl_chf") is not None:
            min_pnl = min(min_pnl, float(prev["min_pnl_chf"]))

        tp1_cet = prev.get("tp1_hit_cet") or (now_cet if tp1_hit_now else None)
        tp2_cet = prev.get("tp2_hit_cet") or (now_cet if tp2_hit_now else None)
        tp3_cet = prev.get("tp3_hit_cet") or (now_cet if tp3_hit_now else None)
        stopped_cet = prev.get("stopped_out_cet")
        closed_cet = prev.get("closed_cet")
        final_pnl = prev.get("final_pnl_chf")

        if was_locked and final_pnl is not None:
            status = prev["status"]
            live_pnl = float(final_pnl)
            _, live_roe = _pnl_at(t, sl if status == "STOPPED_OUT" else cur_px)
            if status == "STOPPED_OUT":
                live_roe = round((live_pnl / float(t["allocation_chf"])) * 100.0, 2)
        else:
            live_pnl, live_roe = _pnl_at(t, cur_px)
            exit_dt = datetime.fromisoformat(t["planned_exit_time_utc"])
            if sl_hit_now and not (tp1_cet or tp2_cet or tp3_cet):
                status = "STOPPED_OUT"
                stopped_cet = stopped_cet or now_cet
                closed_cet = closed_cet or now_cet
                final_pnl = float(t["max_loss_chf"])
                live_pnl = final_pnl
                live_roe = round((final_pnl / float(t["allocation_chf"])) * 100.0, 2)
            elif now_utc >= exit_dt:
                status = "CLOSED_TIME"
                closed_cet = closed_cet or now_cet
                final_pnl = live_pnl
            elif tp3_cet:
                status = "TP3_HIT"
            elif tp2_cet:
                status = "TP2_HIT"
            elif tp1_cet:
                status = "TP1_HIT"
            else:
                status = "OPEN"

        states[tid] = {
            "trade_id": tid,
            "ticker": sym,
            "name": _friendly(sym, t.get("display_name", "")),
            "direction": t["direction"],
            "leverage": t["leverage"],
            "allocation_chf": t["allocation_chf"],
            "status": status,
            "live_price": cur_px,
            "current_pnl_chf": round(live_pnl, 2),
            "current_roe_pct": round(live_roe, 2),
            "max_pnl_chf": round(max_pnl, 2),
            "min_pnl_chf": round(min_pnl, 2),
            "final_pnl_chf": round(float(final_pnl), 2) if final_pnl is not None else None,
            "tp1_hit_cet": tp1_cet,
            "tp2_hit_cet": tp2_cet,
            "tp3_hit_cet": tp3_cet,
            "stopped_out_cet": stopped_cet,
            "closed_cet": closed_cet,
            "approve_count": t["approve_count"],
        }
    return states


def _build_notes(
    portfolio: dict,
    states: dict,
    prev_journal: dict,
    now_utc: datetime,
    now_cet: str,
    live_equity: float,
) -> tuple[list, float, float]:
    existing = list(prev_journal.get("timeline_notes") or [])
    by_id = {n["id"]: n for n in existing if isinstance(n, dict) and "id" in n}

    def add_once(nid: str, t_utc: str, t_cet: str, kind: str, title: str, body: str):
        if nid not in by_id:
            by_id[nid] = {
                "id": nid,
                "t_utc": t_utc,
                "t_cet": t_cet,
                "kind": kind,
                "title": title,
                "body": body,
            }

    add_once(
        "entry-2026-12-17",
        portfolio["generated_utc"],
        "17 Dec 02:12",
        "entry",
        "4 virtual trades placed (5,000.00 CHF)",
        "Placed Brent Crude Oil (5x), USD / CHF (10x), USD / JPY (8x), and Natural Gas (3x). Worst-case loss if all stops hit is capped at -623.98 CHF.",
    )

    now_iso = now_utc.isoformat()
    for tid, st in states.items():
        nm = st["name"]
        if st["stopped_out_cet"]:
            add_once(
                f"ms-{tid}-stop",
                now_iso,
                st["stopped_out_cet"],
                "milestone",
                f"{nm} hit its safety stop",
                f"{nm} ({tid}) touched its hard stop loss at {_fmt_chf(st['current_pnl_chf'])} so the rest of our 5,000 CHF stays safe.",
            )
        if st["tp1_hit_cet"]:
            add_once(
                f"ms-{tid}-tp1",
                now_iso,
                st["tp1_hit_cet"],
                "milestone",
                f"{nm} hit Optional Out (TP1)",
                f"{nm} ({tid}) reached its first profit target! Move stop to entry to lock gains.",
            )
        if st["tp2_hit_cet"]:
            add_once(
                f"ms-{tid}-tp2",
                now_iso,
                st["tp2_hit_cet"],
                "milestone",
                f"{nm} hit Good Out (TP2)",
                f"{nm} ({tid}) reached its main profit target (TP2).",
            )
        if st["tp3_hit_cet"]:
            add_once(
                f"ms-{tid}-tp3",
                now_iso,
                st["tp3_hit_cet"],
                "milestone",
                f"{nm} hit Best Out (TP3)",
                f"{nm} ({tid}) hit its top target (TP3).",
            )
        if st["status"] == "CLOSED_TIME" and st["closed_cet"]:
            add_once(
                f"ms-{tid}-time",
                now_iso,
                st["closed_cet"],
                "milestone",
                f"{nm} closed on schedule",
                f"{nm} ({tid}) reached its planned exit time and finished at {_fmt_chf(st['current_pnl_chf'])}.",
            )

    peak_noted = float(prev_journal.get("peak_noted_chf") or 5000.0)
    low_noted = float(prev_journal.get("low_noted_chf") or 5000.0)

    if live_equity - peak_noted >= 25.0:
        peak_noted = round(live_equity, 2)
        add_once(
            f"move-hi-{now_utc.strftime('%Y%m%d%H%M')}",
            now_iso,
            now_cet,
            "move",
            f"New high: {live_equity:,.2f} CHF",
            f"Account climbed to {live_equity:,.2f} CHF ({_fmt_chf(live_equity - 5000.0)} since start).",
        )
    elif low_noted - live_equity >= 25.0:
        low_noted = round(live_equity, 2)
        add_once(
            f"move-lo-{now_utc.strftime('%Y%m%d%H%M')}",
            now_iso,
            now_cet,
            "move",
            f"New pullback: {live_equity:,.2f} CHF",
            f"Account dipped to {live_equity:,.2f} CHF ({_fmt_chf(live_equity - 5000.0)} vs start). All hard stops stay active.",
        )

    checkpoints = [n for n in by_id.values() if n.get("kind") == "checkpoint"]
    checkpoints.sort(key=lambda x: x["t_utc"], reverse=True)
    need_cp = True
    if checkpoints:
        try:
            last_dt = datetime.fromisoformat(checkpoints[0]["t_utc"])
            need_cp = (now_utc - last_dt).total_seconds() >= 6600
        except Exception:
            need_cp = True

    if need_cp:
        ordered = sorted(states.values(), key=lambda x: x["current_pnl_chf"], reverse=True)
        winners = [f"{s['name']} ({_fmt_chf(s['current_pnl_chf'])})" for s in ordered if s["current_pnl_chf"] >= 0]
        losers = [f"{s['name']} ({_fmt_chf(s['current_pnl_chf'])})" for s in ordered if s["current_pnl_chf"] < 0]
        stops = sum(1 for s in ordered if s["status"] == "STOPPED_OUT")
        tps = sum(1 for s in ordered if s["status"] in ("TP1_HIT", "TP2_HIT", "TP3_HIT"))
        win_txt = "Winning: " + (", ".join(winners) if winners else "None yet") + "."
        lose_txt = " Behind: " + (", ".join(losers) if losers else "None") + "."
        add_once(
            f"cp-{now_utc.strftime('%Y%m%d%H%M')}",
            now_iso,
            now_cet,
            "checkpoint",
            f"Check-in: {live_equity:,.2f} CHF ({_fmt_chf(live_equity - 5000.0)})",
            f"{win_txt}{lose_txt} {stops} stop(s) hit, {tps} target(s) hit.",
        )

    notes = sorted(by_id.values(), key=lambda x: x["t_utc"], reverse=True)[:120]
    return notes, peak_noted, low_noted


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

    what_works = []
    what_works.append(
        f"5/5 unanimous trades ({', '.join(s['name'] for s in unan)}) are making {_fmt_chf(unan_pnl)}, vs {_fmt_chf(split_pnl)} on 4/5 split trades."
    )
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


def update_trade_journal(snap: dict) -> dict:
    """Update running diary notes, decision scorecard, and distilled next-week lessons."""
    portfolio = json.loads((ROOT / "data" / "final_portfolio.json").read_text())
    roster = _load_json(ROOT / "roster" / "agents.json", [])
    agent_names = {a["id"]: a["name"] for a in roster if isinstance(a, dict) and "id" in a}
    prev_journal = _load_json(ROOT / "data" / "trade_journal.json", {})

    now_utc = datetime.now(timezone.utc)
    now_cet = now_utc.astimezone(CET).strftime("%d %b %H:%M")

    states = _compute_trade_states(
        portfolio["active_virtual_trades"],
        snap,
        prev_journal.get("trade_states") or {},
        now_utc,
        now_cet,
    )
    live_equity = round(5000.0 + sum(s["current_pnl_chf"] for s in states.values()), 2)

    notes, peak_noted, low_noted = _build_notes(portfolio, states, prev_journal, now_utc, now_cet, live_equity)
    scorecard = _build_scorecard(portfolio, states, snap, agent_names)
    lessons = _distill_lessons(states, scorecard, live_equity)

    journal = {
        "updated_utc": now_utc.isoformat(),
        "updated_cet": now_cet,
        "live_equity_chf": live_equity,
        "live_pnl_chf": round(live_equity - 5000.0, 2),
        "peak_noted_chf": peak_noted,
        "low_noted_chf": low_noted,
        "trade_states": states,
        "next_week_lessons": lessons,
        "scorecard": scorecard,
        "timeline_notes": notes,
    }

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
