(function () {
  "use strict";

  const DATA = window.SWARM_DATA;
  if (!DATA) {
    document.body.innerHTML = "<p style='padding:24px;color:#fff;'>Missing portfolio_bundle.js</p>";
    return;
  }

  const PORT = DATA.portfolio;
  const TRADES = PORT.active_virtual_trades;
  const FRIENDLY_NAME = {
    "BZ=F": "Brent Crude Oil",
    "USDCHF=X": "USD / CHF",
    "USDJPY=X": "USD / JPY",
    "NG=F": "Natural Gas",
  };
  const PLAIN_WHY = {
    "T04": "Brent rose Dec 17–24 in 5 of the last 5 years (+4.3% avg) and sits oversold with Strait of Hormuz tanker-risk premium.",
    "T02": "USD/CHF is stretched overbought (RSI2 94.8) while the US Dollar weakens 80% of the time in Dec 17–24 — plus Swiss safe-haven inflows.",
    "T01": "USD/JPY is at 162+ Japan intervention levels right before tomorrow's Bank of Japan rate meeting (Dec 18). Fast 43-hour sprint, out before the weekend.",
    "T14": "Natural Gas is our #1 historical Dec 17–24 seasonal winner (+5.4% avg), driven by cold weather, LNG exports, and <60% EU gas storage.",
  };

  let livePrices = {};
  let updatedUtc = PORT.generated_utc;
  let feedLabel = "Snapshot";

  function fmtPx(px, ticker) {
    if (px === null || px === undefined || Number.isNaN(Number(px))) return "--";
    const n = Number(px);
    if (ticker === "USDCHF=X") return n.toFixed(4);
    if (ticker === "USDJPY=X" || ticker === "NG=F") return n.toFixed(3);
    return n.toFixed(2);
  }

  function fmtChf(v, sign = false) {
    const n = Number(v || 0);
    const txt = n.toLocaleString("en-CH", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return (sign && n > 0 ? "+" : "") + txt + " CHF";
  }

  function countdown(iso) {
    const ms = Date.parse(iso) - Date.now();
    if (Number.isNaN(ms)) return "--";
    if (ms <= 0) return "Exit due";
    const sec = Math.floor(ms / 1000);
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return (d > 0 ? `${d}d ` : "") + `${h}h ${String(m).padStart(2, "0")}m left`;
  }

  function tradeMetrics(t) {
    const nowPx = livePrices[t.ticker] !== undefined ? Number(livePrices[t.ticker]) : Number(t.live_price || t.entry_price);
    const entry = Number(t.entry_price);
    const dir = t.direction === "LONG" ? 1 : -1;
    const spotPct = ((nowPx - entry) / entry) * 100 * dir;
    const roePct = Math.max(-99.5, spotPct * Number(t.leverage));
    const pnlChf = (Number(t.allocation_chf) * roePct) / 100;
    return { nowPx, spotPct, roePct, pnlChf };
  }

  function render() {
    let totalPnl = 0;
    const listEl = document.getElementById("trades-list");
    listEl.innerHTML = "";

    TRADES.forEach((t) => {
      const m = tradeMetrics(t);
      totalPnl += m.pnlChf;
      const cls = m.pnlChf >= 0 ? "pos" : "neg";
      const span = Math.abs(t.tp2_price - t.stop_loss_price) || 1;
      const posFrac = t.direction === "LONG"
        ? Math.max(0.03, Math.min(0.97, (m.nowPx - t.stop_loss_price) / span))
        : Math.max(0.03, Math.min(0.97, (t.stop_loss_price - m.nowPx) / span));

      const card = document.createElement("article");
      card.className = "tcard";
      card.innerHTML = `
        <div class="t-head">
          <div>
            <div class="t-title">
              <span>${FRIENDLY_NAME[t.ticker] || t.ticker}</span>
              <span class="pill ${t.direction === "LONG" ? "pill-long" : "pill-short"}">${t.direction} ${t.leverage}x</span>
              <span class="muted mono" style="font-size:11.5px;">Council ${t.approve_count}/5</span>
            </div>
            <div class="muted" style="font-size:11.5px;margin-top:2px;">${t.ticker} · Placed ${t.placed_at_cet}</div>
          </div>
          <div class="t-pnl">
            <div class="t-pnl-chf mono ${cls}">${fmtChf(m.pnlChf, true)}</div>
            <div class="t-pnl-sub mono ${cls}">${m.roePct >= 0 ? "+" : ""}${m.roePct.toFixed(2)}% ROE</div>
          </div>
        </div>

        <div class="t-grid">
          <div>
            <div class="tg-lbl">Put In</div>
            <div class="tg-val mono">${t.allocation_chf.toFixed(0)} CHF</div>
            <div class="tg-sub mono">${t.weight_pct}% of budget (${t.notional_chf.toLocaleString()} notional)</div>
          </div>
          <div>
            <div class="tg-lbl">Entry → Now</div>
            <div class="tg-val mono">${fmtPx(t.entry_price, t.ticker)} → <span class="${cls}">${fmtPx(m.nowPx, t.ticker)}</span></div>
            <div class="tg-sub mono ${cls}">${m.spotPct >= 0 ? "+" : ""}${m.spotPct.toFixed(2)}% move</div>
          </div>
          <div>
            <div class="tg-lbl">Expected Out</div>
            <div class="tg-val mono">${t.planned_exit_time_cet}</div>
            <div class="tg-sub mono warn" data-cd="${t.trade_id}">${countdown(t.planned_exit_time_utc)} · (${t.duration_label})</div>
          </div>
        </div>

        <div class="t-why">
          <strong>Why:</strong> ${PLAIN_WHY[t.trade_id] || t.why_thesis}
        </div>

        <div>
          <div class="track-labels mono">
            <span class="neg">Stop ${fmtPx(t.stop_loss_price, t.ticker)} (${t.max_loss_chf} CHF)</span>
            <span class="muted">Entry ${fmtPx(t.entry_price, t.ticker)}</span>
            <span class="pos">Target ${fmtPx(t.tp2_price, t.ticker)} (+${t.tp2_profit_chf} CHF)</span>
          </div>
          <div class="track-bar">
            <div class="track-dot" style="left:${(posFrac * 100).toFixed(1)}%;"></div>
          </div>
        </div>

        <details class="t-more">
          <summary>More details: full TP1 / TP2 / TP3 ladder &amp; exit rules</summary>
          <div class="t-more-body">
            <div><strong>Take-Profit Ladder:</strong> TP1 <span class="mono pos">${fmtPx(t.tp1_price, t.ticker)}</span> (+${t.tp1_profit_chf} CHF) · TP2 <span class="mono pos">${fmtPx(t.tp2_price, t.ticker)}</span> (+${t.tp2_profit_chf} CHF) · TP3 <span class="mono pos">${fmtPx(t.tp3_price, t.ticker)}</span> (+${t.tp3_profit_chf} CHF)</div>
            <div><strong>Safety Buffer:</strong> Hard stop at ${t.stop_distance_pct}% sits ${t.liquidation_buffer_ratio}x safely away from liquidation (${t.approx_liquidation_pct}%).</div>
            <div><strong>Rule:</strong> ${t.trailing_stop_rule}</div>
          </div>
        </details>
      `;
      listEl.appendChild(card);
    });

    const equity = 5000 + totalPnl;
    const totPct = (totalPnl / 5000) * 100;
    const xMult = equity / 5000;
    const cls = totalPnl >= 0 ? "pos" : "neg";

    document.getElementById("hero-equity").textContent = fmtChf(equity);
    const deltaEl = document.getElementById("hero-delta");
    deltaEl.textContent = `${fmtChf(totalPnl, true)} (${totPct >= 0 ? "+" : ""}${totPct.toFixed(2)}%) · ${xMult.toFixed(3)}x`;
    deltaEl.className = "hero-delta mono " + cls;

    const scenGrid = document.getElementById("scen-grid");
    const keep = [
      { lbl: "All Stops Hit", s: PORT.scenarios[0] },
      { lbl: "Base Target", s: PORT.scenarios[2] },
      { lbl: "Bull Target", s: PORT.scenarios[3] },
      { lbl: "Best Case (TP3)", s: PORT.scenarios[4] },
    ];
    scenGrid.innerHTML = keep.map(({ lbl, s }) => {
      const sc = s.net_pnl_chf >= 0 ? "pos" : "neg";
      return `
        <div class="scen-box">
          <div class="scen-lbl">${lbl}</div>
          <div class="scen-val mono ${sc}">${Math.round(s.ending_equity_chf).toLocaleString()} CHF</div>
          <div class="scen-x mono ${sc}">${s.x_multiple.toFixed(2)}x (${s.roas_pct >= 0 ? "+" : ""}${s.roas_pct}%)</div>
        </div>
      `;
    }).join("");
  }

  function tickCountdowns() {
    TRADES.forEach((t) => {
      document.querySelectorAll(`[data-cd="${t.trade_id}"]`).forEach((el) => {
        el.textContent = `${countdown(t.planned_exit_time_utc)} · (${t.duration_label})`;
      });
    });
  }

  async function refresh() {
    const lbl = document.getElementById("live-lbl");
    lbl.textContent = "SYNC...";
    let ok = false;

    try {
      const r = await fetch("/api/live-prices", { cache: "no-store" });
      if (r.ok) {
        const j = await r.json();
        if (j && j.prices) {
          Object.assign(livePrices, j.prices);
          updatedUtc = j.updated_utc;
          feedLabel = "Local Live";
          ok = true;
        }
      }
    } catch (_) {}

    if (!ok) {
      try {
        const r = await fetch("./live_prices.json", { cache: "no-store" });
        if (r.ok) {
          const j = await r.json();
          if (j && j.prices) {
            Object.assign(livePrices, j.prices);
            updatedUtc = j.updated_utc || updatedUtc;
            feedLabel = "GitHub Live";
            ok = true;
          }
        }
      } catch (_) {}

      try {
        const fxR = await fetch("https://api.frankfurter.dev/v1/latest?base=CHF&symbols=USD,JPY", { cache: "no-store" });
        if (fxR.ok) {
          const fx = await fxR.json();
          if (fx.rates && fx.rates.USD) {
            livePrices["USDCHF=X"] = Number((1 / fx.rates.USD).toFixed(5));
            if (fx.rates.JPY) livePrices["USDJPY=X"] = Number((fx.rates.JPY / fx.rates.USD).toFixed(3));
            updatedUtc = new Date().toISOString();
            feedLabel = ok ? "GH + FX Live" : "FX Live";
            ok = true;
          }
        }
      } catch (_) {}
    }

    lbl.textContent = ok ? "LIVE · 30s" : "SNAPSHOT";
    document.getElementById("feed-status").textContent = feedLabel;
    document.getElementById("last-sync").textContent = "Updated: " + new Date(updatedUtc).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    render();
  }

  document.getElementById("btn-refresh").addEventListener("click", refresh);
  render();
  refresh();
  setInterval(tickCountdowns, 1000);
  setInterval(refresh, 30000);
})();
