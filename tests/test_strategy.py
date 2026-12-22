"""Offline unit tests for the scoring and sizing logic (no network, no keys)."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "strategy"))
from bot import score_symbol, target_weights  # noqa: E402
from bind import bind_nonce  # noqa: E402


def rising_closes(n=97, drift=0.001, wiggle=0.0005):
    price, closes = 100.0, []
    for i in range(n):
        price *= 1 + drift + wiggle * math.sin(i / 3.0)
        closes.append(price)
    return closes


def test_uptrend_scores_positive():
    result = score_symbol(rising_closes())
    assert result["score"] > 0
    assert result["r12h"] > 0


def test_downtrend_scores_negative():
    result = score_symbol(rising_closes(drift=-0.0015))
    assert result["score"] < 0


def test_weights_respect_caps():
    signals = {f"S{i}-USD": {"price": 10.0, "score": 1.0 - i * 0.05,
                             "daily_vol": 0.02, "r1h": 0.0, "r12h": 0.0}
               for i in range(10)}
    signals["BTC-USD"] = {"price": 10.0, "score": 0.9, "daily_vol": 0.015,
                          "r1h": 0.0, "r12h": 0.0}
    weights, exposure = target_weights(signals)
    assert 0 < exposure <= 0.85
    assert all(w <= 0.30 + 1e-9 for w in weights.values())
    assert len(weights) <= 7


def test_no_positive_scores_means_cash():
    signals = {"BTC-USD": {"price": 10.0, "score": -1.0, "daily_vol": 0.02,
                           "r1h": 0.0, "r12h": 0.0}}
    weights, exposure = target_weights(signals)
    assert weights == {} and exposure == 0.0


def test_bind_nonce_shape():
    nonce = bind_nonce("predicted-crypto-race-01", "acct", "agt_x")
    assert len(nonce) == 44 and nonce.startswith("mf1:")
    assert all(c in "abcdefghijklmnopqrstuvwxyz234567" for c in nonce[4:])
