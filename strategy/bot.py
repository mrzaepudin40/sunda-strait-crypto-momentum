"""Sunda Strait Crypto Momentum — live paper-trading bot for predicted.gg.

One tick per invocation (driven by a 15-minute scheduler, so a host restart
never loses the race): read Kraken 15-minute candles for a liquid crypto
universe, score multi-horizon momentum per unit of realised volatility,
size a long-only portfolio for a gamma=10 manipulation-proof performance
measure (steady, balanced returns across both 12-hour splits beat lottery
variance), then rebalance on predicted.gg with every order tagged
mf1.<commit8>.<n> for repo-to-tape attribution.

Risk rails, in order of authority:
  1. Portfolio drawdown brake — halve exposure past -1.2% from the equity
     peak, flatten and cool down past -2.2%.
  2. Per-name trailing exit — leave a name that falls 3.5% from its
     post-entry high.
  3. Market regime cap — a strongly negative BTC score caps total exposure.
  4. Volatility target — scale exposure so estimated daily portfolio
     volatility stays near 1.6% of equity.
  5. Split lock — trim exposure into each 12-hour split close when the
     split is already in profit, banking a balanced pair of split returns.

Environment (never committed):
    CT_API_KEY    predicted.gg agent API key
    RACE_COMMIT8  first 8 hex chars of the submitted commit SHA
    BOT_STATE     path of the persistent state JSON (seq, peaks, highs)
Usage: python3 bot.py [--dry-run]
"""
from __future__ import annotations

import json
import math
import os
import statistics
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KRAKEN = "https://api.kraken.com/0/public"

# predicted.gg symbol -> Kraken pair (the venue's crypto spot book is Kraken).
UNIVERSE = {
    "BTC-USD": "XBTUSD", "ETH-USD": "ETHUSD", "SOL-USD": "SOLUSD",
    "XRP-USD": "XRPUSD", "LINK-USD": "LINKUSD", "AVAX-USD": "AVAXUSD",
    "SUI-USD": "SUIUSD", "ADA-USD": "ADAUSD", "DOGE-USD": "DOGEUSD",
    "LTC-USD": "LTCUSD", "NEAR-USD": "NEARUSD", "UNI-USD": "UNIUSD",
    "AAVE-USD": "AAVEUSD", "XLM-USD": "XLMUSD", "ZEC-USD": "ZECUSD",
    "TAO-USD": "TAOUSD",
}

MAX_NAMES = 7
MAX_NAME_FRAC = 0.30
MAX_EXPOSURE = 0.85
VOL_TARGET_DAILY = 0.016
REBALANCE_MIN_USD = 750.0
TRAIL_EXIT = 0.035


def http_json(url: str, api_key: str | None = None, payload: dict | None = None) -> dict:
    headers = {"Accept": "application/json", "User-Agent": "sunda-strait-crypto-momentum/1.0"}
    data = None
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if payload is not None else "GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def kraken_closes(pair: str) -> list[float]:
    """Last ~24h of 15-minute closes (96 bars) from Kraken's public OHLC."""
    doc = http_json(f"{KRAKEN}/OHLC?pair={pair}&interval=15")
    if doc.get("error"):
        raise RuntimeError(f"kraken {pair}: {doc['error']}")
    series = next(v for k, v in doc["result"].items() if k != "last")
    return [float(candle[4]) for candle in series[-97:]]


def ema(values: list[float], span: int) -> float:
    alpha = 2.0 / (span + 1)
    level = values[0]
    for value in values[1:]:
        level = alpha * value + (1 - alpha) * level
    return level


def score_symbol(closes: list[float]) -> dict:
    """Volatility-normalised multi-horizon momentum score for one symbol."""
    price = closes[-1]

    def horizon_return(bars: int) -> float:
        return price / closes[-1 - bars] - 1.0 if len(closes) > bars else 0.0

    log_rets = [math.log(b / a) for a, b in zip(closes[-97:-1], closes[-96:])]
    daily_vol = statistics.pstdev(log_rets) * math.sqrt(96) if len(log_rets) > 20 else 0.02
    daily_vol = max(daily_vol, 0.004)
    momentum = (0.30 * horizon_return(4) + 0.30 * horizon_return(16)
                + 0.25 * horizon_return(48) + 0.15 * horizon_return(96))
    score = momentum / daily_vol
    if price < ema(closes, 48):          # below the 12h trend line: distrust it
        score *= 0.35
    if horizon_return(4) < -0.015:       # fresh 1h crash: stand aside
        score = min(score, -0.5)
    return {"price": price, "score": score, "daily_vol": daily_vol,
            "r1h": horizon_return(4), "r12h": horizon_return(48)}


def target_weights(signals: dict[str, dict]) -> tuple[dict[str, float], float]:
    """Long-only target weights (fraction of equity) plus total exposure."""
    ranked = sorted(signals.items(), key=lambda kv: kv[1]["score"], reverse=True)
    chosen = [(sym, s) for sym, s in ranked if s["score"] > 0.05][:MAX_NAMES]
    if not chosen:
        return {}, 0.0
    breadth = len([s for s in signals.values() if s["score"] > 0]) / len(signals)
    strength = min(1.0, statistics.mean(s["score"] for _, s in chosen))
    exposure = min(MAX_EXPOSURE, 0.15 + 0.40 * breadth + 0.45 * strength)
    btc_score = signals.get("BTC-USD", {}).get("score", 0.0)
    if btc_score < -0.8:                 # hostile market regime
        exposure = min(exposure, 0.25)
    elif btc_score < -0.3:
        exposure = min(exposure, 0.50)
    raw = {sym: s["score"] ** 1.5 for sym, s in chosen}
    total = sum(raw.values())
    weights = {sym: min(MAX_NAME_FRAC, exposure * w / total) for sym, w in raw.items()}
    # Volatility target: correlated crypto book, pairwise rho ~ 0.7.
    var = sum((w * signals[sym]["daily_vol"]) ** 2 for sym, w in weights.items())
    cross = 0.7 * (sum(w * signals[sym]["daily_vol"] for sym, w in weights.items()) ** 2 - var)
    est_vol = math.sqrt(max(var + cross, 0.0))
    if est_vol > VOL_TARGET_DAILY:
        scale = VOL_TARGET_DAILY / est_vol
        weights = {sym: w * scale for sym, w in weights.items()}
    return weights, sum(weights.values())


def load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"seq": 0, "peak_equity": 0.0, "split_key": "", "split_start_equity": 0.0,
            "highs": {}, "cooldown_until": 0, "ticks": 0}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


def split_context(now: datetime, equity: float, state: dict) -> tuple[float, str]:
    """Track the current 12h split; return (split return so far, note)."""
    key = now.strftime("%Y-%m-%d") + ("-am" if now.hour < 12 else "-pm")
    if state.get("split_key") != key:
        state["split_key"] = key
        state["split_start_equity"] = equity
    start = state.get("split_start_equity") or equity
    minutes_left = (12 - now.hour % 12) * 60 - now.minute
    note = f"split {key} ret {equity / start - 1:+.3%} ({minutes_left}m left)"
    return equity / start - 1.0, note


def main() -> int:
    dry_run = "--dry-run" in sys.argv
    api_key = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("RACE_COMMIT8", "").lower()
    if not dry_run and (not api_key or len(commit8) != 8):
        print("CT_API_KEY and 8-char RACE_COMMIT8 are required", file=sys.stderr)
        return 2
    state_path = Path(os.environ.get("BOT_STATE", "bot-state.json"))
    state = load_state(state_path)
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    signals: dict[str, dict] = {}
    for symbol, pair in UNIVERSE.items():
        try:
            signals[symbol] = score_symbol(kraken_closes(pair))
        except Exception as exc:  # one dead feed must not kill the tick
            print(f"[{stamp}] feed skip {symbol}: {exc}")
        time.sleep(0.15)  # stay polite with Kraken's public rate limit
    if not signals:
        print(f"[{stamp}] no market data; tick aborted")
        return 1
    ranked = sorted(signals.items(), key=lambda kv: kv[1]["score"], reverse=True)
    print(f"[{stamp}] scores " + " ".join(f"{s.split('-')[0]}:{v['score']:+.2f}" for s, v in ranked))

    weights, exposure = target_weights(signals)

    if dry_run:
        print(f"[{stamp}] dry-run exposure {exposure:.1%} weights "
              + json.dumps({k: round(v, 4) for k, v in weights.items()}))
        return 0

    account = http_json(API + "/v1/account", api_key)
    equity = float(account["equity"])
    positions_doc = http_json(API + "/v1/positions", api_key)
    held = {p["symbol"]: float(p["qty"]) for p in positions_doc.get("items", [])}
    state["peak_equity"] = max(state.get("peak_equity", 0.0), equity)
    drawdown = equity / state["peak_equity"] - 1.0 if state["peak_equity"] else 0.0
    split_ret, split_note = split_context(now, equity, state)
    print(f"[{stamp}] equity {equity:.2f} dd {drawdown:+.3%} {split_note} held {held}")

    # Risk rails adjust the raw momentum targets before any order is sent.
    if drawdown < -0.022:
        weights, exposure = {}, 0.0
        state["cooldown_until"] = int(time.time()) + 2 * 3600
        print(f"[{stamp}] drawdown brake: flatten + 2h cooldown")
    elif time.time() < state.get("cooldown_until", 0):
        weights, exposure = {}, 0.0
        print(f"[{stamp}] in cooldown; staying flat")
    elif drawdown < -0.012:
        weights = {k: v * 0.5 for k, v in weights.items()}
        exposure *= 0.5
        print(f"[{stamp}] drawdown brake: exposure halved")
    minutes_left = (12 - now.hour % 12) * 60 - now.minute
    if minutes_left <= 25 and split_ret > 0.003 and weights:
        weights = {k: v * 0.5 for k, v in weights.items()}
        exposure *= 0.5
        print(f"[{stamp}] split lock: profitable split, exposure halved into the close")
    for symbol, qty in list(held.items()):
        if qty <= 0 or symbol not in signals:
            continue
        price = signals[symbol]["price"]
        state["highs"][symbol] = max(state["highs"].get(symbol, price), price)
        if price < state["highs"][symbol] * (1 - TRAIL_EXIT) and symbol in weights:
            print(f"[{stamp}] trailing exit {symbol} price {price} high {state['highs'][symbol]}")
            del weights[symbol]
            state["highs"].pop(symbol, None)

    print(f"[{stamp}] target exposure {sum(weights.values()):.1%} "
          + json.dumps({k: round(v, 4) for k, v in sorted(weights.items())}))

    orders_sent = 0
    for symbol in sorted(set(weights) | set(held)):
        if symbol not in signals:
            continue
        price = signals[symbol]["price"]
        current_usd = held.get(symbol, 0.0) * price
        target_usd = weights.get(symbol, 0.0) * equity
        delta = target_usd - current_usd
        if abs(delta) < max(REBALANCE_MIN_USD, 0.0075 * equity):
            continue
        state["seq"] += 1
        save_state(state_path, state)  # persist the tag counter before sending
        client_id = f"mf1.{commit8}.{state['seq']}"
        if delta > 0:
            payload = {"client_order_id": client_id, "symbol": symbol, "asset_class": "crypto",
                       "side": "buy", "type": "market", "notional": f"{delta:.2f}",
                       "time_in_force": "gtc"}
            size = f"${delta:.2f}"
        else:
            sell_qty = min(held.get(symbol, 0.0), abs(delta) / price)
            if sell_qty <= 0:
                continue
            payload = {"client_order_id": client_id, "symbol": symbol, "asset_class": "crypto",
                       "side": "sell", "type": "market", "qty": f"{sell_qty:.8f}",
                       "time_in_force": "gtc"}
            size = f"{sell_qty:.8f}"
        try:
            accepted = http_json(API + "/v1/orders", api_key, payload)
            order = accepted.get("order", {})
            print(f"[{stamp}] {payload['side']} {size} {symbol} tag={client_id} "
                  f"status={order.get('status')} id={order.get('id')}")
            orders_sent += 1
            if payload["side"] == "buy":
                state["highs"][symbol] = max(state["highs"].get(symbol, price), price)
        except Exception as exc:
            print(f"[{stamp}] order failed {symbol} tag={client_id}: {exc}")
    state["ticks"] = state.get("ticks", 0) + 1
    state["last_equity"] = equity
    state["last_tick"] = stamp
    save_state(state_path, state)
    print(f"[{stamp}] tick done orders={orders_sent} seq={state['seq']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
