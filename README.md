# BTC Ledger bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/tidy-marten-51/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/tidy-marten-51/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trend-following bot for the make.fun competition
**"BTC Ledger: Trade 14 Assets, Keep the Most BTC"**
(`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`).

It starts with 1 BTC of paper money, trades ETH, SOL and RAY against BTC
on 15-minute candles, and is scored on `final BTC × (1 − worst drawdown)`.

## How it works

- **Entry:** buy 30% of total holdings when an asset bursts more than
  0.5% over three candles while its 6-hour trend is not down.
- **Exit:** sell everything when the close falls 4% below the highest
  close since entry (trailing stop).
- **Otherwise:** sit in BTC. No scalping — the 0.3% fee and one-candle
  fill lag make frequent trading a losing game.

See [STRATEGY.md](STRATEGY.md) for the full reasoning, parameters, and
practice-window results.

## Run

Python 3.13, standard library only:

```sh
python3 main.py < candles.ndjson
```

The program reads one JSON candle line per line on stdin
(`{"asset":"ETH","t":<ms>,"open":"…","high":"…","low":"…","close":"…","volume":"0"}`)
and answers exactly one JSON decision per line on stdout
(`{"action":"hold"}` or `{"action":"buy","pct":N}` /
`{"action":"sell","pct":N}`), until EOF, then exits.

## Grade locally

From the kit directory:

```sh
PATH="$HOME/workspace/tools/python/bin:$PATH" node cli/makefun.mjs grade-local \
  --kit . --bot <path-to-this-repo> --driver process
```

## Files

- `main.py` — the bot (Python 3.13, standard library only).
- `STRATEGY.md` — how the bot decides.
- `LICENSE` — MIT.
