(function () {
  "use strict";

  const DATA = window.SWARM_DATA;
  if (!DATA) {
    document.body.innerHTML = "<p style='padding:24px;color:#fff;'>Missing portfolio_bundle.js</p>";
    return;
  }

  const PORT = DATA.portfolio;
  const AGENTS = DATA.roster_agents || [];
  const AGENT_BY_ID = Object.fromEntries(AGENTS.map((a) => [a.id, a]));
  const COUNCIL = DATA.roster_council || [];
  const AGENT_REPORTS = DATA.agent_reports || {};
  const COUNCIL_REPORTS = DATA.council_reports || {};
  const CLOSED_STATUSES = new Set(["STOPPED_OUT", "BREAKEVEN_STOP", "TP2_TRAIL_STOP", "TP3_CLOSED", "CLOSED_TIME"]);

  const FRIENDLY_NAME = {
    "BZ=F": "Brent Crude Oil",
    "CL=F": "WTI Crude Oil",
    "NG=F": "Natural Gas",
    "GC=F": "Gold",
    "SI=F": "Silver",
    "HG=F": "Copper",
    "USDCHF=X": "USD / CHF",
    "USDJPY=X": "USD / JPY",
    "EURUSD=X": "EUR / USD",
    "GBPUSD=X": "GBP / USD",
    "AUDJPY=X": "AUD / JPY",
    "USDCAD=X": "USD / CAD",
    "^GSPC": "S&P 500",
    "^NDX": "Nasdaq 100",
    "^GDAXI": "DAX Germany",
    "^SSMI": "Swiss SMI",
    "NVDA": "Nvidia",
    "SMH": "Semis ETF (SMH)",
    "AVGO": "Broadcom",
    "AMD": "AMD",
    "MSFT": "Microsoft",
    "AAPL": "Apple",
    "LMT": "Lockheed Martin",
    "XLE": "Energy ETF (XLE)",
    "TLT": "20Y Treasury ETF",
    "BTCUSDT": "Bitcoin",
    "ETHUSDT": "Ethereum",
    "SOLUSDT": "Solana",
    "LINKUSDT": "Chainlink",
    "TAOUSDT": "Bittensor (TAO)",
  };

  const PLAIN_WHY = {
    "T04": "Brent rose Dec 17–24 in 5 of the last 5 years (+4.3% avg) and sat oversold with Strait of Hormuz tanker-risk premium.",
    "T02": "USD/CHF was stretched overbought (RSI2 94.8) while USD weakens 80% of the time in Dec 17–24 — plus Swiss safe-haven inflows.",
    "T01": "USD/JPY sat at 162+ Japan intervention levels right before the BoJ rate meeting (Dec 18). Fast 43h sprint, closed before weekend.",
    "T14": "Natural Gas was our #1 seasonal gainer (+5.4% avg Dec 17–24), driven by cold weather, LNG exports, and <60% EU gas storage.",
  };

  const STATUS_BADGE = {
    "OPEN": { lbl: "OPEN", cls: "pill-blue" },
    "TP1_HIT": { lbl: "TP1 HIT · STOP AT ENTRY", cls: "pill-amber" },
    "TP2_HIT": { lbl: "TP2 HIT · TRAILING TP1", cls: "pill-long" },
    "TP3_CLOSED": { lbl: "BEST OUT BOOKED (TP3)", cls: "pill-long" },
    "TP2_TRAIL_STOP": { lbl: "LOCKED TP1 PROFIT", cls: "pill-long" },
    "BREAKEVEN_STOP": { lbl: "BREAKEVEN PROTECTED", cls: "pill-amber" },
    "STOPPED_OUT": { lbl: "STOPPED OUT", cls: "pill-short" },
    "CLOSED_TIME": { lbl: "CLOSED ON SCHEDULE", cls: "pill-muted" },
  };

  let tradeBook = window.TRADE_BOOK || null;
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

  function escHtml(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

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

  function allTrades() {
    if (tradeBook && Array.isArray(tradeBook.trades) && tradeBook.trades.length > 0) {
      return tradeBook.trades;
    }
    return PORT.active_virtual_trades || [];
  }

  function approvedAgentIds() {
    const s = new Set();
    allTrades().forEach((t) => (t.supporting_agents || []).forEach((a) => s.add(a.id)));
    return s;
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

  function applyBookPayload(b) {
    if (!b || !Array.isArray(b.trades)) return false;
    tradeBook = b;
    if (Array.isArray(b.equity_history) && b.equity_history.length >= 2 && equityHistory.length < 2) {
      equityHistory = b.equity_history;
    }
    if (b.updated_utc && (!updatedUtc || Date.parse(b.updated_utc) > Date.parse(updatedUtc))) {
      updatedUtc = b.updated_utc;
    }
    return true;
  }

  function updateSyncMeta(liveOk) {
    const lbl = document.getElementById("live-lbl");
    const pill = lbl && lbl.closest ? lbl.closest(".live-pill") : null;
    const dt = new Date(updatedUtc);
    const validDt = !Number.isNaN(dt.getTime());
    const ageMin = validDt ? Math.max(0, Math.floor((Date.now() - dt.getTime()) / 60000)) : 9999;
    const mktClosed = Boolean(tradeBook && tradeBook.market_is_open === false);
    const isStale = !mktClosed && ageMin > 45;
    const proto = window.location.protocol;
    const host = window.location.hostname;
    const isLocal = (proto === "http:" || proto === "https:") && (host === "127.0.0.1" || host === "localhost");

    if (pill) pill.classList.toggle("stale", isStale || mktClosed);
    if (lbl) {
      if (mktClosed) {
        lbl.textContent = `CLOSED · ${ageMin >= 120 ? Math.floor(ageMin / 60) + "h ago" : ageMin + "m ago"}`;
      } else if (isStale) {
        const ageTxt = ageMin >= 120 ? `${Math.floor(ageMin / 60)}h ago` : `${ageMin}m ago`;
        lbl.textContent = `STALE · ${ageTxt}`;
      } else if (isLocal && liveOk && ageMin < 5) {
        lbl.textContent = "LIVE · 30s";
      } else {
        lbl.textContent = ageMin <= 1 ? "UPDATED · just now" : `UPDATED · ${ageMin}m ago`;
      }
    }
    const syncEl = document.getElementById("last-sync");
    if (syncEl) {
      syncEl.textContent = "Updated: " + (!validDt
        ? "--"
        : dt.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }));
    }
  }

  if (window.TRADE_BOOK) {
    applyBookPayload(window.TRADE_BOOK);
  }
  if (window.LIVE_PRICES_DATA) {
    hasPreloadedLive = applyLivePayload(window.LIVE_PRICES_DATA, "Live 5m Feed");
  }

  function fmtPx(px, ticker) {
    if (px === null || px === undefined || Number.isNaN(Number(px))) return "--";
    const n = Number(px);
    if (ticker && ticker.endsWith("=X") && n < 10) return n.toFixed(4);
    if (n < 2) return n.toFixed(4);
    if (n < 200) return n.toFixed(3);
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
    if (ms <= 0) return "Due now";
    const sec = Math.floor(ms / 1000);
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return (d > 0 ? `${d}d ` : "") + `${h}h ${String(m).padStart(2, "0")}m`;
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

  function isTradeClosed(t) {
    return CLOSED_STATUSES.has(t.status) && t.final_pnl_chf !== null && t.final_pnl_chf !== undefined;
  }

  function tradeMetrics(t) {
    const entry = Number(t.entry_price);
    const dir = t.direction === "LONG" ? 1 : -1;
    const alloc = Number(t.allocation_chf || 0);
    const activeStop = Number(t.active_stop_price || t.stop_loss_price);

    if (isTradeClosed(t)) {
      const exitPx = Number(t.exit_price || t.live_price || entry);
      const pnlChf = Number(t.final_pnl_chf);
      const roePct = alloc > 0 ? (pnlChf / alloc) * 100 : 0;
      return {
        nowPx: exitPx,
        spotPct: ((exitPx - entry) / entry) * 100 * dir,
        roePct,
        pnlChf,
        activeStop,
        distStopPct: 0,
        distTp1Pct: 0,
      };
    }

    const nowPx = livePrices[t.ticker] !== undefined ? Number(livePrices[t.ticker]) : Number(t.live_price || entry);
    const spotPct = ((nowPx - entry) / entry) * 100 * dir;
    const roePct = Math.max(-99.5, spotPct * Number(t.leverage));
    const pnlChf = (alloc * roePct) / 100;
    const distStopPct = dir === 1 ? ((nowPx - activeStop) / nowPx) * 100 : ((activeStop - nowPx) / nowPx) * 100;
    const distTp1Pct = dir === 1 ? ((t.tp1_price - nowPx) / nowPx) * 100 : ((nowPx - t.tp1_price) / nowPx) * 100;
    return { nowPx, spotPct, roePct, pnlChf, activeStop, distStopPct, distTp1Pct };
  }

  function renderSparkline(tradeId, ticker, isPos) {
    const info = perTradeIntraday[tradeId] || perTradeIntraday[ticker];
    const pts = (info && info.sparkline && info.sparkline.length >= 2) ? info.sparkline : null;
    if (!pts) return `<svg viewBox="0 0 92 34" class="spark-box"><line x1="2" y1="17" x2="90" y2="17" stroke="rgba(255,255,255,0.18)" stroke-dasharray="2,2"/></svg>`;
    const mn = Math.min(...pts), mx = Math.max(...pts), rng = Math.max(1e-9, mx - mn);
    const coords = pts.map((v, i) => `${(3 + (i / (pts.length - 1)) * 86).toFixed(1)},${(30 - ((v - mn) / rng) * 26).toFixed(1)}`).join(" ");
    const col = isPos ? "#34d399" : "#f43f5e";
    const last = coords.split(" ").pop().split(",");
    return `<svg viewBox="0 0 92 34" class="spark-box"><polyline fill="none" stroke="${col}" stroke-width="2" stroke-linejoin="round" points="${coords}"/><circle cx="${last[0]}" cy="${last[1]}" r="2.7" fill="${col}"/></svg>`;
  }

  function renderEquityGraph(liveEquity, bands) {
    const box = document.getElementById("live-equity-chart");
    if (!box) return;
    const hist = equityHistory.length >= 2 ? [...equityHistory] : [
      { t_cet: "17 Dec 02:12", equity_chf: 5000.0 },
      { t_cet: "Now", equity_chf: liveEquity },
    ];
    // Keep final chart point aligned with exact live equity
    hist[hist.length - 1] = { ...hist[hist.length - 1], equity_chf: Number(liveEquity.toFixed(2)) };

    const W = 740, H = 200, padL = 56, padR = 22, padT = 18, padB = 26;
    const eqVals = hist.map((p) => Number(p.equity_chf));

    let minY, maxY;
    if (graphScale === "targets") {
      minY = Math.floor((Math.min(bands.worstEq, ...eqVals) - 80) / 100) * 100;
      maxY = Math.ceil((Math.max(bands.goodEq, ...eqVals) + 100) / 100) * 100;
    } else {
      const lo = Math.min(5000, ...eqVals), hi = Math.max(5000, ...eqVals);
      const pad = Math.max(40, (hi - lo) * 0.22);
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
        { val: bands.worstEq, lbl: `Active Stops Floor ${bands.worstEq.toFixed(0)}`, col: "#f43f5e" },
        { val: bands.optEq, lbl: `Open TP1 Out ${bands.optEq.toFixed(0)}`, col: "#f59e0b" },
        { val: bands.goodEq, lbl: `Open TP2 Out ${bands.goodEq.toFixed(0)}`, col: "#10b981" },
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
      svg += `<text x="${xFor(i).toFixed(1)}" y="${H - 6}" text-anchor="${anchor}" fill="#7c8aa3" font-size="10.5" font-family="monospace">${escHtml(hist[i].t_cet || "")}</text>`;
    });

    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;display:block;">${svg}</svg>`;
  }

  function renderTradesView() {
    try {
      if (!tradeBook || !Array.isArray(tradeBook.trades)) {
        showError("Continuous trade book (trade_book.json) is missing or still syncing. Refusing to display stale Round 1 positions.");
        return;
      }
      showError("");
      const trades = tradeBook.trades;
      const startCap = Number(tradeBook.starting_capital_chf || 5000);
      const maxSlots = Number(tradeBook.max_open_trades || 4);
      const roundNum = Number(tradeBook.round_counter || 1);

      const openComputed = [];
      const closedComputed = [];
      let realizedPnl = 0;
      let unrealizedPnl = 0;
      let deployedMargin = 0;
      let openNotional = 0;

      trades.forEach((t) => {
        const m = tradeMetrics(t);
        if (isTradeClosed(t)) {
          realizedPnl += m.pnlChf;
          closedComputed.push({ t, m });
        } else {
          unrealizedPnl += m.pnlChf;
          deployedMargin += Number(t.allocation_chf || 0);
          openNotional += Number(t.notional_chf || (Number(t.allocation_chf || 0) * Number(t.leverage || 1)));
          openComputed.push({ t, m });
        }
      });

      const totalPnl = realizedPnl + unrealizedPnl;
      const equity = startCap + totalPnl;
      const freeCash = Math.max(0, startCap + realizedPnl - deployedMargin);
      const totPct = (totalPnl / startCap) * 100;
      const xMult = equity / startCap;
      const cls = totalPnl >= 0 ? "pos" : "neg";

      // Update Tab 1 title dynamically
      const tabBtn = document.getElementById("tab-trades-btn");
      if (tabBtn) {
        tabBtn.textContent = closedComputed.length > 0
          ? `Live Trades (${openComputed.length} open · ${closedComputed.length} closed)`
          : `Live Trades (${openComputed.length})`;
      }

      const heroEq = document.getElementById("hero-equity");
      if (heroEq) heroEq.textContent = fmtChf(equity);
      const deltaEl = document.getElementById("hero-delta");
      if (deltaEl) {
        deltaEl.textContent = `${fmtChf(totalPnl, true)} (${totPct >= 0 ? "+" : ""}${totPct.toFixed(2)}%) · ${xMult.toFixed(3)}x · Round ${roundNum}`;
        deltaEl.className = "hero-delta mono " + cls;
      }

      // Compute active open book exit bands (incorporating locked realized P&L + breakeven-protected stops!)
      let activeStopRisk = 0;
      let openTp1Sum = 0;
      let openTp2Sum = 0;
      let openTp3Sum = 0;
      openComputed.forEach(({ t }) => {
        if (t.tp2_hit_cet && t.breakeven_stop_enabled !== false) {
          activeStopRisk += Math.max(0, Number(t.tp1_profit_chf || 0));
        } else if (t.tp1_hit_cet && t.breakeven_stop_enabled !== false) {
          activeStopRisk += 0;
        } else {
          activeStopRisk += Number(t.max_loss_chf || 0);
        }
        openTp1Sum += Number(t.tp1_profit_chf || 0);
        openTp2Sum += Number(t.tp2_profit_chf || 0);
        openTp3Sum += Number(t.tp3_profit_chf || 0);
      });

      const bands = {
        worstEq: startCap + realizedPnl + activeStopRisk,
        worstPnl: realizedPnl + activeStopRisk,
        optEq: startCap + realizedPnl + openTp1Sum,
        optPnl: realizedPnl + openTp1Sum,
        goodEq: startCap + realizedPnl + openTp2Sum,
        goodPnl: realizedPnl + openTp2Sum,
        bestEq: startCap + realizedPnl + openTp3Sum,
        bestPnl: realizedPnl + openTp3Sum,
      };

      renderEquityGraph(equity, bands);

      // Standing Stats Tiles (honestly separate wins, breakevens/flat including small fee drag, and losses!)
      let wins = 0, flats = 0, losses = 0;
      closedComputed.forEach(({ t, m }) => {
        const fee = Number(t.fee_chf || 0);
        if (t.status === "BREAKEVEN_STOP" && m.pnlChf >= -(fee + 0.05) && m.pnlChf <= 0.05) {
          flats += 1;
        } else if (m.pnlChf > 0) {
          wins += 1;
        } else if (m.pnlChf < 0) {
          losses += 1;
        } else {
          flats += 1;
        }
      });
      const decided = wins + losses;
      const winRate = decided > 0 ? ((wins / decided) * 100).toFixed(0) + "%" : "--";
      const recordTxt = flats > 0
        ? `<span class="pos">${wins}W</span> · <span class="warn">${flats}F</span> · <span class="${losses ? "neg" : "muted"}">${losses}L</span> (${winRate})`
        : `<span class="pos">${wins}W</span> / <span class="${losses ? "neg" : "muted"}">${losses}L</span> (${winRate})`;
      const eqSeries = equityHistory.map((p) => Number(p.equity_chf));
      const peakEq = Math.max(equity, ...eqSeries);
      const lowEq = Math.min(equity, ...eqSeries);

      const closestTp1 = openComputed.length
        ? [...openComputed].sort((a, b) => a.m.distTp1Pct - b.m.distTp1Pct)[0]
        : null;
      const closestStop = openComputed.length
        ? [...openComputed].sort((a, b) => a.m.distStopPct - b.m.distStopPct)[0]
        : null;

      const nextScanIso = tradeBook && tradeBook.next_scan_utc;
      const nextScanCet = (tradeBook && tradeBook.next_scan_cet) || "Next 3h slot";
      const mktLbl = (tradeBook && tradeBook.market_status_label) || "Hunting every 3h Mon–Fri";
      const effLev = equity > 0 ? (openNotional / equity).toFixed(2) : "0.00";
      const chfUsd = Number((tradeBook && tradeBook.fx_chf_usd) || PORT.fx_chf_usd || 1.1478);

      const statsEl = document.getElementById("standing-stats");
      if (statsEl) {
        statsEl.innerHTML = `
          <div class="stat-tile">
            <div class="st-lbl">Next Auto Trade Hunt</div>
            <div class="st-val mono warn" id="stat-next-hunt">${nextScanIso ? countdown(nextScanIso) : "--"} (${escHtml(nextScanCet)})</div>
            <div class="st-sub">${escHtml(mktLbl)}</div>
          </div>
          <div class="stat-tile">
            <div class="st-lbl">Free Cash &amp; Slots</div>
            <div class="st-val mono">${fmtChf(freeCash)} free</div>
            <div class="st-sub mono">Deployed: ${fmtChf(deployedMargin)} (${openComputed.length}/${maxSlots} slots)</div>
          </div>
          <div class="stat-tile">
            <div class="st-lbl">Locked vs Open Profit</div>
            <div class="st-val mono"><span class="${realizedPnl >= 0 ? "pos" : "neg"}">${fmtChf(realizedPnl, true)}</span> locked</div>
            <div class="st-sub mono"><span class="${unrealizedPnl >= 0 ? "pos" : "neg"}">${fmtChf(unrealizedPnl, true)}</span> live open</div>
          </div>
          <div class="stat-tile">
            <div class="st-lbl">Finished Record · Peak</div>
            <div class="st-val mono">${recordTxt}</div>
            <div class="st-sub mono">Peak ${peakEq.toFixed(0)} / Low ${lowEq.toFixed(0)} CHF</div>
          </div>
          <div class="stat-tile">
            <div class="st-lbl">Closest Open Trigger</div>
            <div class="st-val mono warn">${closestTp1 ? `${escHtml(closestTp1.t.ticker)} ${closestTp1.m.distTp1Pct <= 0 ? "TP1 Hit!" : closestTp1.m.distTp1Pct.toFixed(2) + "% to TP1"}` : "All cash safe"}</div>
            <div class="st-sub mono">${closestStop ? `Stop buffer: ${escHtml(closestStop.t.ticker)} (${closestStop.m.distStopPct.toFixed(2)}%)` : "Ready for next 3h hunt"}</div>
          </div>
          <div class="stat-tile">
            <div class="st-lbl">Open Exposure &amp; Feed</div>
            <div class="st-val mono">${openNotional.toLocaleString("en-CH", { maximumFractionDigits: 0 })} CHF (${effLev}x)</div>
            <div class="st-sub mono">${escHtml(feedLabel)} · CHF/USD ${chfUsd.toFixed(4)}</div>
          </div>
        `;
      }

      // Dynamic Exit Guide Cards
      const beCount = openComputed.filter(({ t }) => t.tp1_hit_cet && t.breakeven_stop_enabled !== false).length;
      const guides = [
        {
          cls: "worst",
          tag: "Worst Case (Active Stops)",
          tagCls: bands.worstPnl >= 0 ? "pos" : "neg",
          eq: bands.worstEq,
          pnl: bands.worstPnl,
          x: bands.worstEq / startCap,
          desc: beCount > 0
            ? `If every open stop triggers now (${beCount} winner${beCount > 1 ? "s" : ""} already protected at breakeven!).`
            : "If all currently open safety stops hit at once. Protected inside liquidation.",
        },
        {
          cls: "optional",
          tag: "Optional Out (Open TP1s)",
          tagCls: "warn",
          eq: bands.optEq,
          pnl: bands.optPnl,
          x: bands.optEq / startCap,
          desc: "Locked profits plus every open trade hitting Optional Out (TP1) & moving stop to entry.",
        },
        {
          cls: "good",
          tag: "Good Out (Open TP2s)",
          tagCls: "pos",
          eq: bands.goodEq,
          pnl: bands.goodPnl,
          x: bands.goodEq / startCap,
          desc: "Locked profits plus every open trade hitting Good Out (TP2) & locking TP1 trailing floor.",
        },
        {
          cls: "best",
          tag: "Best Case (Full TP3s)",
          tagCls: "pos",
          eq: bands.bestEq,
          pnl: bands.bestPnl,
          x: bands.bestEq / startCap,
          desc: "Locked profits plus every open trade booking full Best Out (TP3) automatically.",
        },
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

      // Open Trades List
      const openHeading = document.getElementById("open-trades-heading");
      if (openHeading) openHeading.textContent = `Currently Open Trades (${openComputed.length} / ${maxSlots} Slots)`;

      const listEl = document.getElementById("trades-list");
      if (listEl) {
        // Preserve expanded details drawers across 30s refreshes!
        const expandedTids = new Set();
        listEl.querySelectorAll("details.t-more[open][data-tid]").forEach((d) => {
          expandedTids.add(d.getAttribute("data-tid"));
        });
        listEl.innerHTML = "";
        if (openComputed.length === 0) {
          listEl.innerHTML = `<div class="empty-card">No trades open right now — <strong>${fmtChf(freeCash)}</strong> is safely parked in cash waiting for the next 3-hour Council hunt (${escHtml(nextScanCet)} Zurich).</div>`;
        } else {
          // Show newest rounds first
          const sortedOpen = [...openComputed].sort((a, b) => (b.t.round_id || 1) - (a.t.round_id || 1) || b.m.pnlChf - a.m.pnlChf);
          sortedOpen.forEach(({ t, m }) => {
            const c = m.pnlChf >= 0 ? "pos" : "neg";
            const intra = perTradeIntraday[t.trade_id] || perTradeIntraday[t.ticker] || {};
            const loHi = (intra.low_since_entry && intra.high_since_entry)
              ? `Range: ${fmtPx(intra.low_since_entry, t.ticker)} – ${fmtPx(intra.high_since_entry, t.ticker)}`
              : `ATR stop ${t.stop_distance_pct}%`;

            const span = Math.abs(t.tp2_price - t.stop_loss_price) || 1;
            const posFrac = t.direction === "LONG"
              ? Math.max(0.03, Math.min(0.97, (m.nowPx - t.stop_loss_price) / span))
              : Math.max(0.03, Math.min(0.97, (t.stop_loss_price - m.nowPx) / span));

            const pitchChips = (t.supporting_agents || []).map((a) =>
              `<button class="pchip" data-person="${escHtml(a.id)}">${escHtml(a.id)} ${escHtml(a.name)}</button>`
            ).join("");

            const voteChips = (t.council_votes || []).map((v) => {
              const isYes = v.vote === "APPROVE";
              const shortName = String(v.name || v.council_id).replace("Dr. ", "").replace("Marcus 'Iron-Tape' ", "Marcus ").split(" ")[0];
              return `<button class="pchip ${isYes ? "yes" : "no"}" data-person="${escHtml(v.council_id)}">${escHtml(v.council_id)} ${escHtml(shortName)} ${isYes ? "✓" : "✗"} ${v.score}</button>`;
            }).join("");

            const stBadge = STATUS_BADGE[t.status] || STATUS_BADGE.OPEN;
            const isBeActive = Boolean(t.tp1_hit_cet && t.breakeven_stop_enabled !== false);
            const stopLabel = t.tp2_hit_cet ? "Trailing Floor (TP1)" : (isBeActive ? "Breakeven Stop Active" : "Worst Case (Stop)");
            const stopPnlTxt = t.tp2_hit_cet
              ? `(+${Number(t.tp1_profit_chf || 0).toFixed(0)} CHF locked)`
              : (isBeActive ? "(Protected at entry)" : `(${Number(t.max_loss_chf || 0).toFixed(0)} CHF)`);

            const card = document.createElement("article");
            card.className = "tcard";
            card.innerHTML = `
              <div class="t-head">
                <div class="t-left">
                  <div class="t-title">
                    <span>${escHtml(FRIENDLY_NAME[t.ticker] || t.name || t.ticker)}</span>
                    <span class="pill ${t.direction === "LONG" ? "pill-long" : "pill-short"}">${escHtml(t.direction)} ${t.leverage}x</span>
                    <span class="pill pill-purple">${escHtml(t.round_label || "Round 1")}</span>
                    <span class="pill ${stBadge.cls}">${stBadge.lbl}</span>
                    <span class="muted mono" style="font-size:11px;">Council ${t.approve_count}/5</span>
                  </div>
                  <div class="muted" style="font-size:11.5px;">${escHtml(t.trade_id)} · ${escHtml(t.ticker)} · Placed ${escHtml(t.placed_at_cet)}</div>
                </div>
                <div class="t-right">
                  ${renderSparkline(t.trade_id, t.ticker, m.pnlChf >= 0)}
                  <div class="t-pnl">
                    <div class="t-pnl-chf mono ${c}">${fmtChf(m.pnlChf, true)}</div>
                    <div class="t-pnl-sub mono ${c}">${m.roePct >= 0 ? "+" : ""}${m.roePct.toFixed(2)}% ROE</div>
                  </div>
                </div>
              </div>

              <div class="t-grid">
                <div><div class="tg-lbl">Put In</div><div class="tg-val mono">${Number(t.allocation_chf).toFixed(0)} CHF</div><div class="tg-sub mono">${Number(t.notional_chf || 0).toLocaleString()} CHF notional</div></div>
                <div><div class="tg-lbl">Entry → Live Now</div><div class="tg-val mono">${fmtPx(t.entry_price, t.ticker)} → <span class="${c}">${fmtPx(m.nowPx, t.ticker)}</span></div><div class="tg-sub mono">${loHi}</div></div>
                <div><div class="tg-lbl">Planned Auto-Out</div><div class="tg-val mono">${escHtml(t.planned_exit_time_cet)}</div><div class="tg-sub mono warn" data-cd="${escHtml(t.trade_id)}">${countdown(t.planned_exit_time_utc)} left · (${escHtml(t.duration_label || "")})</div></div>
              </div>

              <div class="t-exits">
                <div class="tex-box"><div class="tex-lbl ${isBeActive ? "pos" : "neg"}">${stopLabel}</div><div class="tex-px mono ${isBeActive ? "pos" : "neg"}">${fmtPx(m.activeStop, t.ticker)} ${stopPnlTxt}</div><div class="tex-sub mono">${m.distStopPct.toFixed(2)}% buffer left</div></div>
                <div class="tex-box"><div class="tex-lbl warn">Optional Out (TP1)</div><div class="tex-px mono warn">${fmtPx(t.tp1_price, t.ticker)} (+${Number(t.tp1_profit_chf || 0).toFixed(0)} CHF)</div><div class="tex-sub">${t.tp1_hit_cet ? "Hit " + escHtml(t.tp1_hit_cet) + " CET — stop moved to entry!" : (m.distTp1Pct <= 0 ? "TP1 Reached!" : m.distTp1Pct.toFixed(2) + "% away · Moves stop to entry")}</div></div>
                <div class="tex-box"><div class="tex-lbl pos">Good → Best Out (TP2 → TP3)</div><div class="tex-px mono pos">${fmtPx(t.tp2_price, t.ticker)} → ${fmtPx(t.tp3_price, t.ticker)}</div><div class="tex-sub mono">+${Number(t.tp2_profit_chf || 0).toFixed(0)} to +${Number(t.tp3_profit_chf || 0).toFixed(0)} CHF (auto-books at TP3)</div></div>
              </div>

              <div class="t-why"><strong>Why:</strong> ${escHtml(PLAIN_WHY[t.trade_id] || t.why_thesis || "")}</div>

              <div class="who-box">
                <div class="who-row"><span class="who-lbl">Pitched By:</span> ${pitchChips}</div>
                <div class="who-row"><span class="who-lbl">Council Vote:</span> ${voteChips}</div>
              </div>

              <div>
                <div class="track-labels mono"><span class="neg">Stop ${fmtPx(m.activeStop, t.ticker)}</span><span class="muted">Entry ${fmtPx(t.entry_price, t.ticker)}</span><span class="warn">TP1 ${fmtPx(t.tp1_price, t.ticker)}</span><span class="pos">TP2 ${fmtPx(t.tp2_price, t.ticker)}</span></div>
                <div class="track-bar"><div class="track-dot" style="left:${(posFrac * 100).toFixed(1)}%;"></div></div>
              </div>

              <details class="t-more" data-tid="${escHtml(t.trade_id)}"${expandedTids.has(t.trade_id) ? " open" : ""}>
                <summary>See every Councilor's exact reason &amp; auto-exit rules</summary>
                <div class="t-more-body">
                  <div><strong>Liquidation Safety:</strong> Original stop at ${t.stop_distance_pct}% sits <strong>${t.liquidation_buffer_ratio}x safely inside</strong> forced liquidation (${t.approx_liquidation_pct}% / ${fmtPx(t.liquidation_price, t.ticker)}).</div>
                  <div><strong>Auto-Exit Rule:</strong> ${escHtml(t.trailing_stop_rule || "")}</div>
                  ${(t.council_votes || []).map((v) => `
                    <div style="padding-top:5px;border-top:1px solid rgba(255,255,255,0.05);">
                      <strong class="${v.vote === "APPROVE" ? "pos" : "neg"}">${escHtml(v.council_id)} ${escHtml(v.name)} (${escHtml(v.vote)} · ${v.score}/10):</strong> ${escHtml(v.critique || "")}
                    </div>
                  `).join("")}
                </div>
              </details>
            `;
            listEl.appendChild(card);
          });
        }
      }

      // Closed Trades History
      const closedSec = document.getElementById("closed-section");
      const closedList = document.getElementById("closed-trades-list");
      const closedMeta = document.getElementById("closed-summary-meta");
      const closedHead = document.getElementById("closed-trades-heading");
      if (closedHead) closedHead.textContent = `Finished Trades (${closedComputed.length} Closed)`;
      if (closedMeta) closedMeta.textContent = `${wins}W${flats ? " · " + flats + "F" : ""} / ${losses}L · Realized: ${fmtChf(realizedPnl, true)}`;
      if (closedSec && closedList) {
        if (closedComputed.length === 0) {
          closedList.innerHTML = `<div class="muted" style="font-size:12.5px;">No finished trades yet. Closed trades lock their profit/loss here and return cash for new rounds.</div>`;
        } else {
          const sortedClosed = [...closedComputed].sort((a, b) => Date.parse(b.t.closed_utc || 0) - Date.parse(a.t.closed_utc || 0));
          closedList.innerHTML = sortedClosed.map(({ t, m }) => {
            const c = m.pnlChf >= 0 ? "pos" : "neg";
            const stBadge = STATUS_BADGE[t.status] || STATUS_BADGE.CLOSED_TIME;
            return `
              <div class="closed-row">
                <div class="closed-left">
                  <div class="closed-title">
                    <span>${escHtml(FRIENDLY_NAME[t.ticker] || t.name || t.ticker)}</span>
                    <span class="pill ${t.direction === "LONG" ? "pill-long" : "pill-short"}">${escHtml(t.direction)} ${t.leverage}x</span>
                    <span class="pill pill-purple">${escHtml(t.round_label || "Round 1")}</span>
                    <span class="pill ${stBadge.cls}">${stBadge.lbl}</span>
                  </div>
                  <div class="closed-sub mono">
                    ${escHtml(t.trade_id)} · Put in ${Number(t.allocation_chf).toFixed(0)} CHF · Entry ${fmtPx(t.entry_price, t.ticker)} → Exit ${fmtPx(m.nowPx, t.ticker)} · Closed ${escHtml(t.closed_cet || "--")} CET${Number(t.fee_chf || 0) > 0 ? " · Fee " + Number(t.fee_chf).toFixed(2) + " CHF" : ""}
                  </div>
                </div>
                <div class="closed-right">
                  <div class="closed-pnl mono ${c}">${fmtChf(m.pnlChf, true)}</div>
                  <div class="closed-roe mono ${c}">${m.roePct >= 0 ? "+" : ""}${m.roePct.toFixed(2)}% ROE</div>
                </div>
              </div>
            `;
          }).join("");
        }
      }

      // Automatic Trade Hunt Log
      const huntList = document.getElementById("hunt-list");
      const huntCountLbl = document.getElementById("hunt-count-lbl");
      const huntSub = document.getElementById("hunt-summary-sub");
      const scans = (tradeBook && Array.isArray(tradeBook.scan_history)) ? tradeBook.scan_history : [];
      if (huntCountLbl) huntCountLbl.textContent = `${scans.length} Hunt${scans.length === 1 ? "" : "s"} ▾`;
      if (huntSub) huntSub.textContent = tradeBook && tradeBook.last_scan_cet ? `(Last: ${tradeBook.last_scan_cet} Zurich · Next: ${nextScanCet})` : `(Next: ${nextScanCet})`;
      if (huntList) {
        if (scans.length === 0) {
          huntList.innerHTML = `<div class="veto-item muted">Continuous hunter active — first scheduled 3-hour hunt will log here automatically.</div>`;
        } else {
          huntList.innerHTML = scans.slice(0, 15).map((s) => {
            const stCls = s.opened_count > 0 ? "pill-long" : (s.status === "SKIPPED_FULL" ? "pill-blue" : "pill-muted");
            const stTxt = s.opened_count > 0 ? `OPENED ${s.opened_count}` : (s.status === "SKIPPED_FULL" ? "SLOTS FULL" : "PASSED / SAFE");
            return `
              <div class="veto-item">
                <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;align-items:center;">
                  <strong>${escHtml(s.t_cet || "--")} Zurich <span class="muted mono" style="font-size:11px;">(${escHtml(s.slot || "")})</span></strong>
                  <span class="pill ${stCls}">${stTxt}</span>
                </div>
                <div style="color:#dbe3f0;">${escHtml(s.summary || "")}</div>
              </div>
            `;
          }).join("");
        }
      }

      // Vetoed / Skipped Ideas (Recent continuous scans + original Dec 17 18 vetoes)
      const vetoEl = document.getElementById("veto-list");
      const vetoCountLbl = document.getElementById("veto-count-lbl");
      const recentRej = (tradeBook && Array.isArray(tradeBook.recent_rejected)) ? tradeBook.recent_rejected : [];
      const origRej = PORT.rejected_graveyard || [];
      const combinedRej = [...recentRej, ...origRej];
      if (vetoCountLbl) vetoCountLbl.textContent = `${combinedRej.length} Rejected ▾`;
      if (vetoEl) {
        vetoEl.innerHTML = combinedRej.map((r) => {
          const pitchList = (r.supporting_agent_ids || []).map((id) => {
            const ag = AGENT_BY_ID[id];
            return `<button class="pchip" data-person="${escHtml(id)}">${escHtml(id)}${ag ? " " + escHtml(ag.name.split(" ")[0]) : ""}</button>`;
          }).join("");
          const vChips = (r.council_votes || []).map((v) => {
            const isYes = v.vote === "APPROVE";
            return `<button class="pchip ${isYes ? "yes" : "no"}" data-person="${escHtml(v.council_id)}">${escHtml(v.council_id)} ${isYes ? "✓" : "✗"}</button>`;
          }).join("");
          const tag = r.scanned_cet ? `${r.scanned_cet} Hunt` : (r.trade_id || "Round 1");
          return `
            <div class="veto-item">
              <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;">
                <strong>${escHtml(tag)} · ${escHtml(r.direction)} ${escHtml(r.ticker)} <span class="muted">(${escHtml(r.playbook || r.title || "")})</span></strong>
                <span class="pill pill-short">${r.approve_count}/5 REJECTED</span>
              </div>
              <div class="who-row"><span class="who-lbl">Pitched By:</span> ${pitchList}</div>
              <div class="who-row"><span class="who-lbl">Council Vote:</span> ${vChips}</div>
              <div class="muted">${escHtml(r.rejection_summary || "")}</div>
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
      const appSet = approvedAgentIds();
      const stmtByCid = Object.fromEntries((PORT.council_opening_statements || []).map((s) => [s.council_id, s]));
      const councilGrid = document.getElementById("council-people-grid");
      if (councilGrid) {
        councilGrid.innerHTML = COUNCIL.map((c) => {
          const rep = COUNCIL_REPORTS[c.id] || {};
          const st = stmtByCid[c.id] || {};
          const approvedList = allTrades()
            .filter((t) => (t.council_votes || []).some((v) => v.council_id === c.id && v.vote === "APPROVE"))
            .map((t) => t.trade_id);
          return `
            <article class="pcard" id="person-${escHtml(c.id)}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                <div>
                  <strong style="font-size:15px;">${escHtml(c.id)} · ${escHtml(c.name)}</strong>
                  <div class="muted" style="font-size:11.5px;">Age ${c.age} · ${escHtml(c.city)} · ${escHtml(c.title)}</div>
                </div>
                <span class="pill pill-purple">${escHtml(c.model)}</span>
              </div>
              <div style="font-size:12px;"><strong>Approved Trades:</strong> <span class="pos">${escHtml(approvedList.join(", ") || "None")}</span></div>
              <div style="font-size:12px;"><strong>Family &amp; Life:</strong> <span class="muted">${escHtml(c.family)} ${escHtml(c.life_and_hobbies)}</span></div>
              <div style="font-size:12px;"><strong>Job &amp; History:</strong> <span class="muted">${escHtml(c.day_job_and_history)}</span></div>
              <div style="font-size:11.5px;" class="neg"><strong>Hardest Veto:</strong> ${escHtml(st.hardest_veto || "")}</div>
            </article>
          `;
        }).join("");
      }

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
        const isApp = appSet.has(a.id);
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
          const isApp = appSet.has(a.id);
          return `
            <article class="pcard" id="person-${escHtml(a.id)}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;">
                <div>
                  <strong>${escHtml(a.id)} · ${escHtml(a.name)} (${a.age})</strong>
                  <div class="muted" style="font-size:11.5px;">${escHtml(a.city)} · ${escHtml(a.title)}</div>
                </div>
                <span class="pill pill-blue">${escHtml(a.model)}</span>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
                <span class="pill ${dir === "LONG" ? "pill-long" : "pill-short"}">${escHtml(dir)} ${escHtml(pt.ticker_or_pair || "")} @ ${pt.entry_price ?? "--"} (${pt.recommended_leverage || 1}x)</span>
                <span class="pill ${isApp ? "pill-long" : ""}" style="${isApp ? "" : "background:rgba(255,255,255,0.06);color:#8b97ae;"}">${isApp ? "PICKED BY COUNCIL" : "NOT SELECTED"}</span>
              </div>
              <div style="font-size:12px;"><strong>Family &amp; Life:</strong> <span class="muted">${escHtml(a.family)} ${escHtml(a.life_and_hobbies)}</span></div>
              <div style="font-size:12px;"><strong>Job:</strong> <span class="muted">${escHtml(a.day_job_and_history)}</span></div>
              <div style="font-size:11.5px;color:#cbd5e1;"><strong>Pitch Reason:</strong> ${escHtml((rep.market_regime_read || "").slice(0, 180))}</div>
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
          { cls: "next", lbl: "Active Rules For New Hunts", titleCls: "", items: lessons.rules_for_next_week || [] },
        ];
        lessonsEl.innerHTML = cards.map((c) => `
          <div class="lcard ${c.cls}">
            <div class="lcard-title ${c.titleCls}">${c.lbl}</div>
            <ul>${c.items.map((txt) => `<li>${escHtml(txt)}</li>`).join("")}</ul>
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
                <div>
                  <strong>${escHtml(a.name)}</strong>
                  <span class="pill ${a.direction === "LONG" ? "pill-long" : "pill-short"}">${escHtml(a.direction)}</span>
                  <span class="pill pill-purple">${escHtml(a.round_label || "Round 1")}</span>
                  <span class="muted mono" style="font-size:11px;">${a.approve_count}/5 approved</span>
                </div>
                <div class="mono ${pnlCls}" style="font-weight:700;">${fmtChf(a.pnl_chf, true)} · ${escHtml(a.status_label)}</div>
              </div>
              <div class="muted">${escHtml(a.summary)}</div>
              <div class="muted" style="font-size:11.5px;">Pitched by: ${escHtml((a.pitched_by || []).join(", "))}</div>
            </div>
          `;
        }).join("");
      }

      if (rejEl) {
        rejEl.innerHTML = (sc.rejected_check || []).map((r) => {
          const isGoodSkip = String(r.verdict || "").indexOf("Good Skip") !== -1;
          const isMissed = String(r.verdict || "").indexOf("Missed Gain") !== -1;
          const cls = isGoodSkip ? "pos" : (isMissed ? "warn" : "muted");
          const mv = (r.pct_move > 0 ? "+" : "") + Number(r.pct_move).toFixed(2) + "%";
          return `
            <div class="score-row">
              <div class="score-top">
                <div><strong>${escHtml(r.name)}</strong> <span class="pill ${r.direction === "LONG" ? "pill-long" : "pill-short"}">${escHtml(r.direction)}</span> <span class="muted mono" style="font-size:11px;">(${r.approve_count}/5 votes)</span></div>
                <div class="mono ${cls}" style="font-weight:700;">${mv} · ${escHtml(r.verdict)}</div>
              </div>
              <div class="muted" style="font-size:11.5px;">Skipped at ${r.ref_price} → Now ${r.live_price} · Pitched by: ${escHtml((r.pitched_by || []).join(", "))}</div>
            </div>
          `;
        }).join("");
      }

      if (notesEl) {
        const badgeLabel = { entry: "START", new_trade: "NEW TRADE", move: "BIG MOVE", milestone: "MILESTONE", checkpoint: "CHECK-IN" };
        notesEl.innerHTML = notes.map((n) => `
          <div class="note-item">
            <div class="note-head">
              <div><span class="note-badge ${escHtml(n.kind || "checkpoint")}">${badgeLabel[n.kind] || "NOTE"}</span> <strong style="margin-left:6px;">${escHtml(n.title)}</strong></div>
              <span class="mono muted" style="font-size:11px;">${escHtml(n.t_cet || "")} CET</span>
            </div>
            <div class="note-body">${escHtml(n.body)}</div>
          </div>
        `).join("");
      }
    } catch (err) {
      console.error("renderNotesView error:", err);
      showError("Notes render error: " + (err && err.message ? err.message : String(err)));
    }
  }

  function tickTimers() {
    const nextEl = document.getElementById("stat-next-hunt");
    if (nextEl && tradeBook && tradeBook.next_scan_utc) {
      nextEl.textContent = `${countdown(tradeBook.next_scan_utc)} (${tradeBook.next_scan_cet || ""})`;
    }
    allTrades().forEach((t) => {
      if (isTradeClosed(t)) return;
      document.querySelectorAll(`[data-cd="${t.trade_id}"]`).forEach((el) => {
        el.textContent = `${countdown(t.planned_exit_time_utc)} left · (${t.duration_label || ""})`;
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
      const ts = Date.now();

      if (isLocalServer) {
        const [j, jr, tb] = await Promise.all([
          fetchJsonWithTimeout("/api/live-prices?t=" + ts, 6000),
          fetchJsonWithTimeout("/api/trade-journal?t=" + ts, 6000),
          fetchJsonWithTimeout("/api/trade-book?t=" + ts, 6000),
        ]);
        applyBookPayload(tb);
        ok = applyLivePayload(j, "Localhost 5m Live");
        if (jr && jr.timeline_notes) journalData = jr;
      } else if (isFile) {
        const [j, jr, tb] = await Promise.all([
          fetchJsonWithTimeout("http://127.0.0.1:8765/api/live-prices?t=" + ts, 3000),
          fetchJsonWithTimeout("http://127.0.0.1:8765/api/trade-journal?t=" + ts, 3000),
          fetchJsonWithTimeout("http://127.0.0.1:8765/api/trade-book?t=" + ts, 3000),
        ]);
        applyBookPayload(tb);
        ok = applyLivePayload(j, "Localhost 5m Live");
        if (jr && jr.timeline_notes) journalData = jr;
      } else {
        const [j, jr, tb] = await Promise.all([
          fetchJsonWithTimeout("./live_prices.json?t=" + ts, 6000),
          fetchJsonWithTimeout("./trade_journal.json?t=" + ts, 6000),
          fetchJsonWithTimeout("./trade_book.json?t=" + ts, 6000),
        ]);
        applyBookPayload(tb);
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
      renderPeople();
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
