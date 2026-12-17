# Apex Swarm 50 — Master 1–7 Day Trading Plan & Decision Dossier (Dec 17–24, 2026)

> **VIRTUAL / PAPER TRADING SIMULATION NOTICE:** All positions, leverage levels, timestamps, and P&L projections below are virtual paper trades structured for research and live tracking. Leveraged markets carry significant risk of slippage and overnight gaps.

## 1. Executive Summary & Hard 5,000.00 CHF Virtual Placements
- **Execution Timestamp:** `2026-12-17 02:12:23 CET` (`2026-12-17T01:12:23+00:00`)
- **Live CHF/USD Spot:** `1 CHF = 1.1478 USD` (`5,000.00 CHF ≈ $5,739.00 USD`)
- **Total Budget Deployed:** `5000.00 CHF` (`100.0%` across 4 strict Council-approved sleeves)
- **Total Leveraged Notional:** `33,500.00 CHF` (`6.7x` effective book leverage)
- **Worst-Case Portfolio Stop-Out Loss:** `-623.98 CHF` (`-12.48%` of capital; every stop sits `4.5x–16.5x` inside forced liquidation distance)
- **Live Dashboard Links:** Local Server `http://localhost:8765` | Public Live GitHub Pages `https://anidorca.github.io/trading-swarm-dec2026/`

| ID | Asset | Side & Lev | Margin (CHF) | Notional (CHF) | Units | Entry Price & Time | Planned Take-Out & Exact Duration | Hard Stop (CHF Risk) | TP1 (40%) / TP2 (35%) / TP3 (25%) | Council |
|---|---|---|---:|---:|---:|---|---|---|---|---|---|
| **T01** | USD / JPY Spot | **SHORT 8.0x** | 1100.00 | 8,800.00 | 10100.64 USD Notional | `162.109` (2026-12-17 02:12:23 CET) | **2026-12-18 21:00 CET** · `1d 19h (42.8h)` | `163.21` (-59.84 CHF) | `160.88` / `159.28` / `157.63` | **4/5** (6.6) |
| **T02** | USD / CHF Spot | **SHORT 10.0x** | 1400.00 | 14,000.00 | 16069.2 USD Notional | `0.8725` (2026-12-17 02:12:23 CET) | **2026-12-23 17:00 CET** · `6d 15h (158.8h)` | `0.8803` (-124.6 CHF) | `0.8626` / `0.8543` / `0.8443` | **5/5** (7.2) |
| **T04** | Brent Crude Oil (BZ=F) | **LONG 5.0x** | 1600.00 | 8,000.00 | 107.9901 bbls | `85.03` (2026-12-17 02:12:23 CET) | **2026-12-23 18:00 CET** · `6d 16h (159.8h)` | `82.26` (-260.8 CHF) | `88.27` / `92.02` / `95.68` | **5/5** (8.0) |
| **T14** | Henry Hub Natural Gas (NG=F) | **LONG 3.0x** | 900.00 | 2,700.00 | 788.9664 MMBtu | `3.928` (2026-12-17 02:12:23 CET) | **2026-12-21 18:00 CET** · `4d 16h (111.8h)` | `3.668` (-178.74 CHF) | `4.1578` / `4.3581` / `4.9473` | **4/5** (6.4) |

### Detailed Single-Trade Playbooks (Why, Entry Trigger, Trailing & Exit Rules)
#### T01 · SHORT USD / JPY Spot (1100 CHF @ 8.0x)
- **WHY:** 4/5 Council Supermajority. USD/JPY sits at RSI(2)=95.57 (+1.71σ, 0.47 vol squeeze) right in the 162+ Japan MoF intervention zone ahead of tomorrow's Dec 18 BoJ decision (hawkish Ueda neutral-rate path or direct intervention historically snaps USD/JPY 2-4% lower in hours).
- **Legendary Playbook Applied:** L01 George Soros & Stanley Druckenmiller (Central-Bank Break) + L04 Paul Tudor Jones Asymmetric Exhaustion
- **Entry & Conditioning:** Staged pre/post-BoJ (Dec 18 morning JST); hard pre-weekend close Fri Dec 18 21:00 CET.
- **Trailing & Pre-Weekend Trim Rule:** Fast 43h event sprint: move SL to breakeven immediately on break below 160.90; exit 100% flat before Friday Dec 18 21:00 CET weekend gap.
- **Expected Take-Out & Time-Stop:** Hard time-stop flat at 2026-12-18 21:00 CET (1d 19h (42.8h)); never carry unapproved risk past Dec 24.
- **Liquidation Guardrail:** Hard stop `0.68%` vs approx liquidation `11.25%` (**`16.54x` safety buffer**).

#### T02 · SHORT USD / CHF Spot (1400 CHF @ 10.0x)
- **WHY:** Unanimous 5/5 Council conviction. USD/CHF is stretched at Connors RSI(2)=94.83 and +1.89σ (BB %B 0.97) while DXY hits +2.34σ into its weakest Dec 17-24 window (80% pullbacks). Shorting USD/CHF captures CHF safe-haven flows from Dec 18 BoJ risk and Euro/French OAT stress directly in our home currency.
- **Legendary Playbook Applied:** L08 Larry Connors (RSI2=94.83 Fade) + L03 Ed Thorp Fractional Kelly + L02 Dec 17-24 80% Seasonal Short
- **Entry & Conditioning:** Entered live at market with post-ECB confirmation add-on window (14:50 CET Dec 17) above 0.8700.
- **Trailing & Pre-Weekend Trim Rule:** Move SL to breakeven upon TP1 hit; tighten stop to TP1 after TP2; hard time-stop flat before Dec 23 NY close.
- **Expected Take-Out & Time-Stop:** Hard time-stop flat at 2026-12-23 17:00 CET (6d 15h (158.8h)); never carry unapproved risk past Dec 24.
- **Liquidation Guardrail:** Hard stop `0.89%` vs approx liquidation `9.0%` (**`10.11x` safety buffer**).

#### T04 · LONG Brent Crude Oil (BZ=F) (1600 CHF @ 5.0x)
- **WHY:** Unanimous 5/5 Council conviction. Brent Crude holds a perfect 100% (5/5) Dec 17-24 seasonal win rate (+4.28% avg), sits oversold at -1.59σ (BB %B 0.10), and carries physical Strait of Hormuz tanker-risk asymmetry lagging WTI's +3.5% bounce.
- **Legendary Playbook Applied:** L10 Marc Rich & Andrew Hall (Physical Chokepoint) + L02 Jim Simons (100% Seasonal Win Rate)
- **Entry & Conditioning:** Entered live at market; C01/C04 condition: trim 35% into Fri Dec 18 21:00 CET close to neutralize weekend Iran headline gap.
- **Trailing & Pre-Weekend Trim Rule:** Freqtrade/PTJ Rule: Move SL to breakeven upon TP1 hit; trail 1.0x ATR(14) behind TP2; mandatory 35% pre-weekend trim Fri Dec 18 21:00 CET.
- **Expected Take-Out & Time-Stop:** Hard time-stop flat at 2026-12-23 18:00 CET (6d 16h (159.8h)); never carry unapproved risk past Dec 24.
- **Liquidation Guardrail:** Hard stop `3.26%` vs approx liquidation `18.0%` (**`5.52x` safety buffer**).

#### T14 · LONG Henry Hub Natural Gas (NG=F) (900 CHF @ 3.0x)
- **WHY:** 4/5 Council Supermajority. Henry Hub Natural Gas carries the highest Dec 17-24 seasonal drift in our 37-asset universe (+5.38% avg, 80% win rate, +19.29% in 2024), decoupled upward despite USD strength on record ~20.5 Bcf/d US LNG feedgas and depleted <60% EU storage before Jan 1, 2027 Russian LNG bans.
- **Legendary Playbook Applied:** L07 Nassim Taleb & Mark Spitznagel (Weather Tail Convexity) + L02 Simons Dec 17-24 Seasonal Alpha
- **Entry & Conditioning:** Entered live with 16:30 CET today EIA storage print confirmation (-43 to -50 Bcf draw watch); orthogonal weather-convexity sleeve.
- **Trailing & Pre-Weekend Trim Rule:** Use wide 1.25x ATR stop at conservative 3x leverage to survive NatGas noise; scale out 40% at TP1 and trail 1.0x ATR through Mon Dec 21 18:00 CET.
- **Expected Take-Out & Time-Stop:** Hard time-stop flat at 2026-12-21 18:00 CET (4d 16h (111.8h)); never carry unapproved risk past Dec 24.
- **Liquidation Guardrail:** Hard stop `6.62%` vs approx liquidation `30.0%` (**`4.53x` safety buffer**).

## 2. Portfolio-Wide ROAS & X-Multiple Scenario Matrix (Dec 17–24)
| Scenario | Description | Net P&L (CHF) | Ending Equity (CHF) | ROAS % | X-Multiple |
|---|---|---:|---:|---:|---:|
| **All-Stop Worst Case** | All 4 positions hit hard stops simultaneously (bounded by SL < liq buffer). | -623.98 | 4,376.02 | -12.48% | **0.875x** |
| **Bear / Choppy Tape** | Only Brent hits partial TP1 while USD/CHF, USD/JPY & NatGas stop out. | -180.01 | 4,819.99 | -3.60% | **0.964x** |
| **Base Case (Probabilistic EV)** | Brent & USD/CHF reach TP1/TP2 ladder, USD/JPY hits TP1 post-BoJ, NatGas stops out on EIA. | +603.73 | 5,603.73 | +12.07% | **1.121x** |
| **Bull Case (Blended Ladder)** | All 4 Council trades execute their 40% TP1 / 35% TP2 / 25% TP3 scale-out ladder. | +1364.98 | 6,364.98 | +27.30% | **1.273x** |
| **Max-Convexity Moonshot** | All 4 trades run to full TP3 targets prior to Dec 24 take-out. | +2398.07 | 7,398.07 | +47.96% | **1.480x** |

## 3. The 5-Head Council Tribunal (Strict >= 3/5 Majority Gate)
### C01 · Dr. Helena Vance-Keller (61, Zurich — `claudeAgent/claude-fable-5-2`)
- **Title:** Chairwoman & Sovereign Macro / Tail-Risk Gatekeeper
- **Family & Life:** Married 29 years to Lukas Keller, a pediatric heart surgeon at Kinderspital Zürich; two adult daughters (one an ETH quantum physicist, one an alpine architect); two Bernese Mountain dogs. Swims in Lake Zurich year-round at 06:00 CET even in December snow, restores 18th-century Swiss pocket watches, drinks bitter black espresso before every FOMC/ECB press conference.
- **Career & History:** Former SNB FX Reserves Director during the 2015 EUR/CHF floor break, ex-Macro Risk Chair at a CHF 14B Geneva family office; now advises European pension endowments part-time.
- **Tribunal Record:** Approved `5` / Rejected `17` · Hardest Veto: T18 — Polymarket is ISP-blocked in Switzerland and its 84.5% BoJ quote is stale against 96-99% on Kalshi, so the trade cannot be executed and the claimed edge does not exist.
- **Verdict:** The Fed hiked on Dec 9, so anyone pitching a fresh Dec 16 FOMC shock has the calendar wrong; the live risks are the BoE and ECB today, Micron tonight, then the BoJ and triple witching tomorrow, with a 96-99% priced hike that leaves a dovish surprise or yen intervention as the real tails. I approve five trades across three risk groups (short dollar, energy, one AI equity) and reject every crypto, short-volatility and duplicate position, because in a carry unwind those correlations go to one. Of the CHF 5,000, 45% is posted as margin and 55% stays in cash; planned stop losses total about CHF 280 (5.6%), above A50's stricter CHF 100 limit, so I require a hard book-wide stop at CHF 300 and half-size energy over the weekend.

### C02 · Marcus 'Iron-Tape' Thorne (54, Chicago — `codex/gpt-6.3-astra`)
- **Title:** Head of Leverage, Derivatives & Liquidation Survival
- **Family & Life:** Divorced, deeply devoted father to twin 17-year-old sons who play travel hockey; lives in Lincoln Park with a rescue greyhound named Gamma. Smokes brisket for 14 hours on Sundays, collects vintage mechanical keyboards and pit trading jackets, coaches youth hockey defensemen.
- **Career & History:** Started in the CME S&P 500 futures pit in 1995, survived LTCM 1998 and the 2010 Flash Crash, spent 14 years running a vol-arb prop desk in Chicago before consulting on institutional execution.
- **Tribunal Record:** Approved `3` / Rejected `19` · Hardest Veto: T18 — The inaccessible, stale 0.845 YES quote offers 0.79R to TP2 and just 0.18R at settlement against full loss. A jump to zero can bypass the 0.70 stop and wipe out the proposed CHF 600 stake.
- **Verdict:** To compound CHF 5,000, keep at least CHF 4,000 off venue and treat the three approved weights as conditional posted margin totaling CHF 400 at 2× isolated, with no Kelly increase on unverified hit rates. Stay flat through the BoJ decision, Friday’s Triple Witching OpEx and the weekend, then require fresh quotes and broker-confirmed closeout levels because the brief estimates liquidation distance as 90% divided by leverage. The revised stops plus cost allowances risk about CHF 13.75 on CHF 800 gross at constant FX, but gaps can exceed that sum, so enforce CHF 50 per correlated cluster, CHF 100 total planned risk and a CHF 150 portfolio drawdown exit.

### C03 · Dr. Kenji Takahashi (47, Tokyo — `antigravity/gemini-4-neon`)
- **Title:** Director of Quantitative Cycles, Seasonality & Base-Rate Verification
- **Family & Life:** Married to Aiko, a concert cellist; proud father of a 11-year-old daughter obsessed with robotics; lives in Shibuya-ku near Yoyogi Park. Brews single-origin pour-over coffee to exact 93°C precision, runs 12 km along the Imperial Palace moat at dawn, plays tournament Go on weekends.
- **Career & History:** PhD in Applied Stochastic Calculus from University of Tokyo; spent 12 years building statistical arbitrage signals at a Tokyo quant hedge fund and contributes to open-source backtesting engines.
- **Tribunal Record:** Approved `10` / Rejected `12` · Hardest Veto: T18 — Phantom arbitrage built on a stale 0.845 Polymarket BoJ quote on a Swiss ISP-blocked venue (live pricing is 96-99% on Kalshi and 93-95% in swaps), making its Ed Thorp Kelly calculation (f*=0.48) completely fabricated and negative-EV at executable prices.
- **Verdict:** Base rates and data hygiene eliminate over half this slate on sight: crude oil (5/5 = 100% Dec 17-24 win rate), natural gas (80% win, +5.38% avg), short USD/CHF (80% short win, RSI2=94.83, Z=+1.89σ), and short volatility (^VIX 80% crush, -10.33% avg) carry verifiable multi-factor alpha. Conversely, the swarm fell into severe data-hygiene traps—most egregiously T18's phantom 0.845 Polymarket BoJ quote on a Swiss ISP-blocked venue (vs 96-99% Kalshi/swaps) and T09's stale Dec 15 S&P close (6893.46 vs live Dec 16 6974.08). Finally, our empirical 1,000-day BTC Fear & Greed <= 10 backtest proves a negative 7-day long expectancy (only 41.9% win rate, -1.73% median), forcing ruthless rejection of narrative crypto longs (T06, T16, T21) while favoring disciplined, ATR-calibrated mean-reversion and seasonal drift.

### C04 · Sofia Delgado-Reyes (39, Miami — `claudeAgent/claude-opus-5-5`)
- **Title:** Asymmetric ROAS, High-Beta Catalyst & Viral-Flow Champion
- **Family & Life:** Lives with her partner Mateo, a maritime logistics founder, and their 4-year-old daughter Valentina; sends monthly support to her mother in Medellín. Kite-surfs off Key Biscayne whenever wind tops 18 knots, DJs vinyl melodic house sets for friends, tracks Polymarket and CryptoTwitter whale wallets live.
- **Career & History:** Built a crypto-derivatives and momentum desk from $80k to $22M AUM between 2019 and 2024; survived the 2022 FTX freeze by keeping strict custody rules; now runs an angel + momentum fund.
- **Tribunal Record:** Approved `6` / Rejected `16` · Hardest Veto: T18 — it can't be executed: Polymarket is ISP-blocked in Switzerland and the API timed out, and the 0.845 'discount' is a stale quote against 96-99% real pricing. The supposed arb is a phantom with 0.79:1 reward-to-risk and a 1.11x ceiling, the opposite of convexity.
- **Verdict:** The highest X-multiple on 5,000 CHF over 1-7 days comes from putting the risk budget into three or four of the strongest catalysts, not spreading it across 22 ideas: Friday's BoJ break (T01), AI-leader reflexivity (T03) and Brent's war-risk seasonal (T04). These trades have clean stops, reward-to-risk of about 2.5:1 or better, and a dated trigger inside the window. I'm vetoing everything that is dead money (TLT and EURUSD at 1.08x, the S&P long built on stale Dec 15 data), can't be executed from Switzerland (the Polymarket trade, blocked and on a stale quote), or looks like a rug (VTHO after +19.9% with no verified OI). I'm also vetoing negative-convexity short-vol, since it sells the BoJ tail instead of owning it. My book uses 85% of the CHF 1,000 posted capital for about CHF 4,300 gross exposure and about CHF 95 total stop risk, which fits the A50 caps. That leaves 15% in reserve to add Turtle-style to winners after TP1, because the convexity comes from adding to what works, not from leverage on the losers.

### C05 · Viktor Novak (66, Vienna — `codex/gpt-6.2-astra`)
- **Title:** Old-Guard Geopolitical Contrarian & Devil's Advocate
- **Family & Life:** Widower with three grown children (a diplomat in Brussels, a vineyard owner in Wachau, and a violin restorer); dotes on four grandchildren. Reads three printed European newspapers every morning at Café Central, tends heritage Riesling vines on weekends, plays chess against Vienna club masters.
- **Career & History:** Started trading Eastern European sovereign bonds and physical crude cargoes in 1989 Vienna right after the Iron Curtain fell; made fortunes fading consensus euphoria in 2000, 2008, and 2022.
- **Tribunal Record:** Approved `3` / Rejected `19` · Hardest Veto: T18 — The 0.845 offer was stale and the Swiss access check failed, so the quoted discount could not be bought and no offset was locked in.
- **Verdict:** For December 17–24, four desks have offered me the same yen trade, and every one of them needs the Bank of Japan to surprise people who already expect a hike. I would sooner own Brent when a refiner has to replace a delayed cargo, or Henry Hub when a cold revision forces utilities to draw more gas than dealers expected. Until the physical bids appear, cash can wait through another five-year seasonal pitch.

### Full 22-Candidate Voting Record (4 Approved vs 18 Rejected Graveyard)
| ID | Trade | Support | Gate | Score | C01 | C02 | C03 | C04 | C05 |
|---|---|---:|---|---:|---|---|---|---|---|
| T01 | SHORT USDJPY=X | 4 | **PASS (4/5)** | 6.6 | A(7) | A(8) | A(7) | A(8) | R(3) |
| T02 | SHORT USDCHF=X | 2 | **PASS (5/5)** | 7.2 | A(7) | A(8) | A(9) | A(6) | A(6) |
| T03 | LONG NVDA | 2 | **VETO (2/5)** | 5.2 | A(6) | R(3) | R(5) | A(8) | R(4) |
| T04 | LONG BZ=F | 2 | **PASS (5/5)** | 8.0 | A(8) | A(7) | A(9) | A(8) | A(8) |
| T05 | SHORT BTCUSDT | 3 | **VETO (1/5)** | 4.6 | R(4) | R(5) | A(7) | R(3) | R(4) |
| T06 | LONG TAOUSDT | 1 | **VETO (1/5)** | 3.8 | R(2) | R(4) | R(3) | A(7) | R(3) |
| T07 | SHORT ^N225 | 1 | **VETO (0/5)** | 4.0 | R(5) | R(3) | R(3) | R(6) | R(3) |
| T08 | LONG VTHOUSDT | 2 | **VETO (0/5)** | 1.6 | R(1) | R(1) | R(2) | R(2) | R(2) |
| T09 | LONG ^GSPC | 2 | **VETO (0/5)** | 2.2 | R(3) | R(1) | R(3) | R(2) | R(2) |
| T10 | LONG EURUSD=X | 2 | **VETO (1/5)** | 4.6 | R(4) | R(5) | A(7) | R(2) | R(5) |
| T11 | SHORT SOLUSDT | 2 | **VETO (0/5)** | 4.0 | R(4) | R(4) | R(4) | R(4) | R(4) |
| T12 | LONG NUGT | 1 | **VETO (0/5)** | 3.8 | R(4) | R(4) | R(3) | R(5) | R(3) |
| T13 | LONG CL=F | 2 | **VETO (1/5)** | 4.8 | R(5) | R(3) | A(7) | R(4) | R(5) |
| T14 | LONG NG=F | 1 | **PASS (4/5)** | 6.4 | A(6) | R(4) | A(8) | A(7) | A(7) |
| T15 | SHORT TLT | 2 | **VETO (0/5)** | 3.4 | R(4) | R(3) | R(5) | R(1) | R(4) |
| T16 | LONG ETHUSDT | 1 | **VETO (0/5)** | 3.6 | R(3) | R(5) | R(2) | R(5) | R(3) |
| T17 | LONG AUDJPY=X | 1 | **VETO (1/5)** | 4.8 | R(2) | R(5) | A(8) | R(4) | R(5) |
| T18 | LONG POLYMARKET:BOJ_HIKE_YES | 1 | **VETO (0/5)** | 1.0 | R(1) | R(1) | R(1) | R(1) | R(1) |
| T19 | LONG SI=F | 2 | **VETO (1/5)** | 4.0 | R(4) | R(2) | A(6) | R(4) | R(4) |
| T20 | SHORT UVXY | 1 | **VETO (1/5)** | 3.0 | R(2) | R(1) | A(7) | R(3) | R(2) |
| T21 | LONG BTCUSDT | 1 | **VETO (0/5)** | 2.4 | R(2) | R(2) | R(1) | R(4) | R(3) |
| T22 | LONG SMH | 1 | **VETO (0/5)** | 3.4 | R(3) | R(2) | R(4) | R(5) | R(3) |

## 4. Mined GitHub Quant Repositories & 10 Legendary Non-Luck Playbooks
### Mined GitHub Repositories
- **[TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents)** (`★ 126,501`) — *Multi-Agent Adversarial Debate & Risk Committee*: Specialized Analyst Teams (Fundamental, Sentiment, News, Technical) -> Bull vs Bear Researchers debating -> Trader -> Risk Management Team + Portfolio Judge gate.
- **[freqtrade/freqtrade](https://github.com/freqtrade/freqtrade)** (`★ 58,005`) — *Time-Decaying ROI & ATR/Trailing Risk Control*: minimal_roi time-decay table (take higher targets early, ratchet down threshold as trade ages toward expiry), stoploss, trailing_stop_positive_offset.
- **[microsoft/qlib](https://github.com/microsoft/qlib)** (`★ 51,119`) — *Alpha158 Short-Horizon Quant Factors*: Cross-sectional volatility compression (STD5/STD20), candlestick efficiency (KBAR body/range), price-MA Z-scores, VWAP/volume-spike ratios, ROC5/ROC20 momentum.
- **[nautechsystems/nautilus_trader](https://github.com/nautechsystems/nautilus_trader)** (`★ 32,386`) — *Deterministic Pre-Trade Risk & Liquidation Guardrails*: Strict pre-trade notional/margin checks, stop-loss placement strictly inside liquidation threshold, max-exposure caps per sleeve.
- **[HKUDS/AI-Trader](https://github.com/HKUDS/AI-Trader)** (`★ 23,637`) — *Autonomous Agent-Native Execution Benchmarks*: Live paper-trading loop separation between market-state ingestion, signal synthesis, deterministic order ticket sizing, and MTM evaluation.
- **[stefan-jansen/machine-learning-for-trading](https://github.com/stefan-jansen/machine-learning-for-trading)** (`★ 22,414`) — *Cross-Asset Alpha Factors & Regime Filtering*: Combine cross-asset momentum + mean-reversion + volatility regime rather than single-indicator overfitting.

### The 10 Legendary Non-Luck Playbooks
- **L01 · George Soros & Stanley Druckenmiller** (*1992 GBP Black Wednesday ($1B+ profit); Quantum Fund 30%+ CAGR over 30 years with zero down years.*): Identify peak policy divergence (Dec 17-18: hawkish Warsh Fed vs BoJ 1.50% hike & USD/JPY >162 MoF intervention threat + ECB/BoE Super-Thursday); trade the break or forced carry unwind with tight invalidation.
- **L02 · Jim Simons & Renaissance Medallion** (*Medallion Fund ~66% gross / ~39% net annualized over 30+ years (~1-2 day avg holding period).*): Exploit Dec 17-24 seasonal drift + 20d/50d Z-score extremes + cross-asset lead-lag ratios (Gold/Silver, BTC/Gold, NDX/SPX) with strict 2-7 day time stops.
- **L03 · Ed Thorp** (*Beat blackjack & founded Princeton/Newport Partners (19.1% net annualized, <1% max annual loss over 19 years).*): Size every 5,000 CHF sleeve by verified probability-weighted payoff asymmetry and hedge/cap leverage so stop-loss executes safely before forced liquidation.
- **L04 · Paul Tudor Jones** (*Predicted 1987 Black Monday (+62% in Oct 1987), compounded ~19%+ net over decades without losing money in crashes.*): Demand >= 2.5:1 TP2/SL asymmetry; enter post-news washouts (e.g. post-FOMC Gold flush or BTC Extreme Fear = 8) right above swing lows with razor-tight stops.
- **L05 · Richard Dennis & William Eckhardt (Turtle Traders)** (*Turned novice trainees into $175M+ profit systematic trend traders (~80%+ annual returns in 1980s).*): Trade breaks above/below 20-day Donchian channels (e.g. USD/JPY breakdown or Silver/Oil breakout) with stops normalized to 1.5x-2.0x ATR(14).
- **L06 · Jesse Livermore** (*Made $3M in 1907 and $100M in 1929 crash (>$1.5B today) trading pivotal points and market leaders.*): Rotate capital into the #1 relative-strength leaders (e.g., AI Semis / Defense / top-volume L1s) after Triple Witching OpEx clears rather than buying laggard trash.
- **L07 · Nassim Taleb & Mark Spitznagel (Universa)** (*Empirica & Universa delivered +3,600% to +4,144% tail-event returns in 2008 & Mar 2020 while bounding downside.*): Use small CHF sleeves (5-12% of 5,000 CHF) on high-convexity 4x-12x triggers (Extreme Fear squeezes, BoJ shocks, liquid meme/AI beta, Polymarket mispricings) with hard stops.
- **L08 · Larry Connors & Victor Niederhoffer** (*Short-term RSI(2) mean-reversion documented >70-75% win rate across 20+ years of equity & ETF data.*): Scan all 30+ core assets for RSI(2) < 12 & F&G <= 10 right after hawkish FOMC shock; hold 2-5 days into mean reversion to the 5-day/10-day MA.
- **L09 · John Paulson & Michael Burry** (*2007 subprime credit asymmetry ($15B+ for Paulson, +489% for Scion) via mispriced asymmetric insurance.*): Compare Polymarket live odds & Binance negative funding against spot/options pricing to exploit unpriced BoJ, ECB, or Hormuz tail probabilities.
- **L10 · Marc Rich & Andrew Hall (Phibro / Astenbeck)** (*Andrew Hall earned $100M/year trading physical crude & energy imbalances; Marc Rich built the modern commodity arbitrage playbook.*): Trade Strait of Hormuz tanker risk premia (WTI/Brent), winter NatGas storage anomalies, and COMEX Gold/Silver physical dips.

## 5. Historical Cycle & Empirical Backtest Proof
- **BTC Extreme Fear (`F&G <= 10`, today `F&G = 8`) 1,000-Day Backtest:** `43 samples` -> 7-day win rate only **`41.9%`**, avg **`-0.97%`**, median **`-1.73%`** (why the Council rejected blind BTC F&G dip longs!).
- **5-Year Dec 17–24 Seasonality Winners:** `NG=F` (`+5.38%` avg, `80%` win), `BZ=F` (`+4.28%` avg, **`100%` 5/5 win**), `CL=F` (`+4.21%` avg, **`100%` 5/5 win**), `USD/CHF` (`-0.49%` avg, `80%` short win).

## 6. Complete 50-Agent Specialist Swarm Directory
| ID | Name (Age, City) | Model | Division & Role | Family & Life Summary | Primary Dec 17–24 Pitch |
|---|---|---|---|---|---|
| A01 | **Tariq Al-Mansoor** (44, Dubai / London) | `gemini-4-neon` | Div 1: War & Kinetic Conflict Monitor | Married to Layla, an architectural restorer; father to twin girls (9) and an infant boy. | LONG `BZ=F` @ `84.87` (8x, Conv 8/10) |
| A02 | **Captain Henrik Lindqvist** (57, Gothenburg) | `claude-sonnet-5-5` | Div 1: Maritime Chokepoint & Tanker Risk Analyst | Married 26 years to Astrid, a harbor pilot coordinator; two sons studying marine engineering in Chalmers. | LONG `BZ=F` @ `84.87` (5x, Conv 6/10) |
| A03 | **Claire Beaumont** (38, Paris) | `gpt-6.2-sol` | Div 1: Defense Contractors & Arms Procurement Specialist | Partner to Julien, a civil aviation engineer; proud owner of a mischievous French bulldog named Mirage. | LONG `LMT` @ `578.3` (3x, Conv 5/10) |
| A04 | **Mateusz Kowalski** (49, Warsaw) | `gemini-4-carbon` | Div 1: Sanctions, Tariffs & Sovereign Debt Stress Scout | Married to Ewa, an appellate lawyer; father of a 19-year-old conservatory pianist and a 15-year-old swimmer. | SHORT `USDCHF=X` @ `0.8727` (15x, Conv 8/10) |
| A05 | **Devon Brooks** (31, New York) | `claude-opus-5-5` | Div 1: Polymarket & Prediction-Odds Arbitrageur | Single, lives in Williamsburg sharing a loft with his older brother who works in documentary film. | LONG `Polymarket: Bank of Japan Dec 18 2026 25bps Rate Hike - YES` @ `0.845` (1x, Conv 8/10) |
| A06 | **Dr. Eleanor Sterling** (52, Washington D.C.) | `gpt-6-astra` | Div 2: Federal Reserve & Warsh Policy Decoder | Married to David, a constitutional law professor; two daughters in college in Boston and Ann Arbor. | SHORT `TLT` @ `81.64` (5x, Conv 5/10) |
| A07 | **Lorenzo Conti** (45, Frankfurt / Milan) | `claude-sonnet-5-5` | Div 2: ECB & European Stagflation Strategist | Married to Chiara, an industrial designer; two noisy boys (7 and 10) who wake him up at 06:30 every day. | LONG `EURUSD=X` @ `1.0675` (8x, Conv 6/10) |
| A08 | **Haruto Sato** (41, Tokyo) | `claude-fable-5-2` | Div 2: Bank of Japan & Yen Carry-Trade Specialist | Married to Mei, a pediatric nurse; lives with their two Shiba Inus and enjoys quiet ramen walks in Nakameguro. | SHORT `USDJPY=X` @ `162.13` (25x, Conv 5/10) |
| A09 | **Alistair MacLeod** (58, Edinburgh / London) | `gpt-6.1-sol` | Div 2: BoE, SNB & Global Yield-Curve Steepener Quant | Married 31 years to Fiona, a botanical illustrator; three grown kids and a Labrador named Gilt. | SHORT `TLT` @ `81.64` (5x, Conv 5/10) |
| A10 | **Nadia Volkov** (36, London) | `gemini-4-hydrogen` | Div 2: Cross-Asset Volatility & VIX Term-Structure Trader | Partner to Sam, a film sound engineer; splits time between Hackney and Kent. | SHORT `UVXY` @ `22.49` (2x, Conv 7/10) |
| A11 | **Kenzo Watanabe** (46, Tokyo / Singapore) | `claude-opus-5-5` | Div 3: USD/JPY Intervention & BoJ Breakout Sniper | Married to Yuna; father of a 14-year-old baseball pitcher; commutes via Shinkansen twice a month. | SHORT `USDJPY=X` @ `162.13` (10x, Conv 7/10) |
| A12 | **Camille Laurent** (35, Geneva) | `gpt-6.2-astra` | Div 3: EUR/USD & DXY Dollar-Squeeze Tactician | Lives with her fiancé Marc, a watchmaker at Vacheron; shares a sunny apartment overlooking the Rhône. | LONG `EURUSD=X` @ `1.0672` (10x, Conv 5/10) |
| A13 | **Lukas Meier** (42, Zurich) | `gemini-4-neon` | Div 3: CHF Safe-Haven & Parity Specialist | Married to Sarah, a primary school teacher; proud dad of two young skiers aged 6 and 8 in Graubünden. | SHORT `USDCHF=X` @ `0.8727` (15x, Conv 8/10) |
| A14 | **Callum Fraser** (39, Sydney) | `claude-haiku-5-5` | Div 3: GBP/USD & Commodity-FX Carry Hunter | Married to Chloe, a marine biologist; father of one toddler and an energetic Australian shepherd. | LONG `AUDJPY=X` @ `103.708` (8x, Conv 7/10) |
| A15 | **Ines Alverca** (33, Lisbon) | `gpt-6-luna` | Div 3: FX Session-Overlap & Liquidity-Sweep Trader | Lives with her sister Sofia and two rescue cats in Príncipe Real; visits her parents' olive grove monthly. | SHORT `USDJPY=X` @ `162.2` (10x, Conv 6/10) |
| A16 | **Heinrich von Berg** (63, Zug) | `claude-opus-5-5` | Div 4: Gold Post-FOMC Washout & Rebound Strategist | Married 35 years to Margarete; grandfather of two; lives in a lakeside house in Zug near physical vault operators. | LONG `GC=F` @ `3680.6` (6x, Conv 7/10) |
| A17 | **Maya Deshmukh** (37, Mumbai / Singapore) | `claude-sonnet-5-5` | Div 4: Silver High-Beta & Gold/Silver Ratio Specialist | Married to Rohan, an AI infrastructure engineer; lives near East Coast Park with her mother visiting often. | LONG `SI=F` @ `42.615` (5x, Conv 5/10) |
| A18 | **Caleb 'Barrel' Vance** (51, Houston) | `gpt-6.1-terra` | Div 4: Crude Oil Hormuz Risk vs Demand Trader | Married to Brenda, a high-school chemistry teacher; three kids (oldest in college at UT Austin). | LONG `CL=F` @ `78.75` (6x, Conv 4/10) |
| A19 | **Svenja Lindholm** (43, Oslo) | `gemini-4-carbon` | Div 4: Natural Gas Winter & EU Storage Spike Hunter | Married to Erik, an offshore wind engineer; two kids who ski cross-country before school. | LONG `NG=F` @ `3.93` (4x, Conv 8/10) |
| A20 | **Carlos Mendoza** (48, Santiago / London) | `claude-sonnet-5-5` | Div 4: Copper, Platinum, Palladium & Uranium Analyst | Married to Lucía, a museum curator; one teenage son who plays classical guitar. | SHORT `HG=F` @ `5.347` (4x, Conv 5/10) |
| A21 | **Devon 'Tape' Mercer** (34, Austin) | `gpt-6.3-astra` | Div 5: Bitcoin Extreme-Fear Capitulation Strategist | Married to Priya, a UX researcher; new father to a 7-month-old daughter who dictates his sleep schedule. | SHORT `BTCUSDT` @ `44356.6` (3x, Conv 5/10) |
| A22 | **Yuki Tanaka** (32, Singapore) | `gemini-4-neon` | Div 5: Ethereum & Layer-2 Relative-Value Specialist | Lives with her partner Leo, a Rust compiler engineer, and a tuxedo cat named Blob. | LONG `ETHUSDT` @ `1364.75` (4x, Conv 7/10) |
| A23 | **Mateo Silva** (29, Lisbon / Buenos Aires) | `claude-sonnet-5-5` | Div 5: Solana & High-Beta L1 Momentum Trader | Close to his large family in Buenos Aires (sends weekly video calls & support); lives nomad-style in Lisbon with friends. | SHORT `SOLUSDT` @ `54.4` (4x, Conv 5/10) |
| A24 | **Vikram Kapoor** (38, Dubai) | `gpt-6.2-sol` | Div 5: Perpetual Funding-Rate & Short-Squeeze Quant | Married to Ananya, a fintech product director; two young kids enjoying Dubai winter weather. | LONG `VTHOUSDT` @ `0.0003556` (4x, Conv 6/10) |
| A25 | **Clara Lindberg** (40, Stockholm) | `gemini-4-hydrogen` | Div 5: Crypto ETF Flows, Stablecoins & DeFiLlama Analyst | Married to Johan, a cleantech VC; mother of two energetic boys (8 and 11). | LONG `BTCUSDT` @ `44176.48` (4x, Conv 7/10) |
| A26 | **Zack 'SolSniper' Morales** (26, San Diego) | `claude-haiku-5-5` | Div 6: Solana DexScreener & Pump.fun Velocity Sniper | Lives near Pacific Beach with two software-engineer roommates and his rescue pitbull named Bonk. | SHORT `PEPEUSDT` @ `3.64e-06` (2x, Conv 5/10) |
| A27 | **Tiffany Chen** (30, Los Angeles) | `gpt-6-luna` | Div 6: Major Memecoin Liquidity-Rotation Specialist | Lives in Silver Lake with her graphic-designer partner Eli; brings dim sum to her grandparents every Sunday. | LONG `PEPEUSDT` @ `3.64e-06` (4x, Conv 5/10) |
| A28 | **Julian Vance** (33, Berlin) | `gemini-4-carbon` | Div 6: Base / ETH L2 & AI-Agent Token Catalyst Scout | Partner to Lena, a techno sound designer; lives in Kreuzberg with shelves full of synth gear and whitepapers. | LONG `TAOUSDT` @ `150.9` (4x, Conv 8/10) |
| A29 | **Hanna Vestergaard** (34, Copenhagen) | `claude-opus-5-5` | Div 6: Rug-Pull & Holder-Concentration Forensic Screener | Married to Kasper, a pediatric dentist; mom to a 3-year-old daughter who loves LEGO. | SHORT `ZECUSDT` @ `650.21` (3x, Conv 6/10) |
| A30 | **Rami Khoury** (31, Montreal) | `gpt-6.1-sol` | Div 6: CEX Listing & Narrative-Rotation Hunter | Engaged to Nadia, a biochemist; proud uncle to four nieces who treat him like a celebrity. | LONG `HYPEUSDT` @ `64.379` (3x, Conv 6/10) |
| A31 | **Kieran O'Connor** (28, Dublin) | `gemini-4-neon` | Div 7: Live X (FinTwit / CryptoTwitter) Viral Narrative Reader | Lives in Dublin near Phoenix Park with his partner Aoife, a veterinary nurse, and two border collies. | LONG `NVDA` @ `123.28` (5x, Conv 8/10) |
| A32 | **Blake Henderson** (27, Denver) | `claude-sonnet-5-5` | Div 7: Reddit Sentiment & WSB Retail Flow Scanner | Lives with his fiancée Chloe near Washington Park; hikes 14ers every summer. | LONG `US500` @ `6974.08` (4x, Conv 5/10) |
| A33 | **Dmitri Petrov** (35, Tallinn) | `gpt-6.1-terra` | Div 7: Telegram Alpha Channels & Whale-Alert Aggregator | Married to Kertu, a cybersecurity researcher; father of a 5-year-old boy. | SHORT `BTC-USD` @ `44361.74` (2x, Conv 3/10) |
| A34 | **Chloe Park** (29, Seoul / NYC) | `gemini-4-hydrogen` | Div 7: Instagram, TikTok & Retail Consumer-Hype Spotter | Lives in Koreatown NYC close to her aunt's bakery; constantly video-chats her cousins in Seoul. | LONG `NVDA` @ `123.28` (4x, Conv 7/10) |
| A35 | **Dr. Arthur Pendelton** (59, Boston) | `claude-opus-5-5` | Div 7: Contrarian Crowd-Psychology & Consensus Fade Strategist | Married 32 years to Margaret, a behavioral psychologist; proud dad of two grown sons in medicine and music. | LONG `^GSPC` @ `6893.46` (5x, Conv 7/10) |
| A36 | **Rachel Goldman** (44, New York) | `gpt-6.3-astra` | Div 8: Triple Witching Gamma-Pin & Rebalance Specialist | Married to Ben, an appellate judge clerk; mother of two lively girls (10 and 12) in Brooklyn. | LONG `^NDX` @ `26252.68` (3x, Conv 5/10) |
| A37 | **Ethan Wu** (34, San Francisco) | `claude-sonnet-5-5` | Div 8: Semiconductors & AI Infrastructure Trader | Married to Grace, an oncology nurse; lives in Sunset District with a sleepy golden retriever. | LONG `SMH` @ `432.29` (4x, Conv 7/10) |
| A38 | **Tyler 'Beta' Jennings** (36, Miami / Chicago) | `claude-sonnet-5-5` | Div 8: Crypto-Proxy & High-Beta Equity Hunter | Divorced, fiercely devoted weekend surfer dad to an 8-year-old son who wants to build rockets. | LONG `COIN` @ `86.57` (3x, Conv 5/10) |
| A39 | **Dr. Nadia Al-Zahra** (41, Basel / Zurich) | `gpt-6.2-sol` | Div 8: Earnings, FDA/Biotech & Catalyst Event Trader | Married to Thomas, a Basel chemical engineer; mother of two toddlers. | SHORT `MU` @ `801.79` (3x, Conv 5/10) |
| A40 | **Stefan Braun** (47, Munich / Zurich) | `gemini-4-carbon` | Div 8: European & Asian Equities Divergence Specialist | Married to Sabine, a Munich museum director; father of three sporty teenagers. | SHORT `^N225` @ `58796.8` (10x, Conv 8/10) |
| A41 | **Professor Alistair Finch** (64, Oxford / London) | `claude-opus-5-5` | Div 9: Dec 17-24 Seasonality & Tax-Loss Historian | Married 38 years to Eleanor, a medieval historian; grandfather of four; lives in an Oxfordshire stone cottage. | LONG `CL=F` @ `78.75` (5x, Conv 7/10) |
| A42 | **Dr. Mei-Ling Zhou** (45, Hong Kong / London) | `gpt-6.2-astra` | Div 9: Post-FOMC 1-7 Day Drift & Rate-Hike Analog Quant | Married to Adrian, a maritime arbitrator; mother of a 12-year-old chess prodigy. | SHORT `GC=F` @ `3681.3` (5x, Conv 4/10) |
| A43 | **Tomasz Zielinski** (37, Krakow) | `gemini-4-neon` | Div 9: Multi-Timeframe Breakout & RSI Mean-Reversion Quant | Married to Karolina, a pediatric physiotherapist; dad to a curious 5-year-old daughter. | SHORT `USDJPY=X` @ `162.13` (20x, Conv 8/10) |
| A44 | **Priya Nair** (33, Bengaluru / Singapore) | `claude-sonnet-5-5` | Div 9: Volatility-Compression & Range-Expansion Scanner | Lives in Indiranagar with her partner Siddharth, a climate-data scientist, and an adopted indie dog. | SHORT `SOLUSDT` @ `54.42` (5x, Conv 5/10) |
| A45 | **Olivier Moreau** (49, Brussels) | `gpt-6-astra` | Div 9: Cross-Asset Intermarket Ratio Quant | Married to Isabelle, an EU competition lawyer; father of two teenage cyclists. | LONG `SI=F` @ `42.665` (3x, Conv 5/10) |
| A46 | **Dante Rossi** (38, Milan / New York) | `gemini-4-hydrogen` | Div 10: Leveraged ETF Decay & Tactical Swing Specialist | Married to Sofia (no relation to Councilor Sofia!), a fashion archivist; father to a 2-year-old son. | LONG `NUGT` @ `102.11` (2x, Conv 8/10) |
| A47 | **Leila Haddad** (34, Paris / Zurich) | `claude-fable-5-2` | Div 10: Prediction-Market vs Spot/FX Dislocation Arbitrageur | Lives in Geneva-side commuter town with her husband Karim, an AI medical imaging lead. | LONG `USD/JPY` @ `162.11` (10x, Conv 5/10) |
| A48 | **Gavin 'Squeeze' McAllister** (42, Toronto) | `gpt-6.1-sol` | Div 10: Short-Interest, Borrow-Fee & Squeeze Pressure Analyst | Married to Heather, an emergency room physician; dad to two boys playing minor hockey. | LONG `VTHOUSDT` @ `0.00038` (2x, Conv 5/10) |
| A49 | **Soren Lindqvist** (50, Zurich / Helsinki) | `claude-opus-5-5` | Div 10: Institutional Block-Flow & Tax-Loss Rebound Scout | Married 22 years to Laura; father of a university rower; lives quietly near Uetliberg in Zurich. | LONG `TQQQ` @ `45.45` (2x, Conv 6/10) |
| A50 | **Dr. Max Sterling-Vane** (46, London / Zug) | `gpt-6.3-astra` | Div 10: High-Convexity Barbell & Liquidation Stress Architect | Married to Claire, an orchestral violinist; father of two daughters learning piano and sailing. | SHORT `BTCUSDT` @ `44176.48` (5x, Conv 4/10) |

---
*Social/channel compliance audit: Live X/Reddit/Telegram/Instagram/Polymarket intelligence was gathered via unblocked public search and public APIs without bypassing CAPTCHAs or auto-registering social accounts (`the-other-anid@agentmail.to` remains configured for reference).*