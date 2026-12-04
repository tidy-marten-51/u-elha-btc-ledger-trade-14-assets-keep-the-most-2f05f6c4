#!/usr/bin/env python3
"""BTC Ledger bot: burst-momentum trend follower with a trailing stop.

Strategy in one paragraph: sit in BTC most of the time, buy 30% of total
holdings in an asset when it bursts upward (its close jumps more than 0.5%
over the last three 15-minute candles) while its 6-hour trend is not down
(close above 99.5% of the close 24 candles ago), then hold it through the
trend and sell everything when the close falls 4% below the highest close
seen since entry. No position is ever re-entered blindly after a stop-out
without a fresh burst signal, and at most one order per asset is ever in
flight.

Why this shape: the score is final BTC times (1 - worst drawdown), so a
trade must earn its drawdown. A 0.3% fee each way plus a one-candle fill lag
makes fast scalping a losing game (the momentum baseline trades 440 times
and finishes at 0.79 BTC). The only trades that pay are the rare ones that
catch a multi-hour move, so the bot trades rarely, sizes each entry at 30%
of holdings, and lets a 4% trailing stop cap what any single reversal can
take back. Everything is exact integer math: prices are pBTC per whole unit,
quantities are 10^-12 units, and every comparison is a cross-multiplied
integer ratio, so two runs agree byte for byte.

The bot keeps its own ledger, mirroring the replay rules in RULES.txt:
  - BTC balance in pBTC, positions in 10^-12 units, latest close per asset.
  - An order decided on a line fills at the open of that asset's next
    candle, i.e. when the asset's next line arrives exactly one step
    (15 minutes) later. A later line means the order was rejected.
  - Buy fill: qty = floor(floor(spend * 9970 / 10000) * 10^12 / open);
    the balance falls by the spend, and a buy whose qty floors to 0 is
    rejected. Buy spend = floor(E * 30 / 100) and is only sent when the
    modelled balance covers it after reserving other pending buys.
  - Sell fill: proceeds = floor(value(qty, open) * 9970 / 10000); a sell
    of 100% always closes the whole position.
  - E (total holdings) = balance + sum(position * latest close / 10^12).

Protocol (agent-fun/btc-ledger/v1): one JSON candle line in on stdin,
exactly one JSON decision out on stdout, flushed at once, until EOF.
"""

import json
import sys

STEP_MS = 15 * 60 * 1000
START_PBTC = 1_000_000_000_000
SCALE = 10 ** 12

FEE_NUM = 9970
FEE_DEN = 10000

BUY_PCT = 30
SELL_PCT = 100

# Entry: 3-candle return above 0.5%  <=>  close * 200 > close_3_ago * 201.
ENTRY_NUM = 201
ENTRY_DEN = 200
# Trend filter: 24-candle (6h) return above -0.5%  <=>  close * 200 > close_24_ago * 199.
# With fewer than 24 closes of history no entry is taken at all.
TREND_NUM = 199
TREND_DEN = 200
WARMUP = 24
# Exit: close 4% below the peak close since entry  <=>  close * 25 < peak * 24.
STOP_NUM = 24
STOP_DEN = 25

HISTORY = 25  # closes kept per asset: enough for the 24-candle filter

ASSETS = ("ETH", "SOL", "RAY")
HOLD = {"action": "hold"}


class AssetState:
    """Per-asset view: close history, position, pending order, peak close."""

    __slots__ = ("closes", "qty", "pending", "peak")

    def __init__(self):
        self.closes = []      # closes before the current line, oldest first
        self.qty = 0          # position in 10^-12 units
        self.pending = None   # None or (side, decided_t, spend_or_qty)
        self.peak = 0         # highest close seen while holding

    @property
    def holding(self):
        return self.qty > 0


class Ledger:
    """The bot's own mirror of the replay ledger, in exact integers."""

    def __init__(self):
        self.balance = START_PBTC
        self.assets = {a: AssetState() for a in ASSETS}
        self.latest = {a: None for a in ASSETS}  # latest close per asset

    def total_holdings(self):
        """E = BTC balance + every position at its latest close."""
        total = self.balance
        for asset in ASSETS:
            state = self.assets[asset]
            close = self.latest[asset]
            if state.qty and close is not None:
                total += state.qty * close // SCALE
        return total

    def reserved_buys(self):
        """Spend of buy orders still waiting to fill."""
        reserved = 0
        for asset in ASSETS:
            pending = self.assets[asset].pending
            if pending is not None and pending[0] == "buy":
                reserved += pending[2]
        return reserved

    def resolve_pending(self, asset, t, open_, close):
        """Apply (or drop) the asset's pending order for this line.

        The order fills at this candle's open only when this line is the
        very next step after the line it was decided on; any later line
        means the replay rejected it and nothing changed.
        """
        state = self.assets[asset]
        pending = state.pending
        state.pending = None
        if pending is None:
            return
        side, decided_t, amount = pending
        if t != decided_t + STEP_MS:
            return  # rejected: no candle at the next step
        if side == "buy":
            qty = (amount * FEE_NUM // FEE_DEN) * SCALE // open_
            if qty <= 0:
                return  # rejected at the fill: takes no BTC
            self.balance -= amount
            state.qty += qty
            state.peak = close
        else:  # sell
            qty = amount if amount < state.qty else state.qty
            if qty <= 0:
                return
            proceeds = (qty * open_ // SCALE) * FEE_NUM // FEE_DEN
            state.qty -= qty
            self.balance += proceeds


def decide(ledger, line):
    """The decision for one candle line, as a dict to be JSON-encoded."""
    try:
        candle = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(candle, dict):
        return HOLD
    asset = candle.get("asset")
    t = candle.get("t")
    open_ = candle.get("open")
    close = candle.get("close")
    if asset not in ASSETS or type(t) is not int:
        return HOLD
    if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
            and isinstance(close, str) and close.isascii() and close.isdigit()):
        return HOLD
    if len(open_) > 20 or len(close) > 20:
        return HOLD
    open_ = int(open_)
    close = int(close)
    if open_ <= 0 or close <= 0:
        return HOLD

    state = ledger.assets[asset]
    ledger.resolve_pending(asset, t, open_, close)
    ledger.latest[asset] = close

    history = state.closes
    warm = len(history) >= WARMUP
    decision = HOLD

    if state.holding:
        # Trailing stop: sell everything once the close falls 4% below
        # the highest close seen since the position was filled. Only one
        # order per asset is ever in flight, so a stop is only issued
        # when no sell for this asset is still waiting to fill.
        if close > state.peak:
            state.peak = close
        if state.pending is None and close * STOP_DEN < state.peak * STOP_NUM:
            state.pending = ("sell", t, state.qty)
            decision = {"action": "sell", "pct": SELL_PCT}
    elif state.pending is None and warm:
        # Not holding: enter on a fresh upward burst, only with a
        # non-falling 6-hour trend behind it and no order for this asset
        # still in flight.
        burst = close * ENTRY_DEN > history[-3] * ENTRY_NUM
        trend_ok = close * TREND_DEN > history[-WARMUP] * TREND_NUM
        if burst and trend_ok:
            spend = ledger.total_holdings() * BUY_PCT // 100
            if spend > 0 and spend <= ledger.balance - ledger.reserved_buys():
                state.pending = ("buy", t, spend)
                decision = {"action": "buy", "pct": BUY_PCT}

    # Record this close once, after every signal has read the history
    # as it stood before this line.
    history.append(close)
    del history[: -HISTORY]
    return decision


def main():
    """Answer every line on stdin with one decision line on stdout,
    flushed at once, until end of input, then exit."""
    ledger = Ledger()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(decide(ledger, line), separators=(",", ":")) + "\n")
        out.flush()


main()
