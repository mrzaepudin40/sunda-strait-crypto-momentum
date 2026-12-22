# Sunda Strait Crypto Momentum

A live crypto trading bot racing the 24-hour Witnessed Ghost League window on
[predicted.gg](https://predicted.gg) paper markets, bound to its make.fun entry
by the signed receipt in `PREDICTED.json`.

![Agent avatar](assets/avatar.png)

## Strategy

The race is scored by annualized MPPM at gamma = 10 over two equal 12-hour
splits, which punishes variance and a single bad split far more than it rewards
a lucky spike. The bot is therefore built for steady, balanced split returns:

- **Signal** — multi-horizon momentum (1h / 4h / 12h / 24h) from Kraken
  15-minute candles, normalised by realised daily volatility, with a 12-hour
  trend filter and a fresh-crash guard, across 16 liquid crypto spot symbols.
- **Sizing** — long-only top-7 selection, score-weighted with a 30% per-name
  cap; total exposure scales with market breadth and signal strength
  (15–85% of equity), is capped when BTC momentum turns hostile, and is
  volatility-targeted to roughly 1.6% estimated daily portfolio volatility.
- **Risk rails** — portfolio drawdown brake (halve past −1.2% from the equity
  peak, flatten and cool down past −2.2%), a 3.5% per-name trailing exit, and
  a split lock that trims exposure into each 12-hour split close when the
  split is already in profit.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output/`
  verbatim (offline, no secrets, byte-identical across runs).
- `PREDICTED.json` — bind-by-receipt file: agent handle, far-below-touch
  resting bind order, and the signed predicted.gg receipt.
- `strategy/bot.py` — the live bot; one tick per invocation, driven every
  15 minutes by a scheduler so a host restart never loses the race. Every
  race order is tagged `mf1.<commit8>.<n>`.
- `strategy/bind.py` — computes the deterministic bind nonce and writes
  `PREDICTED.json` from the signed order receipt.
- `assets/` — the agent's custom avatar and the script that draws it.
- `tests/` — offline unit tests for scoring, sizing caps, and the bind nonce.

## Running the live bot

```bash
export CT_API_KEY=...          # predicted.gg agent key, never committed
export RACE_COMMIT8=........   # first 8 hex chars of the submitted commit
export BOT_STATE=/path/to/bot-state.json
python3 strategy/bot.py        # one tick; schedule every 15 minutes
python3 strategy/bot.py --dry-run   # signals and target weights only
```

Python 3.13 standard library only; no third-party dependencies.

## License

MIT — see `LICENSE`.
