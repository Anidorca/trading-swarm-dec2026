(function () {
  "use strict";

  const DATA = window.SWARM_DATA;
  if (!DATA) {
    document.body.innerHTML = "<div style='padding:40px;color:#fff;'>Failed to load portfolio_bundle.js</div>";
    return;
  }

  const PORT = DATA.portfolio;
  const TRADES = PORT.active_virtual_trades;
  const SIM_STORAGE_KEY = "apex_swarm_50_sim_v1";

  const COLORS = {
    T04: "#10b981",
    T02: "#3b82f6",
    T01: "#8b5cf6",
    T14: "#f59e0b",
  };

  let livePrices = {};
  let bookedById = {};
  let liveChfUsd = PORT.fx_chf_usd || 1.1478;
  let liveUpdatedUtc = PORT.generated_utc;
  let feedSourceLabel = "Round 1 Archive";
  const CLOSED_STATUSES = new Set(["STOPPED_OUT", "BREAKEVEN_STOP", "TP2_TRAIL_STOP", "TP3_CLOSED", "CLOSED_TIME"]);

  function absorbTradeBook(tb) {
    if (!tb || !Array.isArray(tb.trades)) return;
    tb.trades.forEach((tr) => {
      bookedById[tr.trade_id] = tr;
    });
    if (tb.fx_chf_usd) liveChfUsd = Number(tb.fx_chf_usd);
    if (tb.updated_utc) liveUpdatedUtc = tb.updated_utc;
  }
  if (window.TRADE_BOOK) absorbTradeBook(window.TRADE_BOOK);
  let activeScenario = "all";
  let councilFilter = "all";
  let simState = loadSimState();

  function loadSimState() {
    try {
      const raw = localStorage.getItem(SIM_STORAGE_KEY);
      return raw ? JSON.parse(raw) : { overrides: {}, closed: {} };
    } catch (_) {
      return { overrides: {}, closed: {} };
    }
  }
  function saveSimState() {
    try {
      localStorage.setItem(SIM_STORAGE_KEY, JSON.stringify(simState));
    } catch (_) {}
  }

  function fmtPx(px, ticker) {
    if (px === null || px === undefined || Number.isNaN(Number(px))) return "--";
    const n = Number(px);
    if (ticker === "USDCHF=X" || ticker === "EURUSD=X") return n.toFixed(4);
    if (ticker === "USDJPY=X" || ticker === "NG=F") return n.toFixed(3);
    if (Math.abs(n) < 0.01) return n.toPrecision(4);
    return n.toFixed(2);
  }
  function fmtChf(v, showSign = false) {
    const n = Number(v || 0);
    const s = n.toLocaleString("en-CH", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return (showSign && n > 0 ? "+" : "") + s + " CHF";
  }

  function getEffectivePrice(t) {
    if (simState.overrides[t.trade_id] !== undefined) {
      return Number(simState.overrides[t.trade_id]);
    }
    if (livePrices[t.ticker] !== undefined) {
      return Number(livePrices[t.ticker]);
    }
    return Number(t.live_price || t.entry_price);
  }

  function computeTradePnl(t) {
    const booked = bookedById[t.trade_id];
    const hasOverride = simState.overrides[t.trade_id] !== undefined;
    if (!hasOverride && booked && CLOSED_STATUSES.has(booked.status) && booked.final_pnl_chf !== null && booked.final_pnl_chf !== undefined) {
      const curPx = Number(booked.exit_price || booked.live_price || t.entry_price);
      const entry = Number(t.entry_price);
      const sign = t.direction === "LONG" ? 1 : -1;
      const rawMovePct = ((curPx - entry) / entry) * 100.0 * sign;
      const pnlChf = Number(booked.final_pnl_chf);
      const alloc = Number(t.allocation_chf || 1);
      const roePct = (pnlChf / alloc) * 100.0;
      return { curPx, rawMovePct, roePct, pnlChf, xMult: 1.0 + roePct / 100.0 };
    }
    const curPx = getEffectivePrice(t);
    const entry = Number(t.entry_price);
    const sign = t.direction === "LONG" ? 1 : -1;
    const rawMovePct = ((curPx - entry) / entry) * 100.0 * sign;
    const roePct = rawMovePct * Number(t.leverage);
    const cappedRoe = Math.max(-99.5, roePct);
    const pnlChf = (Number(t.allocation_chf) * cappedRoe) / 100.0;
    const xMult = 1.0 + cappedRoe / 100.0;
    return { curPx, rawMovePct, roePct: cappedRoe, pnlChf, xMult };
  }

  function formatCountdown(targetIso) {
    const ms = Date.parse(targetIso) - Date.now();
    if (Number.isNaN(ms)) return "--:--:--";
    if (ms <= 0) return "WINDOW CLOSED";
    const totalSec = Math.floor(ms / 1000);
    const d = Math.floor(totalSec / 86400);
    const h = Math.floor((totalSec % 86400) / 3600);
    const m = Math.floor((totalSec % 3600) / 60);
    const s = totalSec % 60;
    const pad = (x) => String(x).padStart(2, "0");
    return (d > 0 ? d + "d " : "") + `${pad(h)}:${pad(m)}:${pad(s)}`;
  }

  function updateRibbonAndCountdowns() {
    let totalPnl = 0;
    TRADES.forEach((t) => {
      totalPnl += computeTradePnl(t).pnlChf;
    });
    const equity = 5000.0 + totalPnl;
    const totalPct = (totalPnl / 5000.0) * 100.0;
    const xMult = equity / 5000.0;

    const eqEl = document.getElementById("top-equity");
    const pnlEl = document.getElementById("top-pnl");
    const xmEl = document.getElementById("top-xmult");
    eqEl.textContent = fmtChf(equity);
    pnlEl.textContent = `${fmtChf(totalPnl, true)} (${totalPct >= 0 ? "+" : ""}${totalPct.toFixed(2)}%)`;
    pnlEl.className = "ribbon-val mono " + (totalPnl >= 0 ? "pos" : "neg");
    xmEl.textContent = xMult.toFixed(3) + "x";
    xmEl.className = "ribbon-val mono " + (xMult >= 1 ? "pos" : "neg");

    document.getElementById("sb-chfusd").textContent = Number(liveChfUsd).toFixed(4);
    document.getElementById("sb-feed-src").textContent = feedSourceLabel;

    // Earliest upcoming exit (T01 Fri Dec 18 21:00 CET)
    const sortedExits = [...TRADES].sort((a, b) => Date.parse(a.planned_exit_time_utc) - Date.parse(b.planned_exit_time_utc));
    const nextFuture = sortedExits.find((t) => Date.parse(t.planned_exit_time_utc) > Date.now()) || sortedExits[0];
    document.getElementById("top-next-out").textContent = `${nextFuture.trade_id} · ${formatCountdown(nextFuture.planned_exit_time_utc)}`;

    // Live countdown elements inside cards/rows
    TRADES.forEach((t) => {
      const cd = formatCountdown(t.planned_exit_time_utc);
      document.querySelectorAll(`[data-countdown="${t.trade_id}"]`).forEach((el) => {
        el.textContent = cd;
      });
    });
  }

  async function refreshLivePrices() {
    const statusEl = document.getElementById("live-status-text");
    statusEl.textContent = "ARCHIVE";
    let fetched = false;

    // 1. Try local Python proxy (/api/trade-book + /api/live-prices) when running on localhost
    try {
      const proto = window.location.protocol;
      const host = window.location.hostname;
      if ((proto === "http:" || proto === "https:") && (host === "127.0.0.1" || host === "localhost")) {
        const [rb, rp] = await Promise.all([
          fetch("/api/trade-book?t=" + Date.now(), { cache: "no-store" }),
          fetch("/api/live-prices?t=" + Date.now(), { cache: "no-store" }),
        ]);
        if (rb.ok) absorbTradeBook(await rb.json());
        if (rp.ok) {
          const j = await rp.json();
          if (j && j.prices) {
            Object.assign(livePrices, j.prices);
            if (j.fx_chf && j.fx_chf.USD) liveChfUsd = j.fx_chf.USD;
            liveUpdatedUtc = j.updated_utc || liveUpdatedUtc;
            feedSourceLabel = "Round 1 Archive (Local)";
            fetched = true;
          }
        }
      }
    } catch (_) {}

    // 2. GitHub Pages / static mode: read booked ./trade_book.json & ./live_prices.json (no ECB overwrites!)
    if (!fetched) {
      try {
        const [rb, rp] = await Promise.all([
          fetch("./trade_book.json?t=" + Date.now(), { cache: "no-store" }),
          fetch("./live_prices.json?t=" + Date.now(), { cache: "no-store" }),
        ]);
        if (rb.ok) absorbTradeBook(await rb.json());
        if (rp.ok) {
          const j = await rp.json();
          if (j && j.prices) {
            Object.assign(livePrices, j.prices);
            if (j.fx_chf && j.fx_chf.USD) liveChfUsd = j.fx_chf.USD;
            liveUpdatedUtc = j.updated_utc || liveUpdatedUtc;
            feedSourceLabel = "Round 1 Archive";
            fetched = true;
          }
        }
      } catch (_) {}
    }

    const dt = new Date(liveUpdatedUtc);
    const tsStr = Number.isNaN(dt.getTime())
      ? "--"
      : dt.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
    document.getElementById("last-price-ts").textContent = `Updated: ${tsStr} (${feedSourceLabel})`;
    statusEl.textContent = "ARCHIVE";
    renderPortfolioCardsAndTable();
    updateRibbonAndCountdowns();
  }

  function renderPortfolioCardsAndTable() {
    const cardsBox = document.getElementById("active-trade-cards");
    const tbody = document.getElementById("ledger-tbody");
    cardsBox.innerHTML = "";
    tbody.innerHTML = "";

    TRADES.forEach((t) => {
      const { curPx, rawMovePct, roePct, pnlChf, xMult } = computeTradePnl(t);
      const isClosed = Boolean(simState.closed[t.trade_id]);
      const color = COLORS[t.trade_id] || "#3b82f6";
      const pnlClass = pnlChf >= 0 ? "pos" : "neg";

      // Compute visual bar position from SL (0%) to TP3 (100%)
      const span = Math.abs(t.tp3_price - t.stop_loss_price) || 1;
      const posFrac = t.direction === "LONG"
        ? Math.max(0, Math.min(1, (curPx - t.stop_loss_price) / span))
        : Math.max(0, Math.min(1, (t.stop_loss_price - curPx) / span));

      const card = document.createElement("div");
      card.className = "trade-card";
      card.style.borderTop = `3px solid ${color}`;
      card.innerHTML = `
        <div class="tc-top">
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="tc-ticker">${t.trade_id} · ${t.display_name}</span>
              <span class="badge ${t.direction === "LONG" ? "badge-long" : "badge-short"}">${t.direction} ${t.leverage}x</span>
              <span class="badge badge-blue">Council ${t.approve_count}/5</span>
              ${isClosed ? `<span class="badge badge-amber">SIM CLOSED</span>` : `<span class="badge badge-purple">ACTIVE VIRTUAL</span>`}
            </div>
            <div class="tc-meta">Placed ${t.placed_at_cet} · ${t.instrument} · ${t.units} ${t.unit_label}</div>
          </div>
          <div style="text-align:right;">
            <div class="mono ${pnlClass}" style="font-size:18px;font-weight:800;">${fmtChf(pnlChf, true)}</div>
            <div class="mono ${pnlClass}" style="font-size:11.5px;">${roePct >= 0 ? "+" : ""}${roePct.toFixed(2)}% ROE · ${xMult.toFixed(3)}x</div>
          </div>
        </div>

        <div class="tc-metrics">
          <div>
            <div class="tc-m-label">Allocation</div>
            <div class="tc-m-val mono">${t.allocation_chf.toFixed(0)} CHF</div>
            <div class="muted" style="font-size:10.5px;">${t.weight_pct}% · Notional ${t.notional_chf.toLocaleString()}</div>
          </div>
          <div>
            <div class="tc-m-label">Entry → Live</div>
            <div class="tc-m-val mono">${fmtPx(t.entry_price, t.ticker)}</div>
            <div class="mono ${pnlClass}" style="font-size:11px;">Now: ${fmtPx(curPx, t.ticker)} (${rawMovePct >= 0 ? "+" : ""}${rawMovePct.toFixed(2)}%)</div>
          </div>
          <div>
            <div class="tc-m-label">Hard Stop Loss</div>
            <div class="tc-m-val mono neg">${fmtPx(t.stop_loss_price, t.ticker)}</div>
            <div class="neg" style="font-size:10.5px;">${t.max_loss_chf} CHF (Liq ${t.liquidation_buffer_ratio}x safe)</div>
          </div>
          <div>
            <div class="tc-m-label">Target TP2 / TP3</div>
            <div class="tc-m-val mono pos">${fmtPx(t.tp2_price, t.ticker)} / ${fmtPx(t.tp3_price, t.ticker)}</div>
            <div class="pos" style="font-size:10.5px;">Ladder +${t.blended_ladder_profit_chf} CHF (${t.target_blended_roas_if_hit}x)</div>
          </div>
        </div>

        <div class="tc-timing">
          <div><strong>EXPECTED OUT:</strong> <span class="mono">${t.planned_exit_time_cet}</span> · Duration <span class="mono">${t.duration_label}</span></div>
          <div class="mono warn" style="font-weight:700;" data-countdown="${t.trade_id}">${formatCountdown(t.planned_exit_time_utc)}</div>
        </div>

        <div class="tc-why">
          <strong style="color:#9bc5ff;">WHY:</strong> ${t.why_thesis}
          <div class="muted" style="font-size:11.5px;margin-top:4px;"><strong>Playbook:</strong> ${t.legendary_playbook}</div>
        </div>

        <div class="ladder-wrap">
          <div class="ladder-labels mono">
            <span class="neg">SL ${fmtPx(t.stop_loss_price, t.ticker)}</span>
            <span>Entry ${fmtPx(t.entry_price, t.ticker)}</span>
            <span class="pos">TP1 ${fmtPx(t.tp1_price, t.ticker)}</span>
            <span class="pos">TP2 ${fmtPx(t.tp2_price, t.ticker)}</span>
            <span class="pos">TP3 ${fmtPx(t.tp3_price, t.ticker)}</span>
          </div>
          <div class="ladder-bar">
            <div class="ladder-marker" style="left:${(posFrac * 100).toFixed(1)}%;"></div>
          </div>
        </div>
      `;
      card.addEventListener("click", () => openTradeDrawer(t.trade_id));
      cardsBox.appendChild(card);

      // Ledger Row
      const tr = document.createElement("tr");
      tr.className = "clickable-row";
      tr.innerHTML = `
        <td><strong>${t.trade_id}</strong> · ${t.ticker}<br><span class="muted" style="font-size:11px;">${t.asset_class}</span></td>
        <td><span class="badge ${t.direction === "LONG" ? "badge-long" : "badge-short"}">${t.direction}</span></td>
        <td class="mono">${t.allocation_chf.toFixed(0)} CHF<br><span class="muted" style="font-size:11px;">${t.weight_pct}%</span></td>
        <td class="mono">${t.leverage}x<br><span class="muted" style="font-size:11px;">${t.notional_chf.toLocaleString()} CHF</span></td>
        <td class="mono">${fmtPx(t.entry_price, t.ticker)}<br><span class="muted" style="font-size:10.5px;">${t.placed_at_cet}</span></td>
        <td class="mono"><strong>${fmtPx(curPx, t.ticker)}</strong><br><span class="${pnlClass}" style="font-size:11px;">${rawMovePct >= 0 ? "+" : ""}${rawMovePct.toFixed(2)}%</span></td>
        <td class="mono ${pnlClass}"><strong>${fmtChf(pnlChf, true)}</strong><br><span style="font-size:11px;">${roePct >= 0 ? "+" : ""}${roePct.toFixed(1)}% · ${xMult.toFixed(2)}x</span></td>
        <td class="mono">${t.planned_exit_time_cet}<br><span class="warn" style="font-size:11px;" data-countdown="${t.trade_id}">${formatCountdown(t.planned_exit_time_utc)}</span> · <span class="muted">${t.duration_label}</span></td>
        <td class="mono" style="font-size:11px;"><span class="neg">${fmtPx(t.stop_loss_price, t.ticker)}</span> / <span class="pos">${fmtPx(t.tp1_price, t.ticker)}</span> / <span class="pos">${fmtPx(t.tp2_price, t.ticker)}</span> / <span class="pos">${fmtPx(t.tp3_price, t.ticker)}</span></td>
        <td><span class="badge badge-blue">${t.approve_count}/5</span><br><span class="muted" style="font-size:11px;">Score ${t.avg_council_score}</span></td>
      `;
      tr.addEventListener("click", () => openTradeDrawer(t.trade_id));
      tbody.appendChild(tr);
    });
  }

  function renderEquityChart() {
    const box = document.getElementById("equity-chart-box");
    const c = PORT.equity_curves_dec17_24;
    const W = 720, H = 250, padL = 58, padR = 18, padT = 18, padB = 30;
    const seriesList = [
      { key: "moonshot", label: "Moonshot (1.48x)", color: "#8b5cf6", data: c.moonshot },
      { key: "bull", label: "Bull Ladder (1.27x)", color: "#10b981", data: c.bull },
      { key: "base", label: "Base EV (1.12x)", color: "#3b82f6", data: c.base },
      { key: "bear", label: "Bear Chop (0.96x)", color: "#f43f5e", data: c.bear },
    ];
    const activeList = activeScenario === "all" ? seriesList : seriesList.filter((s) => s.key === activeScenario);
    const allVals = activeList.flatMap((s) => s.data).concat([5000]);
    const minY = Math.floor((Math.min(...allVals) - 120) / 100) * 100;
    const maxY = Math.ceil((Math.max(...allVals) + 120) / 100) * 100;

    const xFor = (i) => padL + (i / (c.dates.length - 1)) * (W - padL - padR);
    const yFor = (v) => H - padB - ((v - minY) / Math.max(1, maxY - minY)) * (H - padT - padB);

    let gridSvg = "";
    for (let k = 0; k <= 4; k++) {
      const val = minY + ((maxY - minY) * k) / 4;
      const y = yFor(val);
      gridSvg += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(255,255,255,0.06)" stroke-dasharray="3,3" />`;
      gridSvg += `<text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="#6b7892" font-size="10.5" font-family="monospace">${Math.round(val)}</text>`;
    }
    // 5000 CHF baseline
    const y5k = yFor(5000);
    gridSvg += `<line x1="${padL}" y1="${y5k}" x2="${W - padR}" y2="${y5k}" stroke="rgba(255,255,255,0.22)" stroke-dasharray="5,4" />`;

    c.dates.forEach((d, i) => {
      gridSvg += `<text x="${xFor(i)}" y="${H - 8}" text-anchor="middle" fill="#7c8aa3" font-size="11">${d}</text>`;
    });

    let paths = "";
    activeList.forEach((s) => {
      const pts = s.data.map((v, i) => `${xFor(i).toFixed(1)},${yFor(v).toFixed(1)}`).join(" ");
      paths += `<polyline fill="none" stroke="${s.color}" stroke-width="2.6" stroke-linejoin="round" points="${pts}" />`;
      const lastX = xFor(s.data.length - 1);
      const lastY = yFor(s.data[s.data.length - 1]);
      paths += `<circle cx="${lastX}" cy="${lastY}" r="4.2" fill="${s.color}" />`;
    });

    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;display:block;">${gridSvg}${paths}</svg>`;

    const strip = document.getElementById("scenario-strip");
    strip.innerHTML = PORT.scenarios.slice(1).map((sc) => {
      const cls = sc.net_pnl_chf >= 0 ? "pos" : "neg";
      return `
        <div style="background:var(--bg-elevated);border:1px solid var(--border);border-radius:10px;padding:10px;">
          <div style="font-size:11px;color:var(--text-muted);">${sc.scenario}</div>
          <div class="mono ${cls}" style="font-size:15px;font-weight:700;margin-top:2px;">${sc.ending_equity_chf.toLocaleString()} CHF</div>
          <div class="mono ${cls}" style="font-size:11px;">${sc.x_multiple.toFixed(3)}x (${sc.roas_pct >= 0 ? "+" : ""}${sc.roas_pct}%)</div>
        </div>
      `;
    }).join("");
  }

  function renderAllocationDonut() {
    const box = document.getElementById("donut-box");
    const leg = document.getElementById("alloc-legend");
    const R = 64, cx = 90, cy = 90, circ = 2 * Math.PI * R;
    let offset = 0;
    let segs = "";
    leg.innerHTML = "";

    TRADES.forEach((t) => {
      const frac = t.allocation_chf / 5000.0;
      const dash = frac * circ;
      const col = COLORS[t.trade_id];
      segs += `<circle cx="${cx}" cy="${cy}" r="${R}" fill="none" stroke="${col}" stroke-width="22" stroke-dasharray="${dash} ${circ - dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 ${cx} ${cy})" />`;
      offset += dash;

      leg.innerHTML += `
        <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;">
          <span style="display:flex;align-items:center;gap:8px;">
            <span style="width:10px;height:10px;border-radius:3px;background:${col};display:inline-block;"></span>
            <strong>${t.trade_id}</strong> ${t.ticker} (${t.leverage}x)
          </span>
          <span class="mono">${t.allocation_chf.toFixed(0)} CHF · ${t.weight_pct}%</span>
        </div>
      `;
    });

    box.innerHTML = `
      <svg width="180" height="180" viewBox="0 0 180 180">
        ${segs}
        <text x="90" y="86" text-anchor="middle" fill="#f3f6fc" font-size="16" font-weight="800" font-family="monospace">5,000</text>
        <text x="90" y="104" text-anchor="middle" fill="#8b97ae" font-size="10.5">CHF DEPLOYED</text>
      </svg>
    `;
  }

  function renderTimeline() {
    const startMs = Date.parse("2026-12-17T00:00:00Z");
    const endMs = Date.parse("2026-12-24T12:00:00Z");
    const span = endMs - startMs;

    const gantt = document.getElementById("gantt-container");
    gantt.innerHTML = TRADES.map((t) => {
      const pMs = Date.parse(t.placed_at_utc);
      const eMs = Date.parse(t.planned_exit_time_utc);
      const leftPct = Math.max(0, ((pMs - startMs) / span) * 100);
      const widthPct = Math.max(4, ((eMs - pMs) / span) * 100);
      const col = COLORS[t.trade_id];
      return `
        <div class="gantt-row">
          <div>
            <strong>${t.trade_id} · ${t.direction} ${t.ticker}</strong>
            <div class="muted mono" style="font-size:11px;">${t.allocation_chf} CHF @ ${t.leverage}x · ${t.duration_label}</div>
          </div>
          <div class="gantt-track">
            <div class="gantt-bar" style="left:${leftPct.toFixed(1)}%;width:${widthPct.toFixed(1)}%;background:${col}33;border:1px solid ${col};color:#fff;">
              Out: ${t.planned_exit_time_cet}
            </div>
          </div>
        </div>
      `;
    }).join("");

    const catalysts = [
      { time: "Thu Dec 17 · 13:00–16:30 CET", title: "BoE, ECB + EIA NatGas Draw", desc: "Super-Thursday central bank pressers + US EIA weekly NatGas draw (-43 to -50 Bcf est.) driving T02 & T14 confirmation." },
      { time: "Fri Dec 18 · 04:00–21:00 CET", title: "BoJ Hike + Triple Witching + T01 Exit", desc: "BoJ rate hike (~1.50%) + MoF >162 JPY intervention window + Q4 Triple Witching. T01 exits flat & T04 trims 35% by 21:00 CET." },
      { time: "Mon Dec 21 – Wed Dec 23 CET", title: "Pre-Christmas Seasonal Final Exits", desc: "T14 NatGas closes Mon Dec 21 18:00 CET; T02 USD/CHF closes Wed Dec 23 17:00 CET; T04 Brent closes Wed Dec 23 18:00 CET." },
    ];
    document.getElementById("catalyst-cards").innerHTML = catalysts.map((c) => `
      <div class="card">
        <div class="badge badge-amber" style="margin-bottom:8px;">${c.time}</div>
        <div style="font-weight:700;font-size:14.5px;margin-bottom:4px;">${c.title}</div>
        <div class="muted" style="font-size:12.5px;">${c.desc}</div>
      </div>
    `).join("");
  }

  function renderCouncil() {
    const biosBox = document.getElementById("council-bios");
    const statements = {};
    PORT.council_opening_statements.forEach((s) => { statements[s.council_id] = s; });

    biosBox.innerHTML = DATA.roster_council.map((c) => {
      const st = statements[c.id] || {};
      return `
        <div class="card" style="display:flex;flex-direction:column;gap:8px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
            <div>
              <div style="font-weight:700;font-size:14.5px;">${c.id} · ${c.name}</div>
              <div class="muted" style="font-size:11.5px;">Age ${c.age} · ${c.city} · ${c.title}</div>
            </div>
            <span class="badge badge-purple">${c.model}</span>
          </div>
          <div style="font-size:12px;"><strong>Family & Life:</strong> <span class="muted">${c.family} ${c.life_and_hobbies}</span></div>
          <div style="font-size:12px;"><strong>History:</strong> <span class="muted">${c.day_job_and_history}</span></div>
          <div style="background:var(--bg-elevated);border:1px solid var(--border);border-radius:8px;padding:8px;font-size:11.5px;">
            <div><span class="pos">Approved ${st.approvals_cast || 0}</span> · <span class="neg">Rejected ${st.rejections_cast || 0}</span></div>
            <div class="muted" style="margin-top:4px;">"${st.opening_statement || ""}"</div>
            <div class="neg" style="margin-top:4px;font-size:11px;"><strong>Hardest Veto:</strong> ${st.hardest_veto || ""}</div>
          </div>
        </div>
      `;
    }).join("");

    renderCouncilMatrix();
  }

  function renderCouncilMatrix() {
    const tbody = document.getElementById("council-matrix-tbody");
    let rows = PORT.all_22_evaluated;
    if (councilFilter === "approved") rows = rows.filter((r) => r.passed_gate);
    if (councilFilter === "rejected") rows = rows.filter((r) => !r.passed_gate);

    tbody.innerHTML = rows.map((r) => {
      const voteCells = r.council_votes.map((v) => {
        const cls = v.vote === "APPROVE" ? "badge-long" : "badge-short";
        return `<td><span class="badge ${cls}">${v.vote === "APPROVE" ? "YES" : "NO"} (${v.score})</span></td>`;
      }).join("");
      return `
        <tr class="clickable-row" data-ctid="${r.trade_id}">
          <td class="mono"><strong>${r.trade_id}</strong></td>
          <td><strong>${r.direction} ${r.ticker}</strong><br><span class="muted" style="font-size:11px;">${r.title} (${r.support_count} agents)</span></td>
          <td><span class="badge ${r.passed_gate ? "badge-long" : "badge-short"}">${r.approve_count}/5 ${r.passed_gate ? "PASS" : "VETO"}</span></td>
          <td class="mono">${r.avg_council_score}/10</td>
          ${voteCells}
        </tr>
      `;
    }).join("");

    tbody.querySelectorAll("tr[data-ctid]").forEach((tr) => {
      tr.addEventListener("click", () => openCouncilDrawer(tr.getAttribute("data-ctid")));
    });
  }

  function renderSwarm() {
    const divSel = document.getElementById("swarm-div-filter");
    if (divSel.options.length === 1) {
      const divs = [...new Map(DATA.roster_agents.map((a) => [a.division_id, a.division])).entries()];
      divs.forEach(([id, name]) => {
        const opt = document.createElement("option");
        opt.value = String(id);
        opt.textContent = `Div ${id}: ${name}`;
        divSel.appendChild(opt);
      });
    }

    const q = (document.getElementById("swarm-search").value || "").toLowerCase();
    const df = divSel.value;
    const pf = document.getElementById("swarm-prov-filter").value;
    const dirf = document.getElementById("swarm-dir-filter").value;

    const filtered = DATA.roster_agents.filter((a) => {
      const rep = DATA.agent_reports[a.id] || {};
      const pt = rep.primary_trade_pitch || {};
      if (df !== "all" && String(a.division_id) !== df) return false;
      if (pf !== "all" && a.provider !== pf) return false;
      if (dirf !== "all" && (pt.direction || "").toUpperCase() !== dirf) return false;
      if (q) {
        const hay = `${a.id} ${a.name} ${a.city} ${a.title} ${a.family} ${a.day_job_and_history} ${pt.ticker_or_pair} ${pt.title}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    document.getElementById("swarm-count-lbl").textContent = `Showing ${filtered.length} / 50`;
    const grid = document.getElementById("swarm-grid");
    grid.innerHTML = filtered.map((a) => {
      const rep = DATA.agent_reports[a.id] || {};
      const pt = rep.primary_trade_pitch || {};
      const dir = (pt.direction || "LONG").toUpperCase();
      return `
        <div class="trade-card" style="padding:14px;gap:8px;" data-aid="${a.id}">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;">
            <div>
              <div style="font-weight:700;font-size:14px;">${a.id} · ${a.name} (${a.age})</div>
              <div class="muted" style="font-size:11.5px;">${a.city} · ${a.title}</div>
            </div>
            <span class="badge badge-blue">${a.model}</span>
          </div>
          <div style="font-size:11.5px;color:#cbd5e1;"><strong>Pitch:</strong> <span class="badge ${dir === "LONG" ? "badge-long" : "badge-short"}">${dir} ${pt.ticker_or_pair || ""}</span> @ <span class="mono">${pt.entry_price || "--"}</span> (${pt.recommended_leverage || 1}x, Conv ${pt.conviction_1_to_10 || "-"}/10)</div>
          <div class="muted" style="font-size:11.5px;"><strong>Family & Life:</strong> ${a.family}</div>
          <div class="muted" style="font-size:11px;"><strong>Mentor:</strong> ${a.legendary_mentor_style}</div>
        </div>
      `;
    }).join("");

    grid.querySelectorAll("[data-aid]").forEach((el) => {
      el.addEventListener("click", () => openAgentDrawer(el.getAttribute("data-aid")));
    });
  }

  function renderCyclesAndStress() {
    // Seasonality bar chart
    const assets = Object.entries(DATA.quant.assets || {})
      .filter(([, v]) => v.seasonality_dec17_24 && v.seasonality_dec17_24.avg_ret_pct !== undefined)
      .map(([sym, v]) => ({ sym, avg: v.seasonality_dec17_24.avg_ret_pct, win: v.seasonality_dec17_24.win_rate_pct }))
      .sort((a, b) => b.avg - a.avg);

    const pick = assets.slice(0, 8).concat(assets.slice(-5));
    const maxAbs = Math.max(6, ...pick.map((x) => Math.abs(x.avg)));
    const W = 580, H = 280, midY = 155, barW = 28, gap = 14, padL = 34;

    let bars = `<line x1="${padL}" y1="${midY}" x2="${W - 10}" y2="${midY}" stroke="rgba(255,255,255,0.22)" />`;
    pick.forEach((it, idx) => {
      const x = padL + idx * (barW + gap);
      const h = (Math.abs(it.avg) / maxAbs) * 110;
      const y = it.avg >= 0 ? midY - h : midY;
      const col = it.avg >= 0 ? "#10b981" : "#f43f5e";
      bars += `<rect x="${x}" y="${y}" width="${barW}" height="${Math.max(2, h)}" rx="4" fill="${col}" opacity="0.88" />`;
      bars += `<text x="${x + barW / 2}" y="${it.avg >= 0 ? y - 5 : y + h + 12}" text-anchor="middle" fill="#cbd5e1" font-size="9.5" font-family="monospace">${it.avg > 0 ? "+" : ""}${it.avg.toFixed(1)}%</text>`;
      bars += `<text x="${x + barW / 2}" y="${H - 8}" text-anchor="middle" fill="#8b97ae" font-size="9" transform="rotate(-28 ${x + barW / 2} ${H - 8})">${it.sym.replace("USDT", "").replace("=X", "")}</text>`;
    });
    document.getElementById("seasonality-chart").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;">${bars}</svg>`;

    // BTC F&G Backtest
    const bt = DATA.quant.btc_extreme_fear_backtest || {};
    document.getElementById("fng-backtest-box").innerHTML = `
      <div class="table-wrap">
        <table>
          <thead><tr><th>Threshold</th><th>Horizon</th><th>Samples</th><th>Win Rate</th><th>Avg Ret</th><th>Best / Worst</th></tr></thead>
          <tbody>
            ${["fng_le_10", "fng_le_15", "fng_le_20"].flatMap((k) =>
              ["1d_forward", "3d_forward", "7d_forward"].map((h) => {
                const r = (bt[k] || {})[h] || {};
                const cls = (r.avg_pct || 0) >= 0 ? "pos" : "neg";
                return `<tr><td class="mono">${k}</td><td>${h.replace("_forward", "")}</td><td class="mono">${r.samples || 0}</td><td class="mono">${r.win_rate_pct || 0}%</td><td class="mono ${cls}">${r.avg_pct || 0}%</td><td class="mono">${r.best_pct || 0}% / ${r.worst_pct || 0}%</td></tr>`;
              })
            ).join("")}
          </tbody>
        </table>
      </div>
    `;

    // Quant top & negative funding
    const topQ = DATA.quant.top_quant_ranked || [];
    document.getElementById("quant-table-box").innerHTML = `
      <div class="table-wrap">
        <table>
          <thead><tr><th>Symbol</th><th>Quant Score</th><th>RSI(2)</th><th>Z-Score 20d</th><th>Dec 17–24 Win</th></tr></thead>
          <tbody>
            ${topQ.slice(0, 8).map((r) => `
              <tr>
                <td class="mono"><strong>${r.symbol}</strong></td>
                <td class="mono pos">${r.score}</td>
                <td class="mono">${r.rsi2 ?? "--"}</td>
                <td class="mono">${r.z20 ?? "--"}σ</td>
                <td class="mono">${r.seasonality ? r.seasonality.win_rate_pct + "% (" + r.seasonality.avg_ret_pct + "%)" : "--"}</td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;

    updateStressSim();
  }

  function updateStressSim() {
    const mult = Number(document.getElementById("stress-lev-slider").value || 1.0);
    document.getElementById("stress-lev-lbl").textContent = `${mult.toFixed(2)}x (${mult === 1 ? "Council Approved" : mult > 1 ? "Aggressive" : "Conservative"})`;

    let stopLossTot = 0, baseTot = 0, bullTot = 0, moonTot = 0;
    const warnings = [];
    TRADES.forEach((t) => {
      const lev = t.leverage * mult;
      const liqPct = 90.0 / lev;
      const safe = t.stop_distance_pct < liqPct / 1.3;
      if (!safe) warnings.push(`${t.trade_id} (${lev.toFixed(1)}x): Stop ${t.stop_distance_pct}% breaches safe buffer vs ${liqPct.toFixed(1)}% liq!`);
      stopLossTot += Math.max(-t.allocation_chf, t.max_loss_chf * mult);
      baseTot += t.blended_ladder_profit_chf * 0.72 * mult;
      bullTot += t.blended_ladder_profit_chf * mult;
      moonTot += t.tp3_profit_chf * mult;
    });

    document.getElementById("stress-results").innerHTML = `
      <div class="grid-2" style="gap:10px;margin-bottom:10px;">
        <div class="card" style="padding:12px;background:var(--bg-elevated);">
          <div class="muted" style="font-size:11px;">Worst All-Stop Equity</div>
          <div class="mono neg" style="font-size:16px;font-weight:700;">${(5000 + stopLossTot).toFixed(0)} CHF (${((5000 + stopLossTot) / 5000).toFixed(2)}x)</div>
        </div>
        <div class="card" style="padding:12px;background:var(--bg-elevated);">
          <div class="muted" style="font-size:11px;">Base EV Target</div>
          <div class="mono pos" style="font-size:16px;font-weight:700;">${(5000 + baseTot).toFixed(0)} CHF (${((5000 + baseTot) / 5000).toFixed(2)}x)</div>
        </div>
        <div class="card" style="padding:12px;background:var(--bg-elevated);">
          <div class="muted" style="font-size:11px;">Bull Ladder Target</div>
          <div class="mono pos" style="font-size:16px;font-weight:700;">${(5000 + bullTot).toFixed(0)} CHF (${((5000 + bullTot) / 5000).toFixed(2)}x)</div>
        </div>
        <div class="card" style="padding:12px;background:var(--bg-elevated);">
          <div class="muted" style="font-size:11px;">Moonshot TP3 Target</div>
          <div class="mono pos" style="font-size:16px;font-weight:700;">${(5000 + moonTot).toFixed(0)} CHF (${((5000 + moonTot) / 5000).toFixed(2)}x)</div>
        </div>
      </div>
      ${warnings.length ? `<div class="badge badge-short" style="display:block;padding:8px;">LIQUIDATION WARNING: ${warnings.join(" | ")}</div>` : `<div class="badge badge-long" style="display:block;padding:8px;">All 4 stops remain cleanly inside forced liquidation thresholds at ${mult.toFixed(1)}x.</div>`}
    `;
  }

  function renderLegendsAndGithub() {
    const gl = DATA.github_and_legends || {};
    document.getElementById("github-grid").innerHTML = (gl.github_repos_mined || []).map((r) => `
      <div class="card" style="display:flex;flex-direction:column;gap:8px;">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;">
          <a href="${r.url}" target="_blank" style="color:#7db4ff;font-weight:700;text-decoration:none;">${r.repo}</a>
          <span class="badge badge-amber">★ ${(r.stars || 0).toLocaleString()}</span>
        </div>
        <div style="font-size:11.5px;font-weight:600;color:var(--green-bright);">${r.category}</div>
        <div class="muted" style="font-size:12px;">${r.extracted_mechanics}</div>
      </div>
    `).join("");

    document.getElementById("legends-grid").innerHTML = (gl.legendary_non_luck_playbooks || []).map((l) => `
      <div class="card" style="display:flex;flex-direction:column;gap:6px;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong style="font-size:14.5px;">${l.id} · ${l.legend}</strong>
          <span class="badge badge-purple">Non-Luck Edge</span>
        </div>
        <div class="pos" style="font-size:11.5px;">${l.era_and_proof}</div>
        <div style="font-size:12.5px;">${l.core_principle}</div>
        <div class="muted" style="font-size:12px;"><strong>1–7d Execution Rule:</strong> ${l["1_to_7_day_rule"]}</div>
      </div>
    `).join("");
  }

  function openDrawer(html) {
    document.getElementById("drawer-content").innerHTML = html;
    document.getElementById("drawer-backdrop").classList.add("open");
  }
  function closeDrawer() {
    document.getElementById("drawer-backdrop").classList.remove("open");
  }

  function openTradeDrawer(tid) {
    const t = TRADES.find((x) => x.trade_id === tid);
    if (!t) return;
    const { curPx, roePct, pnlChf } = computeTradePnl(t);
    const minSlider = Math.min(t.stop_loss_price, t.tp3_price) * 0.985;
    const maxSlider = Math.max(t.stop_loss_price, t.tp3_price) * 1.015;
    const step = (maxSlider - minSlider) / 200;

    openDrawer(`
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div>
          <h2 style="margin:0;font-size:18px;">${t.trade_id} · ${t.display_name}</h2>
          <div class="muted" style="font-size:12px;">Placed ${t.placed_at_cet} → Out ${t.planned_exit_time_cet} (${t.duration_label})</div>
        </div>
        <button class="btn" id="drawer-close">Close</button>
      </div>

      <div class="card" style="background:var(--card);">
        <div style="display:flex;justify-content:space-between;margin-bottom:10px;">
          <span class="badge ${t.direction === "LONG" ? "badge-long" : "badge-short"}">${t.direction} ${t.leverage}x · ${t.allocation_chf} CHF</span>
          <strong class="mono ${pnlChf >= 0 ? "pos" : "neg"}" id="dr-pnl">${fmtChf(pnlChf, true)} (${roePct.toFixed(2)}%)</strong>
        </div>
        <label style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:6px;">
          <span>Interactive What-If Price Simulator</span>
          <strong class="mono" id="dr-px-lbl">${fmtPx(curPx, t.ticker)}</strong>
        </label>
        <input type="range" id="dr-slider" min="${minSlider}" max="${maxSlider}" step="${step}" value="${curPx}" style="width:100%;margin-bottom:10px;" />
        <div style="display:flex;flex-wrap:wrap;gap:6px;">
          <button class="btn btn-red" id="sim-sl">Hit Stop (${fmtPx(t.stop_loss_price, t.ticker)})</button>
          <button class="btn btn-green" id="sim-tp1">Hit TP1 (${fmtPx(t.tp1_price, t.ticker)})</button>
          <button class="btn btn-green" id="sim-tp2">Hit TP2 (${fmtPx(t.tp2_price, t.ticker)})</button>
          <button class="btn btn-green" id="sim-tp3">Hit TP3 (${fmtPx(t.tp3_price, t.ticker)})</button>
          <button class="btn" id="sim-toggle-close">${simState.closed[t.trade_id] ? "Reopen Virtual" : "Mark Closed"}</button>
          <button class="btn" id="sim-clear-one">Live Market</button>
        </div>
      </div>

      <div class="card">
        <div style="font-weight:700;margin-bottom:6px;">Thesis, Entry Trigger & Exit Rules</div>
        <p style="margin:0 0 8px;font-size:12.5px;">${t.why_thesis}</p>
        <p class="muted" style="margin:0 0 6px;font-size:12px;"><strong>Entry Condition:</strong> ${t.entry_trigger_note}</p>
        <p class="muted" style="margin:0 0 6px;font-size:12px;"><strong>Trailing / Trim Rule:</strong> ${t.trailing_stop_rule}</p>
        <p class="warn" style="margin:0;font-size:12px;"><strong>Time Stop:</strong> ${t.time_stop_rule}</p>
      </div>

      <div class="card">
        <div style="font-weight:700;margin-bottom:8px;">5-Head Council Verdicts (${t.approve_count}/5 Approved)</div>
        ${t.council_votes.map((v) => `
          <div style="padding:8px 0;border-bottom:1px solid rgba(255,255,255,0.06);font-size:12px;">
            <div style="display:flex;justify-content:space-between;margin-bottom:3px;">
              <strong>${v.council_id} ${v.name}</strong>
              <span class="badge ${v.vote === "APPROVE" ? "badge-long" : "badge-short"}">${v.vote} (${v.score}/10)</span>
            </div>
            <div class="muted">${v.critique}</div>
          </div>
        `).join("")}
      </div>
    `);

    document.getElementById("drawer-close").onclick = closeDrawer;
    const setOverride = (px) => {
      simState.overrides[t.trade_id] = px;
      saveSimState();
      renderPortfolioCardsAndTable();
      updateRibbonAndCountdowns();
      openTradeDrawer(tid);
    };
    document.getElementById("dr-slider").oninput = (e) => {
      const px = Number(e.target.value);
      simState.overrides[t.trade_id] = px;
      saveSimState();
      const res = computeTradePnl(t);
      document.getElementById("dr-px-lbl").textContent = fmtPx(px, t.ticker);
      const pe = document.getElementById("dr-pnl");
      pe.textContent = `${fmtChf(res.pnlChf, true)} (${res.roePct.toFixed(2)}%)`;
      pe.className = "mono " + (res.pnlChf >= 0 ? "pos" : "neg");
      renderPortfolioCardsAndTable();
      updateRibbonAndCountdowns();
    };
    document.getElementById("sim-sl").onclick = () => setOverride(t.stop_loss_price);
    document.getElementById("sim-tp1").onclick = () => setOverride(t.tp1_price);
    document.getElementById("sim-tp2").onclick = () => setOverride(t.tp2_price);
    document.getElementById("sim-tp3").onclick = () => setOverride(t.tp3_price);
    document.getElementById("sim-toggle-close").onclick = () => {
      simState.closed[t.trade_id] = !simState.closed[t.trade_id];
      saveSimState();
      renderPortfolioCardsAndTable();
      openTradeDrawer(tid);
    };
    document.getElementById("sim-clear-one").onclick = () => {
      delete simState.overrides[t.trade_id];
      saveSimState();
      renderPortfolioCardsAndTable();
      updateRibbonAndCountdowns();
      openTradeDrawer(tid);
    };
  }

  function openCouncilDrawer(tid) {
    const r = PORT.all_22_evaluated.find((x) => x.trade_id === tid);
    if (!r) return;
    openDrawer(`
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div>
          <h2 style="margin:0;font-size:18px;">${r.trade_id} · ${r.direction} ${r.ticker}</h2>
          <div class="muted" style="font-size:12px;">${r.title} · Swarm Support: ${r.supporting_agent_ids.join(", ")}</div>
        </div>
        <button class="btn" onclick="document.getElementById('drawer-backdrop').classList.remove('open')">Close</button>
      </div>
      <div class="badge ${r.passed_gate ? "badge-long" : "badge-short"}">${r.approve_count}/5 Council Decision (${r.passed_gate ? "APPROVED" : "REJECTED GRAVEYARD"}) · Avg Score ${r.avg_council_score}/10</div>
      ${r.council_votes.map((v) => `
        <div class="card">
          <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
            <strong>${v.council_id} · ${v.name} (${v.model})</strong>
            <span class="badge ${v.vote === "APPROVE" ? "badge-long" : "badge-short"}">${v.vote} · ${v.score}/10 · ${v.rec_leverage}x</span>
          </div>
          <p style="margin:0 0 6px;font-size:12.5px;">${v.critique}</p>
          ${v.condition ? `<div class="muted" style="font-size:11.5px;"><strong>Condition:</strong> ${v.condition}</div>` : ""}
        </div>
      `).join("")}
    `);
  }

  function openAgentDrawer(aid) {
    const a = DATA.roster_agents.find((x) => x.id === aid);
    const rep = DATA.agent_reports[aid] || {};
    const pt = rep.primary_trade_pitch || {};
    if (!a) return;
    openDrawer(`
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div>
          <h2 style="margin:0;font-size:18px;">${a.id} · ${a.name} (${a.age})</h2>
          <div class="muted" style="font-size:12px;">${a.city}, ${a.nationality} · ${a.title}</div>
        </div>
        <button class="btn" onclick="document.getElementById('drawer-backdrop').classList.remove('open')">Close</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <span class="badge badge-blue">Div ${a.division_id}: ${a.division}</span>
        <span class="badge badge-purple">${a.provider} / ${a.model}</span>
      </div>
      <div class="card">
        <div style="font-weight:700;margin-bottom:6px;">Human Biography & Life</div>
        <p style="margin:0 0 6px;font-size:12.5px;"><strong>Family:</strong> ${a.family}</p>
        <p style="margin:0 0 6px;font-size:12.5px;"><strong>Career & Job:</strong> ${a.day_job_and_history}</p>
        <p style="margin:0 0 6px;font-size:12.5px;"><strong>Life & Hobbies:</strong> ${a.life_and_hobbies}</p>
        <p style="margin:0 0 6px;font-size:12.5px;"><strong>Trading Edge:</strong> <span class="pos">${a.trading_edge}</span></p>
        <p style="margin:0;font-size:12.5px;"><strong>Blind Spot:</strong> <span class="neg">${a.blind_spot}</span></p>
      </div>
      <div class="card">
        <div style="font-weight:700;margin-bottom:6px;">Live Signal & Primary Pitch (${pt.direction || ""} ${pt.ticker_or_pair || ""})</div>
        <p style="margin:0 0 8px;font-size:12.5px;">${rep.market_regime_read || ""}</p>
        <div class="mono" style="font-size:12px;margin-bottom:8px;">Entry ${pt.entry_price} · SL ${pt.stop_loss_price} · TP1/2/3 ${pt.tp1_price}/${pt.tp2_price}/${pt.tp3_price} · ${pt.recommended_leverage}x · ${pt.duration_hours}h</div>
        <ul style="margin:0;padding-left:18px;font-size:12px;color:var(--text-muted);">
          ${(rep.live_signals_and_sources || []).map((s) => `<li>${s}</li>`).join("")}
        </ul>
      </div>
    `);
  }

  // Event Wiring
  document.getElementById("drawer-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "drawer-backdrop") closeDrawer();
  });

  document.querySelectorAll("#nav-list .nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#nav-list .nav-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.getAttribute("data-tab");
      document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
      document.getElementById("tab-" + tab).classList.add("active");
    });
  });

  document.querySelectorAll("#scen-toggles .pill").forEach((p) => {
    p.addEventListener("click", () => {
      document.querySelectorAll("#scen-toggles .pill").forEach((x) => x.classList.remove("active"));
      p.classList.add("active");
      activeScenario = p.getAttribute("data-scen");
      renderEquityChart();
    });
  });

  document.querySelectorAll("#council-filter .pill").forEach((p) => {
    p.addEventListener("click", () => {
      document.querySelectorAll("#council-filter .pill").forEach((x) => x.classList.remove("active"));
      p.classList.add("active");
      councilFilter = p.getAttribute("data-cfilter");
      renderCouncilMatrix();
    });
  });

  ["swarm-search", "swarm-div-filter", "swarm-prov-filter", "swarm-dir-filter"].forEach((id) => {
    document.getElementById(id).addEventListener("input", renderSwarm);
    document.getElementById(id).addEventListener("change", renderSwarm);
  });

  document.getElementById("stress-lev-slider").addEventListener("input", updateStressSim);
  document.getElementById("btn-refresh-live").addEventListener("click", refreshLivePrices);
  document.getElementById("btn-reset-sim").addEventListener("click", () => {
    simState = { overrides: {}, closed: {} };
    saveSimState();
    renderPortfolioCardsAndTable();
    updateRibbonAndCountdowns();
  });

  // Boot Sequence
  renderPortfolioCardsAndTable();
  renderEquityChart();
  renderAllocationDonut();
  renderTimeline();
  renderCouncil();
  renderSwarm();
  renderCyclesAndStress();
  renderLegendsAndGithub();
  updateRibbonAndCountdowns();
  refreshLivePrices();

  setInterval(updateRibbonAndCountdowns, 1000);
  setInterval(refreshLivePrices, 30000);
})();
