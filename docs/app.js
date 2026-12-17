(function () {
  "use strict";

  const DATA = window.SWARM_DATA;
  if (!DATA) {
    document.body.innerHTML = "<p style='padding:24px;color:#fff;'>Missing portfolio_bundle.js</p>";
    return;
  }

  const PORT = DATA.portfolio;
  const TRADES = PORT.active_virtual_trades;
  const AGENTS = DATA.roster_agents || [];
  const AGENT_BY_ID = Object.fromEntries(AGENTS.map((a) => [a.id, a]));
  const COUNCIL = DATA.roster_council || [];
  const AGENT_REPORTS = DATA.agent_reports || {};
  const COUNCIL_REPORTS = DATA.council_reports || {};
  const PLACED_MS = Date.parse(PORT.generated_utc);

  const APPROVED_BY_AGENT = new Set();
  TRADES.forEach((t) => (t.supporting_agents || []).forEach((a) => APPROVED_BY_AGENT.add(a.id)));

  const FRIENDLY_NAME = {
    "BZ=F": "Brent Crude Oil",
    "USDCHF=X": "USD / CHF",
    "USDJPY=X": "USD / JPY",
    "NG=F": "Natural Gas",
  };
  const PLAIN_WHY = {
    "T04": "Brent rose Dec 17–24 in 5 of the last 5 years (+4.3% avg) and sits oversold with Strait of Hormuz tanker-risk premium.",
    "T02": "USD/CHF is stretched overbought (RSI2 94.8) while USD weakens 80% of the time in Dec 17–24 — plus Swiss safe-haven inflows.",
    "T01": "USD/JPY sits at 162+ Japan intervention levels right before tomorrow's BoJ rate meeting (Dec 18). Fast 43h sprint, out before weekend.",
    "T14": "Natural Gas is our #1 seasonal gainer (+5.4% avg Dec 17–24), driven by cold weather, LNG exports, and <60% EU gas storage.",
  };
  const OPTIONAL_OUT_NOTE = {
    "T04": "Take 40% profit at TP1; trim 35% before Fri Dec 18 21:00 CET weekend.",
    "T02": "Take 40% profit at TP1 & move stop to breakeven (0.8725).",
    "T01": "Fast BoJ spike exit: book 40% at 160.88 or close full if BoJ stays dovish.",
    "T14": "Optional early out on today's 16:30 CET EIA draw spike above 4.15.",
  };

  let livePrices = {};
  let perTradeIntraday = {};
  let equityHistory = [
    { t_utc: PORT.generated_utc, t_cet: "17 Dec 02:12", equity_chf: 5000.0, pnl_chf: 0.0 },
  ];
  let updatedUtc = PORT.generated_utc;
  let feedLabel = "Snapshot";
  let graphScale = "zoom";
  let hasPreloadedLive = false;
  let isRefreshing = false;
  let journalData = window.TRADE_JOURNAL || null;

  function showError(msg) {
    const el = document.getElementById("error-banner");
    if (!el) return;
    if (!msg) {
      el.style.display = "none";
      el.textContent = "";
    } else {
      el.style.display = "block";
      el.textContent = msg;
    }
  }

  function applyLivePayload(j, label) {
    if (!j || !j.prices) return false;
    Object.assign(livePrices, j.prices);
    if (j.per_trade_intraday) perTradeIntraday = j.per_trade_intraday;
    if (Array.isArray(j.equity_history) && j.equity_history.length >= 2) equityHistory = j.equity_history;
    if (j.updated_utc) updatedUtc = j.updated_utc;
    if (label) feedLabel = label;
    return true;
  }

  function updateSyncMeta(liveOk) {
    const lbl = document.getElementById("live-lbl");
    if (lbl) {
      lbl.textContent = liveOk ? "LIVE · 30s" : (hasPreloadedLive ? "LIVE SNAPSHOT" : "SNAPSHOT");
    }
    const syncEl = document.getElementById("last-sync");
    if (syncEl) {
      const dt = new Date(updatedUtc);
      syncEl.textContent = "Updated: " + (Number.isNaN(dt.getTime())
        ? "--"
        : dt.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    }
  }

  if (window.LIVE_PRICES_DATA) {
    hasPreloadedLive = applyLivePayload(window.LIVE_PRICES_DATA, "Live 5m Feed");
  }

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

  function elapsedText() {
    const sec = Math.max(0, Math.floor((Date.now() - PLACED_MS) / 1000));
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return (d > 0 ? `${d}d ` : "") + `${h}h ${String(m).padStart(2, "0")}m`;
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

  function setActiveView(view) {
    const safeView = (view === "people" || view === "notes") ? view : "trades";
    document.querySelectorAll("#main-tabs .mtab").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-view") === safeView);
    });
    document.querySelectorAll(".tab-view").forEach((v) => {
      v.classList.toggle("active", v.id === "view-" + safeView);
    });
    try {
      const targetHash = "#" + safeView;
      if (window.location.hash !== targetHash && window.history && window.history.replaceState) {
        window.history.replaceState(null, "", targetHash);
      }
    } catch (_) {}
  }

  function switchToPerson(personId) {
    setActiveView("people");
    if (String(personId || "").startsWith("A")) {
      const sEl = document.getElementById("p-search");
      const dEl = document.getElementById("p-div");
      const stEl = document.getElementById("p-status");
      if (sEl) sEl.value = "";
      if (dEl) dEl.value = "all";
      if (stEl) stEl.value = "all";
      renderPeople();
    }
    setTimeout(() => {
      document.querySelectorAll(".pcard.highlight").forEach((el) => el.classList.remove("highlight"));
      const target = document.getElementById("person-" + personId);
      if (target) {
        target.classList.add("highlight");
        target.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }, 40);
  }

  function tradeMetrics(t) {
    const nowPx = livePrices[t.ticker] !== undefined ? Number(livePrices[t.ticker]) : Number(t.live_price || t.entry_price);
    const entry = Number(t.entry_price);
    const dir = t.direction === "LONG" ? 1 : -1;
    const spotPct = ((nowPx - entry) / entry) * 100 * dir;
    const roePct = Math.max(-99.5, spotPct * Number(t.leverage));
    const pnlChf = (Number(t.allocation_chf) * roePct) / 100;
    const distStopPct = dir === 1 ? ((nowPx - t.stop_loss_price) / nowPx) * 100 : ((t.stop_loss_price - nowPx) / nowPx) * 100;
    const distTp1Pct = dir === 1 ? ((t.tp1_price - nowPx) / nowPx) * 100 : ((nowPx - t.tp1_price) / nowPx) * 100;
    return { nowPx, spotPct, roePct, pnlChf, distStopPct, distTp1Pct };
  }

  function renderSparkline(ticker, isPos) {
    const info = perTradeIntraday[ticker];
    const pts = (info && info.sparkline && info.sparkline.length >= 2) ? info.sparkline : null;
    if (!pts) return `<svg viewBox="0 0 92 34" class="spark-box"><line x1="2" y1="17" x2="90" y2="17" stroke="rgba(255,255,255,0.18)" stroke-dasharray="2,2"/></svg>`;
    const mn = Math.min(...pts), mx = Math.max(...pts), rng = Math.max(1e-9, mx - mn);
    const coords = pts.map((v, i) => `${(3 + (i / (pts.length - 1)) * 86).toFixed(1)},${(30 - ((v - mn) / rng) * 26).toFixed(1)}`).join(" ");
    const col = isPos ? "#34d399" : "#f43f5e";
    const last = coords.split(" ").pop().split(",");
    return `<svg viewBox="0 0 92 34" class="spark-box"><polyline fill="none" stroke="${col}" stroke-width="2" stroke-linejoin="round" points="${coords}"/><circle cx="${last[0]}" cy="${last[1]}" r="2.7" fill="${col}"/></svg>`;
  }

  function renderEquityGraph(liveEquity) {
    const box = document.getElementById("live-equity-chart");
    if (!box) return;
    const hist = equityHistory.length >= 2 ? equityHistory : [
      { t_cet: "17 Dec 02:12", equity_chf: 5000.0 },
      { t_cet: "Now", equity_chf: liveEquity },
    ];
    const W = 740, H = 200, padL = 56, padR = 22, padT = 18, padB = 26;
    const eqVals = hist.map((p) => Number(p.equity_chf));
    const optionalAllTp1 = 5000 + TRADES.reduce((s, t) => s + t.tp1_profit_chf, 0);
    const goodLadder = 5000 + TRADES.reduce((s, t) => s + t.blended_ladder_profit_chf, 0);
    const worstStops = 5000 + TRADES.reduce((s, t) => s + t.max_loss_chf, 0);

    let minY, maxY;
    if (graphScale === "targets") {
      minY = Math.floor((Math.min(worstStops, ...eqVals) - 80) / 100) * 100;
      maxY = Math.ceil((Math.max(goodLadder, ...eqVals) + 100) / 100) * 100;
    } else {
      const lo = Math.min(5000, ...eqVals), hi = Math.max(5000, ...eqVals);
      const pad = Math.max(40, (hi - lo) * 0.25);
      minY = lo - pad; maxY = hi + pad;
    }

    const xFor = (i) => padL + (i / Math.max(1, hist.length - 1)) * (W - padL - padR);
    const yFor = (v) => H - padB - ((v - minY) / Math.max(1, maxY - minY)) * (H - padT - padB);

    let svg = "";
    for (let k = 0; k <= 3; k++) {
      const v = minY + ((maxY - minY) * k) / 3, y = yFor(v);
      svg += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="rgba(255,255,255,0.06)" stroke-dasharray="3,3"/>`;
      svg += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="#68758d" font-size="10.5" font-family="monospace">${v.toFixed(0)}</text>`;
    }

    const y5k = yFor(5000);
    if (y5k >= padT && y5k <= H - padB) {
      svg += `<line x1="${padL}" y1="${y5k.toFixed(1)}" x2="${W - padR}" y2="${y5k.toFixed(1)}" stroke="rgba(255,255,255,0.28)" stroke-dasharray="4,4"/>`;
      svg += `<text x="${W - padR}" y="${(y5k - 4).toFixed(1)}" text-anchor="end" fill="#9aa6be" font-size="10" font-family="monospace">Start 5,000</text>`;
    }

    if (graphScale === "targets") {
      [
        { val: worstStops, lbl: `Worst Case ${worstStops.toFixed(0)}`, col: "#f43f5e" },
        { val: optionalAllTp1, lbl: `Optional Out (All TP1) ${optionalAllTp1.toFixed(0)}`, col: "#f59e0b" },
        { val: goodLadder, lbl: `Good Out (Ladder) ${goodLadder.toFixed(0)}`, col: "#10b981" },
      ].forEach((g) => {
        const y = yFor(g.val);
        svg += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="${g.col}" stroke-opacity="0.55" stroke-dasharray="5,4"/>`;
        svg += `<text x="${padL + 6}" y="${(y - 4).toFixed(1)}" fill="${g.col}" font-size="10" font-family="monospace">${g.lbl}</text>`;
      });
    }

    const isGreen = liveEquity >= 5000;
    const strokeCol = isGreen ? "#34d399" : "#f43f5e";
    const gradId = isGreen ? "eqGradPos" : "eqGradNeg";
    const pts = hist.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.equity_chf).toFixed(1)}`);
    const baseLineY = Math.min(H - padB, Math.max(padT, yFor(5000)));
    const areaPts = `${xFor(0).toFixed(1)},${baseLineY.toFixed(1)} ` + pts.join(" ") + ` ${xFor(hist.length - 1).toFixed(1)},${baseLineY.toFixed(1)}`;

    svg += `
      <defs>
        <linearGradient id="eqGradPos" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#10b981" stop-opacity="0.32"/><stop offset="100%" stop-color="#10b981" stop-opacity="0.02"/></linearGradient>
        <linearGradient id="eqGradNeg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#f43f5e" stop-opacity="0.28"/><stop offset="100%" stop-color="#f43f5e" stop-opacity="0.02"/></linearGradient>
      </defs>
      <polygon points="${areaPts}" fill="url(#${gradId})"/>
      <polyline fill="none" stroke="${strokeCol}" stroke-width="2.5" stroke-linejoin="round" points="${pts.join(" ")}"/>
    `;
    const lx = xFor(hist.length - 1), ly = yFor(hist[hist.length - 1].equity_chf);
    svg += `<circle cx="${lx.toFixed(1)}" cy="${ly.toFixed(1)}" r="8" fill="${strokeCol}" fill-opacity="0.22"/>`;
    svg += `<circle cx="${lx.toFixed(1)}" cy="${ly.toFixed(1)}" r="4" fill="${strokeCol}" stroke="#090b10" stroke-width="1.5"/>`;

    const idxs = [0, Math.floor((hist.length - 1) / 2), hist.length - 1];
    [...new Set(idxs)].forEach((i) => {
      const anchor = i === 0 ? "start" : i === hist.length - 1 ? "end" : "middle";
      svg += `<text x="${xFor(i).toFixed(1)}" y="${H - 6}" text-anchor="${anchor}" fill="#7c8aa3" font-size="10.5" font-family="monospace">${hist[i].t_cet || ""}</text>`;
    });

    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;display:block;">${svg}</svg>`;
  }

  function renderTradesView() {
    try {
      let totalPnl = 0;
      const computed = TRADES.map((t) => {
        const m = tradeMetrics(t);
        totalPnl += m.pnlChf;
        return { t, m };
      });

      const equity = 5000 + totalPnl;
      const totPct = (totalPnl / 5000) * 100;
      const xMult = equity / 5000;
      const cls = totalPnl >= 0 ? "pos" : "neg";

      const heroEq = document.getElementById("hero-equity");
      if (heroEq) heroEq.textContent = fmtChf(equity);
      const deltaEl = document.getElementById("hero-delta");
      if (deltaEl) {
        deltaEl.textContent = `${fmtChf(totalPnl, true)} (${totPct >= 0 ? "+" : ""}${totPct.toFixed(2)}%) · ${xMult.toFixed(3)}x`;
        deltaEl.className = "hero-delta mono " + cls;
      }

      renderEquityGraph(equity);

      const greens = computed.filter((x) => x.m.pnlChf >= 0).length;
      const reds = computed.length - greens;
      const slHits = TRADES.filter((t) => (perTradeIntraday[t.ticker] || {}).sl_hit).length;
      const tp1Hits = TRADES.filter((t) => (perTradeIntraday[t.ticker] || {}).tp1_hit).length;
      const eqSeries = equityHistory.map((p) => Number(p.equity_chf));
      const peakEq = Math.max(equity, ...eqSeries);
      const lowEq = Math.min(equity, ...eqSeries);
      const sortedPnl = [...computed].sort((a, b) => b.m.pnlChf - a.m.pnlChf);
      const best = sortedPnl[0], lag = sortedPnl[sortedPnl.length - 1];
      const closestTp1 = [...computed].sort((a, b) => a.m.distTp1Pct - b.m.distTp1Pct)[0];
      const closestStop = [...computed].sort((a, b) => a.m.distStopPct - b.m.distStopPct)[0];
      const sortedExits = [...TRADES].sort((a, b) => Date.parse(a.planned_exit_time_utc) - Date.parse(b.planned_exit_time_utc));
      const nextOut = sortedExits.find((t) => Date.parse(t.planned_exit_time_utc) > Date.now()) || sortedExits[0];

      const statsEl = document.getElementById("standing-stats");
      if (statsEl && best && lag && closestTp1 && closestStop && nextOut) {
        statsEl.innerHTML = `
          <div class="stat-tile"><div class="st-lbl">Time Active · Next Out</div><div class="st-val mono" id="stat-elapsed">${elapsedText()}</div><div class="st-sub mono warn">Next: ${nextOut.trade_id} (${countdown(nextOut.planned_exit_time_utc)})</div></div>
          <div class="stat-tile"><div class="st-lbl">Positions Standing</div><div class="st-val mono"><span class="pos">${greens} Green</span> · <span class="${reds ? "neg" : "muted"}">${reds} Red</span></div><div class="st-sub mono">Stops Hit: ${slHits} · TP1 Hit: ${tp1Hits}</div></div>
          <div class="stat-tile"><div class="st-lbl">Intraday Peak / Low</div><div class="st-val mono"><span class="pos">${peakEq.toFixed(0)}</span> / <span class="muted">${lowEq.toFixed(0)} CHF</span></div><div class="st-sub mono">Peak +${(peakEq - 5000).toFixed(2)} CHF since 02:12</div></div>
          <div class="stat-tile"><div class="st-lbl">Best / Lagging Now</div><div class="st-val mono"><span class="pos">${best.t.ticker} (${fmtChf(best.m.pnlChf, true)})</span></div><div class="st-sub mono ${lag.m.pnlChf >= 0 ? "pos" : "neg"}">Lag: ${lag.t.ticker} (${fmtChf(lag.m.pnlChf, true)})</div></div>
          <div class="stat-tile"><div class="st-lbl">Closest Exit Trigger</div><div class="st-val mono warn">${closestTp1.t.ticker} ${closestTp1.m.distTp1Pct.toFixed(2)}% to TP1</div><div class="st-sub mono">Tightest Stop: ${closestStop.t.ticker} (${closestStop.m.distStopPct.toFixed(2)}% away)</div></div>
          <div class="stat-tile"><div class="st-lbl">Book &amp; Feed</div><div class="st-val mono">5,000 → 33,500 CHF (6.7x)</div><div class="st-sub mono">${feedLabel} · CHF/USD ${Number(PORT.fx_chf_usd).toFixed(4)}</div></div>
        `;
      }

      const optionalAllTp1Pnl = TRADES.reduce((s, t) => s + t.tp1_profit_chf, 0);
      const optionalAllTp1Eq = 5000 + optionalAllTp1Pnl;
      const guides = [
        { cls: "worst", tag: "Worst Case (All Stops)", tagCls: "neg", eq: PORT.scenarios[0].ending_equity_chf, pnl: PORT.scenarios[0].net_pnl_chf, x: PORT.scenarios[0].x_multiple, desc: "All 4 hard stops hit. Protected 4.5x–16.5x above liquidation." },
        { cls: "optional", tag: "Optional Out (Early TP1)", tagCls: "warn", eq: optionalAllTp1Eq, pnl: optionalAllTp1Pnl, x: optionalAllTp1Eq / 5000, desc: "Bank quick profits if all 4 reach TP1 early & trail stops to breakeven." },
        { cls: "good", tag: "Good Out (Blended Ladder)", tagCls: "pos", eq: PORT.scenarios[3].ending_equity_chf, pnl: PORT.scenarios[3].net_pnl_chf, x: PORT.scenarios[3].x_multiple, desc: "40% TP1 / 35% TP2 / 25% TP3 fills across all 4 trades by Dec 23." },
        { cls: "best", tag: "Best Case (Full TP3)", tagCls: "pos", eq: PORT.scenarios[4].ending_equity_chf, pnl: PORT.scenarios[4].net_pnl_chf, x: PORT.scenarios[4].x_multiple, desc: "All 4 hit max TP3 targets before Dec 24 holiday cutoff." },
      ];
      const guideEl = document.getElementById("exit-guide-grid");
      if (guideEl) {
        guideEl.innerHTML = guides.map((g) => `
          <div class="eg-box ${g.cls}">
            <div class="eg-tag ${g.tagCls}">${g.tag}</div>
            <div class="eg-val mono ${g.pnl >= 0 ? "pos" : "neg"}">${g.eq.toLocaleString("en-CH", { maximumFractionDigits: 0 })} CHF</div>
            <div class="eg-x mono ${g.pnl >= 0 ? "pos" : "neg"}">${fmtChf(g.pnl, true)} · ${g.x.toFixed(2)}x</div>
            <div class="eg-desc">${g.desc}</div>
          </div>
        `).join("");
      }

      const listEl = document.getElementById("trades-list");
      if (listEl) {
        listEl.innerHTML = "";
        computed.forEach(({ t, m }) => {
          const c = m.pnlChf >= 0 ? "pos" : "neg";
          const intra = perTradeIntraday[t.ticker] || {};
          const loHi = (intra.low_since_entry && intra.high_since_entry)
            ? `Range: ${fmtPx(intra.low_since_entry, t.ticker)} – ${fmtPx(intra.high_since_entry, t.ticker)}`
            : `ATR stop ${t.stop_distance_pct}%`;

          const span = Math.abs(t.tp2_price - t.stop_loss_price) || 1;
          const posFrac = t.direction === "LONG"
            ? Math.max(0.03, Math.min(0.97, (m.nowPx - t.stop_loss_price) / span))
            : Math.max(0.03, Math.min(0.97, (t.stop_loss_price - m.nowPx) / span));

          const pitchChips = (t.supporting_agents || []).map((a) =>
            `<button class="pchip" data-person="${a.id}">${a.id} ${a.name}</button>`
          ).join("");

          const voteChips = (t.council_votes || []).map((v) => {
            const isYes = v.vote === "APPROVE";
            const shortName = String(v.name || v.council_id).replace("Dr. ", "").replace("Marcus 'Iron-Tape' ", "Marcus ").split(" ")[0];
            return `<button class="pchip ${isYes ? "yes" : "no"}" data-person="${v.council_id}">${v.council_id} ${shortName} ${isYes ? "✓" : "✗"} ${v.score}</button>`;
          }).join("");

          const card = document.createElement("article");
          card.className = "tcard";
          card.innerHTML = `
            <div class="t-head">
              <div class="t-left">
                <div class="t-title">
                  <span>${FRIENDLY_NAME[t.ticker] || t.ticker}</span>
                  <span class="pill ${t.direction === "LONG" ? "pill-long" : "pill-short"}">${t.direction} ${t.leverage}x</span>
                  <span class="muted mono" style="font-size:11px;">Council ${t.approve_count}/5</span>
                </div>
                <div class="muted" style="font-size:11.5px;">${t.ticker} · Placed ${t.placed_at_cet}</div>
              </div>
              <div class="t-right">
                ${renderSparkline(t.ticker, m.pnlChf >= 0)}
                <div class="t-pnl">
                  <div class="t-pnl-chf mono ${c}">${fmtChf(m.pnlChf, true)}</div>
                  <div class="t-pnl-sub mono ${c}">${m.roePct >= 0 ? "+" : ""}${m.roePct.toFixed(2)}% ROE</div>
                </div>
              </div>
            </div>

            <div class="t-grid">
              <div><div class="tg-lbl">Put In</div><div class="tg-val mono">${t.allocation_chf.toFixed(0)} CHF</div><div class="tg-sub mono">${t.weight_pct}% (${t.notional_chf.toLocaleString()} notional)</div></div>
              <div><div class="tg-lbl">Entry → Live Now</div><div class="tg-val mono">${fmtPx(t.entry_price, t.ticker)} → <span class="${c}">${fmtPx(m.nowPx, t.ticker)}</span></div><div class="tg-sub mono">${loHi}</div></div>
              <div><div class="tg-lbl">Expected Out</div><div class="tg-val mono">${t.planned_exit_time_cet}</div><div class="tg-sub mono warn" data-cd="${t.trade_id}">${countdown(t.planned_exit_time_utc)} · (${t.duration_label})</div></div>
            </div>

            <div class="t-exits">
              <div class="tex-box"><div class="tex-lbl neg">Worst Case (Stop)</div><div class="tex-px mono neg">${fmtPx(t.stop_loss_price, t.ticker)} (${t.max_loss_chf} CHF)</div><div class="tex-sub mono">${m.distStopPct.toFixed(2)}% buffer left</div></div>
              <div class="tex-box"><div class="tex-lbl warn">Optional Out (TP1)</div><div class="tex-px mono warn">${fmtPx(t.tp1_price, t.ticker)} (+${t.tp1_profit_chf} CHF)</div><div class="tex-sub">${m.distTp1Pct <= 0 ? "TP1 Reached!" : m.distTp1Pct.toFixed(2) + "% away · " + (OPTIONAL_OUT_NOTE[t.trade_id] || "")}</div></div>
              <div class="tex-box"><div class="tex-lbl pos">Good Out (TP2 → TP3)</div><div class="tex-px mono pos">${fmtPx(t.tp2_price, t.ticker)} → ${fmtPx(t.tp3_price, t.ticker)}</div><div class="tex-sub mono">+${t.tp2_profit_chf} to +${t.tp3_profit_chf} CHF (+${t.blended_ladder_profit_chf} blend)</div></div>
            </div>

            <div class="t-why"><strong>Why:</strong> ${PLAIN_WHY[t.trade_id] || t.why_thesis}</div>

            <!-- Who Made This Decision -->
            <div class="who-box">
              <div class="who-row"><span class="who-lbl">Pitched By:</span> ${pitchChips}</div>
              <div class="who-row"><span class="who-lbl">Council Vote:</span> ${voteChips}</div>
            </div>

            <div>
              <div class="track-labels mono"><span class="neg">Stop ${fmtPx(t.stop_loss_price, t.ticker)}</span><span class="muted">Entry ${fmtPx(t.entry_price, t.ticker)}</span><span class="warn">Optional ${fmtPx(t.tp1_price, t.ticker)}</span><span class="pos">Good ${fmtPx(t.tp2_price, t.ticker)}</span></div>
              <div class="track-bar"><div class="track-dot" style="left:${(posFrac * 100).toFixed(1)}%;"></div></div>
            </div>

            <details class="t-more">
              <summary>See every Councilor's exact reason &amp; trailing rules</summary>
              <div class="t-more-body">
                <div><strong>Liquidation Safety:</strong> Stop at ${t.stop_distance_pct}% sits <strong>${t.liquidation_buffer_ratio}x safely inside</strong> forced liquidation (${t.approx_liquidation_pct}% / ${fmtPx(t.liquidation_price, t.ticker)}).</div>
                <div><strong>Trailing Rule:</strong> ${t.trailing_stop_rule}</div>
                ${(t.council_votes || []).map((v) => `
                  <div style="padding-top:5px;border-top:1px solid rgba(255,255,255,0.05);">
                    <strong class="${v.vote === "APPROVE" ? "pos" : "neg"}">${v.council_id} ${v.name} (${v.vote} · ${v.score}/10):</strong> ${v.critique}
                  </div>
                `).join("")}
              </div>
            </details>
          `;
          listEl.appendChild(card);
        });
      }

      // Vetoed 18 Graveyard Ledger
      const vetoEl = document.getElementById("veto-list");
      const rejected = PORT.rejected_graveyard || [];
      if (vetoEl) {
        vetoEl.innerHTML = rejected.map((r) => {
          const pitchList = (r.supporting_agent_ids || []).map((id) => {
            const ag = AGENT_BY_ID[id];
            return `<button class="pchip" data-person="${id}">${id}${ag ? " " + ag.name.split(" ")[0] : ""}</button>`;
          }).join("");
          const vChips = (r.council_votes || []).map((v) => {
            const isYes = v.vote === "APPROVE";
            return `<button class="pchip ${isYes ? "yes" : "no"}" data-person="${v.council_id}">${v.council_id} ${isYes ? "✓" : "✗"}</button>`;
          }).join("");
          return `
            <div class="veto-item">
              <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;">
                <strong>${r.trade_id} · ${r.direction} ${r.ticker} <span class="muted">(${r.title})</span></strong>
                <span class="pill pill-short">${r.approve_count}/5 REJECTED</span>
              </div>
              <div class="who-row"><span class="who-lbl">Pitched By:</span> ${pitchList}</div>
              <div class="who-row"><span class="who-lbl">Council Vote:</span> ${vChips}</div>
              <div class="muted">${r.rejection_summary}</div>
            </div>
          `;
        }).join("");
      }
    } catch (err) {
      console.error("renderTradesView error:", err);
      showError("Trades render error: " + (err && err.message ? err.message : String(err)));
    }
  }

  function renderPeople() {
    try {
      // 1. 5 Council Heads
      const stmtByCid = Object.fromEntries((PORT.council_opening_statements || []).map((s) => [s.council_id, s]));
      const councilGrid = document.getElementById("council-people-grid");
      if (councilGrid) {
        councilGrid.innerHTML = COUNCIL.map((c) => {
          const rep = COUNCIL_REPORTS[c.id] || {};
          const st = stmtByCid[c.id] || {};
          const approvedList = (rep.votes || []).filter((v) => v.vote === "APPROVE").map((v) => v.trade_id);
          return `
            <article class="pcard" id="person-${c.id}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                <div>
                  <strong style="font-size:15px;">${c.id} · ${c.name}</strong>
                  <div class="muted" style="font-size:11.5px;">Age ${c.age} · ${c.city} · ${c.title}</div>
                </div>
                <span class="pill pill-purple">${c.model}</span>
              </div>
              <div style="font-size:12px;"><strong>Decisions Made:</strong> <span class="pos">Approved ${approvedList.join(", ") || "None"}</span> · <span class="neg">Rejected ${st.rejections_cast || 0}</span></div>
              <div style="font-size:12px;"><strong>Family &amp; Life:</strong> <span class="muted">${c.family} ${c.life_and_hobbies}</span></div>
              <div style="font-size:12px;"><strong>Job &amp; History:</strong> <span class="muted">${c.day_job_and_history}</span></div>
              <div style="font-size:11.5px;" class="neg"><strong>Hardest Veto:</strong> ${st.hardest_veto || ""}</div>
            </article>
          `;
        }).join("");
      }

      // Populate Division dropdown once
      const divSel = document.getElementById("p-div");
      if (divSel && divSel.options.length === 1) {
        [...new Map(AGENTS.map((a) => [a.division_id, a.division])).entries()].forEach(([id, name]) => {
          const opt = document.createElement("option");
          opt.value = String(id);
          opt.textContent = `Div ${id}: ${name}`;
          divSel.appendChild(opt);
        });
      }

      const searchEl = document.getElementById("p-search");
      const statusEl = document.getElementById("p-status");
      const q = (searchEl && searchEl.value ? searchEl.value : "").toLowerCase();
      const df = divSel ? divSel.value : "all";
      const sf = statusEl ? statusEl.value : "all";

      const list = AGENTS.filter((a) => {
        const rep = AGENT_REPORTS[a.id] || {};
        const pt = rep.primary_trade_pitch || {};
        const isApp = APPROVED_BY_AGENT.has(a.id);
        if (df !== "all" && String(a.division_id) !== df) return false;
        if (sf === "approved" && !isApp) return false;
        if (sf === "rejected" && isApp) return false;
        if (q) {
          const hay = `${a.id} ${a.name} ${a.city} ${a.title} ${a.family} ${a.day_job_and_history} ${pt.ticker_or_pair} ${pt.title}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const countEl = document.getElementById("people-count");
      if (countEl) countEl.textContent = `${list.length} / ${AGENTS.length}`;
      const swarmGrid = document.getElementById("swarm-people-grid");
      if (swarmGrid) {
        swarmGrid.innerHTML = list.map((a) => {
          const rep = AGENT_REPORTS[a.id] || {};
          const pt = rep.primary_trade_pitch || {};
          const dir = String(pt.direction || "LONG").toUpperCase();
          const isApp = APPROVED_BY_AGENT.has(a.id);
          return `
            <article class="pcard" id="person-${a.id}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;">
                <div>
                  <strong>${a.id} · ${a.name} (${a.age})</strong>
                  <div class="muted" style="font-size:11.5px;">${a.city} · ${a.title}</div>
                </div>
                <span class="pill pill-blue">${a.model}</span>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
                <span class="pill ${dir === "LONG" ? "pill-long" : "pill-short"}">${dir} ${pt.ticker_or_pair || ""} @ ${pt.entry_price ?? "--"} (${pt.recommended_leverage || 1}x)</span>
                <span class="pill ${isApp ? "pill-long" : ""}" style="${isApp ? "" : "background:rgba(255,255,255,0.06);color:#8b97ae;"}">${isApp ? "LIVE IN PORTFOLIO" : "NOT SELECTED"}</span>
              </div>
              <div style="font-size:12px;"><strong>Family &amp; Life:</strong> <span class="muted">${a.family} ${a.life_and_hobbies}</span></div>
              <div style="font-size:12px;"><strong>Job:</strong> <span class="muted">${a.day_job_and_history}</span></div>
              <div style="font-size:11.5px;color:#cbd5e1;"><strong>Pitch Reason:</strong> ${(rep.market_regime_read || "").slice(0, 180)}</div>
            </article>
          `;
        }).join("");
      }
    } catch (err) {
      console.error("renderPeople error:", err);
      showError("People render error: " + (err && err.message ? err.message : String(err)));
    }
  }

  function renderNotesView() {
    try {
      const j = journalData;
      const lessonsEl = document.getElementById("lessons-grid");
      const activeEl = document.getElementById("scorecard-active");
      const rejEl = document.getElementById("scorecard-rejected");
      const notesEl = document.getElementById("journal-timeline");
      const metaEl = document.getElementById("journal-meta");
      if (!j) {
        if (lessonsEl) lessonsEl.innerHTML = "<div class='lcard next'><div class='lcard-title'>Notes Ready Soon</div><p class='muted' style='margin:0;font-size:12.5px;'>Waiting for first automatic journal save...</p></div>";
        return;
      }

      const lessons = j.next_week_lessons || {};
      const notes = j.timeline_notes || [];
      if (metaEl) metaEl.textContent = `Auto-saved: ${j.updated_cet || "--"} CET · ${notes.length} notes`;

      if (lessonsEl) {
        const cards = [
          { cls: "good", lbl: "What Is Working", titleCls: "pos", items: lessons.what_works || [] },
          { cls: "warn", lbl: "Watch Out For", titleCls: "warn", items: lessons.watch_out || [] },
          { cls: "next", lbl: "Rules For Next Week", titleCls: "", items: lessons.rules_for_next_week || [] },
        ];
        lessonsEl.innerHTML = cards.map((c) => `
          <div class="lcard ${c.cls}">
            <div class="lcard-title ${c.titleCls}">${c.lbl}</div>
            <ul>${c.items.map((txt) => `<li>${txt}</li>`).join("")}</ul>
          </div>
        `).join("");
      }

      const sc = j.scorecard || {};
      if (activeEl) {
        activeEl.innerHTML = (sc.active_calls || []).map((a) => {
          const pnlCls = a.pnl_chf >= 0 ? "pos" : "neg";
          return `
            <div class="score-row">
              <div class="score-top">
                <div><strong>${a.name}</strong> <span class="pill ${a.direction === "LONG" ? "pill-long" : "pill-short"}">${a.direction}</span> <span class="muted mono" style="font-size:11px;">${a.approve_count}/5 approved</span></div>
                <div class="mono ${pnlCls}" style="font-weight:700;">${fmtChf(a.pnl_chf, true)} · ${a.status_label}</div>
              </div>
              <div class="muted">${a.summary}</div>
              <div class="muted" style="font-size:11.5px;">Pitched by: ${(a.pitched_by || []).join(", ")}</div>
            </div>
          `;
        }).join("");
      }

      if (rejEl) {
        rejEl.innerHTML = (sc.rejected_check || []).map((r) => {
          const isGoodSkip = r.verdict.indexOf("Good Skip") !== -1;
          const isMissed = r.verdict.indexOf("Missed Gain") !== -1;
          const cls = isGoodSkip ? "pos" : (isMissed ? "warn" : "muted");
          const mv = (r.pct_move > 0 ? "+" : "") + Number(r.pct_move).toFixed(2) + "%";
          return `
            <div class="score-row">
              <div class="score-top">
                <div><strong>${r.name}</strong> <span class="pill ${r.direction === "LONG" ? "pill-long" : "pill-short"}">${r.direction}</span> <span class="muted mono" style="font-size:11px;">(${r.approve_count}/5 votes)</span></div>
                <div class="mono ${cls}" style="font-weight:700;">${mv} · ${r.verdict}</div>
              </div>
              <div class="muted" style="font-size:11.5px;">Skipped at ${r.ref_price} → Now ${r.live_price} · Pitched by: ${(r.pitched_by || []).join(", ")}</div>
            </div>
          `;
        }).join("");
      }

      if (notesEl) {
        const badgeLabel = { entry: "START", move: "BIG MOVE", milestone: "MILESTONE", checkpoint: "CHECK-IN" };
        notesEl.innerHTML = notes.map((n) => `
          <div class="note-item">
            <div class="note-head">
              <div><span class="note-badge ${n.kind || "checkpoint"}">${badgeLabel[n.kind] || "NOTE"}</span> <strong style="margin-left:6px;">${n.title}</strong></div>
              <span class="mono muted" style="font-size:11px;">${n.t_cet || ""} CET</span>
            </div>
            <div class="note-body">${n.body}</div>
          </div>
        `).join("");
      }
    } catch (err) {
      console.error("renderNotesView error:", err);
      showError("Notes render error: " + (err && err.message ? err.message : String(err)));
    }
  }

  function tickTimers() {
    const elEl = document.getElementById("stat-elapsed");
    if (elEl) elEl.textContent = elapsedText();
    TRADES.forEach((t) => {
      document.querySelectorAll(`[data-cd="${t.trade_id}"]`).forEach((el) => {
        el.textContent = `${countdown(t.planned_exit_time_utc)} · (${t.duration_label})`;
      });
    });
  }

  async function fetchJsonWithTimeout(url, timeoutMs = 6000) {
    const hasAbort = typeof AbortController !== "undefined";
    const ctrl = hasAbort ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const resp = await fetch(url, {
        cache: "no-store",
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (!resp.ok) return null;
      return await resp.json();
    } catch (_) {
      return null;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  async function refresh() {
    if (isRefreshing) return;
    isRefreshing = true;
    const lbl = document.getElementById("live-lbl");
    if (lbl) lbl.textContent = "SYNC...";
    let ok = false;

    try {
      const proto = window.location.protocol;
      const host = window.location.hostname;
      const isLocalServer = (proto === "http:" || proto === "https:") && (host === "127.0.0.1" || host === "localhost");
      const isFile = proto === "file:";

      if (isLocalServer) {
        const [j, jr] = await Promise.all([
          fetchJsonWithTimeout("/api/live-prices?t=" + Date.now(), 6000),
          fetchJsonWithTimeout("/api/trade-journal?t=" + Date.now(), 6000),
        ]);
        ok = applyLivePayload(j, "Localhost 5m Live");
        if (jr && jr.timeline_notes) journalData = jr;
      } else if (isFile) {
        const [j, jr] = await Promise.all([
          fetchJsonWithTimeout("http://127.0.0.1:8765/api/live-prices?t=" + Date.now(), 3000),
          fetchJsonWithTimeout("http://127.0.0.1:8765/api/trade-journal?t=" + Date.now(), 3000),
        ]);
        ok = applyLivePayload(j, "Localhost 5m Live");
        if (jr && jr.timeline_notes) journalData = jr;
      } else {
        const [j, jr] = await Promise.all([
          fetchJsonWithTimeout("./live_prices.json?t=" + Date.now(), 6000),
          fetchJsonWithTimeout("./trade_journal.json?t=" + Date.now(), 6000),
        ]);
        ok = applyLivePayload(j, "GitHub 5m Live");
        if (jr && jr.timeline_notes) journalData = jr;
      }

      if (livePrices["USDCHF=X"] === undefined || livePrices["USDJPY=X"] === undefined) {
        const fx = await fetchJsonWithTimeout("https://api.frankfurter.dev/v1/latest?base=CHF&symbols=USD,JPY", 5000);
        if (fx && fx.rates && fx.rates.USD) {
          if (livePrices["USDCHF=X"] === undefined) livePrices["USDCHF=X"] = Number((1 / fx.rates.USD).toFixed(5));
          if (livePrices["USDJPY=X"] === undefined && fx.rates.JPY) livePrices["USDJPY=X"] = Number((fx.rates.JPY / fx.rates.USD).toFixed(3));
          if (!ok) updatedUtc = new Date().toISOString();
          ok = true;
        }
      }
    } catch (err) {
      console.error("refresh error:", err);
    } finally {
      isRefreshing = false;
      updateSyncMeta(ok);
      renderTradesView();
      renderNotesView();
    }
  }

  document.querySelectorAll("#main-tabs .mtab").forEach((btn) => {
    btn.addEventListener("click", () => {
      setActiveView(btn.getAttribute("data-view"));
    });
  });

  window.addEventListener("hashchange", () => {
    if (window.location.hash === "#people") setActiveView("people");
    else if (window.location.hash === "#notes") setActiveView("notes");
    else if (window.location.hash === "#trades") setActiveView("trades");
  });

  const viewTradesEl = document.getElementById("view-trades");
  if (viewTradesEl) {
    viewTradesEl.addEventListener("click", (e) => {
      const chip = e.target && e.target.closest ? e.target.closest("[data-person]") : null;
      if (!chip) return;
      e.stopPropagation();
      switchToPerson(chip.getAttribute("data-person"));
    });
  }

  document.querySelectorAll("#graph-scale-pills .gpill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#graph-scale-pills .gpill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      graphScale = btn.getAttribute("data-scale");
      renderTradesView();
    });
  });

  ["p-search", "p-div", "p-status"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener("input", renderPeople);
    el.addEventListener("change", renderPeople);
  });

  const refreshBtn = document.getElementById("btn-refresh");
  if (refreshBtn) refreshBtn.addEventListener("click", refresh);

  if (window.location.hash === "#people") {
    setActiveView("people");
  } else if (window.location.hash === "#notes") {
    setActiveView("notes");
  }
  renderPeople();
  renderNotesView();
  renderTradesView();
  updateSyncMeta(false);
  refresh();
  setInterval(tickTimers, 1000);
  setInterval(refresh, 30000);
})();
