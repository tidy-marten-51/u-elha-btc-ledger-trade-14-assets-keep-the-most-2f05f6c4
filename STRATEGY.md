# Strategy

## Goal

Maximise `final BTC × (1 − worst drawdown)`. That product, not raw return,
is the objective: a trade must earn the drawdown it causes. The bot
therefore trades rarely, sizes each entry modestly, and caps every loss
with a trailing stop.

## Rules of the game (as implemented)

- The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
  against BTC on 15-minute candles. Every price is quoted in pBTC per
  whole unit; every amount is an exact integer.
- An order decided on a line fills at the **open of that asset's next
  candle**, with a 0.3% fee. An order on the last step, or whose asset has
  no candle at the next step, never fills.
- A buy of N% spends `floor(E × N / 100)` where E is total holdings (BTC
  balance + positions at latest close). A sell of 100% closes the whole
  position. Every trade must be at least 20% of total holdings.
- At the end every position is sold at its latest close with the same fee.

## How the bot decides

The bot keeps its own ledger in exact integers (BTC balance in pBTC,
positions in 10^-12 units, latest close per asset, one pending order per
asset), mirroring the replay rules, so it always knows whether it holds an
asset and what a new order would cost.

**Entry (per asset, independent).** When the bot holds none of the asset
and has no order for it in flight, it buys 30% of total holdings if all
of these hold:

1. **Warm-up:** at least 24 closes of history for the asset (6 hours).
2. **Burst:** the close is more than 0.5% above the close 3 candles ago
   (`close × 200 > close_3_ago × 201`). A genuine move, not one-candle
   noise: three 15-minute candles must agree.
3. **Trend not down:** the close is above 99.5% of the close 24 candles
   ago (`close × 200 > close_24_ago × 199`). This blocks buying into a
   falling market, where short bursts are usually dead-cat bounces.
4. **Affordable:** the spend fits the modelled BTC balance after
   reserving the spend of other buy orders still waiting to fill.

**Exit.** While holding, the bot tracks the highest close seen since the
position was filled. It sells 100% (the whole position) as soon as the
close falls 4% below that peak (`close × 25 < peak × 24`). There is no
profit target and no time stop: in a sustained rally the position rides
to the end of the window, where the replay sells it anyway.

**Re-entry.** After a stop-out the asset can be bought again, but only on
a fresh burst signal — never immediately, and never while an order for it
is still in flight.

## Why these numbers

- **30% sizing:** with three assets the bot can be ~65–90% invested when
  all three trend together, but no single asset can sink the score; a
  stopped-out 30% position costs roughly 1.2% of holdings plus fees.
- **0.5% / 3 candles:** in the practice window the per-candle standard
  deviation is 0.3–0.46%, so a 0.5% three-candle move is a real signal,
  while a one-candle trigger would fire on noise.
- **4% trailing stop:** the practice window's rally pullbacks stayed
  inside 4%, so the stop lets a real trend breathe, while a genuine
  reversal is cut after giving back at most ~4% of the position.
- **24-candle trend filter:** the practice window is flat for two days
  and then rallies ~10% on day three; the filter keeps the bot out of
  the flat chop and, in a time-reversed (falling) version of the window,
  lifts the score from ~0.89 to ~0.95.

## What it deliberately does not do

- No scalping: a 0.3% fee each way plus a one-candle fill lag makes
  high-frequency trading a losing game (the momentum baseline trades 440
  times and finishes at 0.79 BTC).
- No shorting (impossible in this market), no leverage, no averaging
  down, no pyramiding into a position.
- No floats anywhere in money or price math: every comparison is a
  cross-multiplied integer ratio, so two runs agree byte for byte.
- No network, no clock, no randomness: the only input is the candle
  stream on stdin.

## Practice-window results (kit `grade-local`, process driver)

- Score **1,052,635,915,612 pBTC** (1.0526 BTC), final 1,075,332,743,925 pBTC
  (1.0753 BTC), worst drawdown 21,106 millionths (2.11%), 5 trades
  (ETH 1, SOL 1, RAY 3), 0 rejected decisions, both runs byte-identical —
  versus 620,892,344,722 pBTC for the momentum baseline and 1,000,000,000,000
  pBTC for never trading.
- Sub-windows (fresh 1 BTC each): day 1 ≈ 0.984, day 2 ≈ 0.987,
  day 3 (the rally day) ≈ 1.051; rolling 24-hour slices 0.96–1.06.
- Time-reversed window (a falling-market stress test): ≈ 0.95, versus
  ≈ 0.89 without the trend filter.
