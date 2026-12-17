#!/usr/bin/env python3
"""Aggregate all 50 swarm agent reports into a deduplicated, risk-audited 18-trade Candidate Docket for the 5-Head Council."""
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

BASE = Path("/Users/anid/.t3/projects/private/trading-swarm")


def normalize_ticker(raw: str) -> str:
    s = (raw or "").strip().upper()
    if "POLYMARKET" in s or ("BOJ" in s and "YES" in s):
        return "POLYMARKET:BOJ_HIKE_YES"
    if "POLYMARKET" in s:
        return s[:40]
    aliases = {
        "US500": "^GSPC",
        "SPX": "^GSPC",
        "S&P 500": "^GSPC",
        "SP500": "^GSPC",
        "NDX": "^NDX",
        "NAS100": "^NDX",
        "NASDAQ-100": "^NDX",
        "BTC-USD": "BTCUSDT",
        "BTC-PERP": "BTCUSDT",
        "BTC/USDT": "BTCUSDT",
        "ETH-PERP": "ETHUSDT",
        "ETH-USD": "ETHUSDT",
        "SOL-PERP": "SOLUSDT",
        "TAO-PERP": "TAOUSDT",
        "PEPE-PERP": "PEPEUSDT",
        "VTHO-PERP": "VTHOUSDT",
        "ZEC-PERP": "ZECUSDT",
        "HYPE-PERP": "HYPEUSDT",
        "USD/JPY": "USDJPY=X",
        "USDJPY": "USDJPY=X",
        "EUR/USD": "EURUSD=X",
        "EURUSD": "EURUSD=X",
        "USD/CHF": "USDCHF=X",
        "USDCHF": "USDCHF=X",
        "AUD/JPY": "AUDJPY=X",
        "AUDJPY": "AUDJPY=X",
        "GBP/USD": "GBPUSD=X",
        "GBPUSD": "GBPUSD=X",
        "XAU/USD": "GC=F",
        "XAUUSD": "GC=F",
        "GOLD": "GC=F",
        "XAG/USD": "SI=F",
        "XAGUSD": "SI=F",
        "SILVER": "SI=F",
        "BRENT": "BZ=F",
        "WTI": "CL=F",
        "NATGAS": "NG=F",
        "NIKKEI": "^N225",
        "DAX": "^GDAXI",
        "SMI": "^SSMI",
        "DXY": "DX-Y.NYB",
    }
    if s in aliases:
        return aliases[s]
    for k, v in aliases.items():
        if s.startswith(k + " "):
            return v
    return s


def lookup_live_price(ticker: str, live: dict):
    y = live.get("yahoo", {}).get(ticker)
    if y and y.get("price"):
        return float(y["price"])
    b = live.get("binance_spot", {}).get("majors", {}).get(ticker)
    if b and b.get("price"):
        return float(b["price"])
    for g in live.get("binance_spot", {}).get("top_gainers_24h", []) + live.get("binance_spot", {}).get("top_losers_24h", []):
        if g.get("symbol") == ticker and g.get("price"):
            return float(g["price"])
    for p in live.get("binance_futures", []):
        if p.get("symbol") == ticker and p.get("mark_price"):
            return float(p["mark_price"])
    return None


def safe_float(val, default=0.0):
    try:
        return float(val)
    except Exception:
        return default


def main():
    live = json.loads((BASE / "data" / "live_snapshot.json").read_text())
    quant = json.loads((BASE / "data" / "quant_signals.json").read_text())
    roster = {a["id"]: a for a in json.loads((BASE / "roster" / "agents.json").read_text())}

    agent_reports = []
    missing = []
    for i in range(1, 51):
        aid = f"A{i:02d}"
        p = BASE / "reports" / "agents" / f"{aid}.json"
        if not p.exists():
            missing.append(aid)
            continue
        rep = json.loads(p.read_text())
        agent_reports.append(rep)

    if missing:
        raise SystemExit(f"ERROR: Missing agent reports: {missing}")

    clusters = {}
    by_ticker_dirs = {}
    for rep in agent_reports:
        aid = rep.get("agent_id", "")
        pt = rep.get("primary_trade_pitch") or {}
        ct = normalize_ticker(pt.get("ticker_or_pair", "UNKNOWN"))
        direction = (pt.get("direction") or "LONG").strip().upper()
        if direction not in ("LONG", "SHORT"):
            direction = "LONG"
        key = (ct, direction)
        clusters.setdefault(key, []).append(rep)
        by_ticker_dirs.setdefault(ct, {}).setdefault(direction, []).append(aid)

    candidates = []
    for (ct, direction), reps in clusters.items():
        reps_sorted = sorted(reps, key=lambda r: safe_float((r.get("primary_trade_pitch") or {}).get("conviction_1_to_10"), 5), reverse=True)
        lead = reps_sorted[0]
        lead_pt = lead.get("primary_trade_pitch") or {}

        live_px = lookup_live_price(ct, live)
        entries = [safe_float((r.get("primary_trade_pitch") or {}).get("entry_price")) for r in reps_sorted]
        entries = [e for e in entries if e > 0]
        entry_px = live_px if (live_px and live_px > 0) else (statistics.median(entries) if entries else 1.0)

        sl_pcts, tp1_pcts, tp2_pcts, tp3_pcts, levs, convs, chfs, durs = [], [], [], [], [], [], [], []
        for r in reps_sorted:
            pt = r.get("primary_trade_pitch") or {}
            ep = safe_float(pt.get("entry_price"), entry_px)
            if ep <= 0:
                ep = entry_px
            sl = safe_float(pt.get("stop_loss_price"))
            t1 = safe_float(pt.get("tp1_price"))
            t2 = safe_float(pt.get("tp2_price"))
            t3 = safe_float(pt.get("tp3_price"))
            if direction == "LONG":
                if 0 < sl < ep:
                    sl_pcts.append((ep - sl) / ep * 100.0)
                if t1 > ep:
                    tp1_pcts.append((t1 - ep) / ep * 100.0)
                if t2 > ep:
                    tp2_pcts.append((t2 - ep) / ep * 100.0)
                if t3 > ep:
                    tp3_pcts.append((t3 - ep) / ep * 100.0)
            else:
                if sl > ep:
                    sl_pcts.append((sl - ep) / ep * 100.0)
                if 0 < t1 < ep:
                    tp1_pcts.append((ep - t1) / ep * 100.0)
                if 0 < t2 < ep:
                    tp2_pcts.append((ep - t2) / ep * 100.0)
                if 0 < t3 < ep:
                    tp3_pcts.append((ep - t3) / ep * 100.0)
            levs.append(max(1.0, safe_float(pt.get("recommended_leverage"), 3.0)))
            convs.append(safe_float(pt.get("conviction_1_to_10"), 6.0))
            chfs.append(safe_float(pt.get("suggested_chf_allocation"), 600.0))
            durs.append(int(max(24, min(168, safe_float(pt.get("duration_hours"), 96)))))

        sl_pct = round(statistics.median(sl_pcts), 2) if sl_pcts else 4.0
        tp1_pct = round(statistics.median(tp1_pcts), 2) if tp1_pcts else round(sl_pct * 1.4, 2)
        tp2_pct = round(statistics.median(tp2_pcts), 2) if tp2_pcts else round(sl_pct * 2.5, 2)
        tp3_pct = round(statistics.median(tp3_pcts), 2) if tp3_pcts else round(sl_pct * 3.8, 2)
        tp2_pct = max(tp2_pct, round(tp1_pct * 1.35, 2))
        tp3_pct = max(tp3_pct, round(tp2_pct * 1.30, 2))

        med_lev = round(statistics.median(levs), 1)
        if ct.startswith("POLYMARKET"):
            med_lev = 1.0
        approx_liq_pct = round(90.0 / med_lev, 2) if med_lev > 1.0 else 100.0
        liq_safe = bool(sl_pct < (approx_liq_pct / 1.45))

        def px_from_pct(pct, favorable: bool):
            mult = (1.0 + pct / 100.0) if ((direction == "LONG" and favorable) or (direction == "SHORT" and not favorable)) else (1.0 - pct / 100.0)
            val = entry_px * mult
            if entry_px < 0.01:
                return float(f"{val:.8g}")
            elif entry_px < 10:
                return round(val, 4)
            else:
                return round(val, 2)

        sl_px = px_from_pct(sl_pct, False)
        tp1_px = px_from_pct(tp1_pct, True)
        tp2_px = px_from_pct(tp2_pct, True)
        tp3_px = px_from_pct(tp3_pct, True)

        stop_roe_pct = round(-min(95.0, sl_pct * med_lev), 1)
        tp1_roe_pct = round(tp1_pct * med_lev, 1)
        tp2_roe_pct = round(tp2_pct * med_lev, 1)
        tp3_roe_pct = round(tp3_pct * med_lev, 1)
        rr_tp2 = round(tp2_pct / max(sl_pct, 0.01), 2)
        base_roas = round(1.0 + (0.45 * tp1_roe_pct + 0.55 * tp2_roe_pct) / 100.0, 2)
        bull_roas = round(1.0 + (0.40 * tp1_roe_pct + 0.35 * tp2_roe_pct + 0.25 * tp3_roe_pct) / 100.0, 2)
        moonshot_roas = round(1.0 + tp3_roe_pct / 100.0, 2)

        opp_dir = "SHORT" if direction == "LONG" else "LONG"
        opposing_ids = by_ticker_dirs.get(ct, {}).get(opp_dir, [])

        q_info = quant.get("assets", {}).get(ct, {})
        q_brief = {
            "rsi2": q_info.get("rsi2"),
            "rsi14": q_info.get("rsi14"),
            "zscore_20d": q_info.get("zscore_20d"),
            "atr14_pct": q_info.get("atr14_pct"),
            "vol_compression_7v30": q_info.get("vol_compression_7v30"),
            "seasonality_dec17_24": q_info.get("seasonality_dec17_24"),
            "legendary_triggers": q_info.get("legendary_triggers"),
        } if q_info else {}

        avg_conv = round(sum(convs) / len(convs), 2)
        playbooks = list(dict.fromkeys([
            (r.get("primary_trade_pitch") or {}).get("legendary_playbook_applied", "")
            for r in reps_sorted if (r.get("primary_trade_pitch") or {}).get("legendary_playbook_applied")
        ]))

        candidates.append({
            "canonical_ticker": ct,
            "direction": direction,
            "title": lead_pt.get("title") or f"{direction} {ct}",
            "asset_class": lead_pt.get("asset_class") or "Multi-Asset",
            "instrument": lead_pt.get("instrument") or "CFD / Perp",
            "support_count": len(reps_sorted),
            "supporting_agents": [
                {
                    "id": r.get("agent_id"),
                    "name": r.get("agent_name"),
                    "model": r.get("model_used"),
                    "division": roster.get(r.get("agent_id"), {}).get("division"),
                    "conviction": safe_float((r.get("primary_trade_pitch") or {}).get("conviction_1_to_10"), 5),
                    "leverage": safe_float((r.get("primary_trade_pitch") or {}).get("recommended_leverage"), 3),
                    "suggested_chf": safe_float((r.get("primary_trade_pitch") or {}).get("suggested_chf_allocation"), 600),
                }
                for r in reps_sorted
            ],
            "opposing_agent_ids": opposing_ids,
            "avg_conviction": avg_conv,
            "entry_price": entry_px,
            "entry_time_cet": lead_pt.get("entry_time_cet") or "2026-12-17 02:30 CET",
            "planned_exit_time_cet": lead_pt.get("planned_exit_time_cet") or "2026-12-23 18:00 CET",
            "duration_hours": int(round(statistics.median(durs))),
            "proposed_leverage": med_lev,
            "suggested_chf_median": round(statistics.median(chfs), 0),
            "stop_loss_price": sl_px,
            "tp1_price": tp1_px,
            "tp2_price": tp2_px,
            "tp3_price": tp3_px,
            "stop_distance_pct": sl_pct,
            "approx_liquidation_pct": approx_liq_pct,
            "liquidation_guardrail_ok": liq_safe,
            "stop_roe_pct": stop_roe_pct,
            "tp1_roe_pct": tp1_roe_pct,
            "tp2_roe_pct": tp2_roe_pct,
            "tp3_roe_pct": tp3_roe_pct,
            "rr_tp2_to_sl": rr_tp2,
            "base_roas_multiple": base_roas,
            "bull_roas_multiple": bull_roas,
            "moonshot_roas_multiple": moonshot_roas,
            "legendary_playbooks": playbooks,
            "thesis_summary": " | ".join([r.get("market_regime_read", "")[:220] for r in reps_sorted[:2]]),
            "catalyst_and_timing": lead_pt.get("catalyst_and_timing", ""),
            "historical_evidence": lead_pt.get("historical_cycle_evidence", ""),
            "key_kill_risks": list(dict.fromkeys([
                (r.get("primary_trade_pitch") or {}).get("key_flaw_or_kill_risk", "")
                for r in reps_sorted[:3] if (r.get("primary_trade_pitch") or {}).get("key_flaw_or_kill_risk")
            ])),
            "live_signals": list(dict.fromkeys([
                sig for r in reps_sorted[:2] for sig in (r.get("live_signals_and_sources") or [])[:2]
            ]))[:5],
            "quant_snapshot": q_brief,
            "_rank_score": len(reps_sorted) * 14.0 + avg_conv * 5.0 + min(rr_tp2, 4.0) * 3.0 + (4.0 if liq_safe else -8.0),
        })

    candidates.sort(key=lambda c: c["_rank_score"], reverse=True)
    docket_list = candidates[:22]
    for idx, c in enumerate(docket_list, 1):
        c["trade_id"] = f"T{idx:02d}"
        c.pop("_rank_score", None)

    out = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "total_agents_ingested": len(agent_reports),
        "total_unique_clusters": len(candidates),
        "docket_size": len(docket_list),
        "budget_chf": 5000.0,
        "fx_chf_usd": live.get("fx_chf", {}).get("rates", {}).get("USD", 1.1478),
        "a50_portfolio_guardrail_note": next(
            (r.get("secondary_opportunity_or_warning") for r in agent_reports if r.get("agent_id") == "A50"), ""
        ),
        "candidates": docket_list,
    }

    out_path = BASE / "data" / "candidate_docket.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(f"Aggregated {len(agent_reports)}/50 agents -> {len(candidates)} clusters -> Top {len(docket_list)} Candidate Docket saved:")
    for c in docket_list:
        print(f"  {c['trade_id']} | {c['direction']:5s} {c['canonical_ticker']:22s} | sup={c['support_count']} opp={len(c['opposing_agent_ids'])} conv={c['avg_conviction']} lev={c['proposed_leverage']}x | SL={c['stop_distance_pct']}% liqOK={c['liquidation_guardrail_ok']} | R:R={c['rr_tp2_to_sl']} | Base={c['base_roas_multiple']}x Bull={c['bull_roas_multiple']}x")


if __name__ == "__main__":
    main()
