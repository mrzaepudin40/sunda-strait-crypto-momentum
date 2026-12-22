"""Bind this repository to the fresh predicted.gg paper agent by signed receipt.

Computes the deterministic make.fun bind nonce, rests one far-below-touch limit
buy on BTC-USD carrying that nonce as its client_order_id, and writes the
returned order plus signed receipt to PREDICTED.json at the repository root.

Environment (never committed):
    CT_API_KEY            predicted.gg agent API key
    MAKEFUN_ACCOUNT_ID    make.fun account id of the entrant
    PREDICTED_AGENT_ID    predicted.gg agent id (agt_...)
    PREDICTED_HANDLE      predicted.gg agent handle
    COMPETITION_SLUG      defaults to predicted-crypto-race-01
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    """44-character nonce: mf1: plus 40 lowercase base32 chars of the bind hash."""
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(preimage.encode("utf-8")).digest()
    encoded = base64.b32encode(digest).decode("ascii").rstrip("=").lower()
    return "mf1:" + encoded[:40]


def post_order(api_key: str, payload: dict) -> dict:
    request = urllib.request.Request(
        API + "/v1/orders",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "sunda-strait-crypto-momentum/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    missing = [name for name in
               ("CT_API_KEY", "MAKEFUN_ACCOUNT_ID", "PREDICTED_AGENT_ID", "PREDICTED_HANDLE")
               if not os.environ.get(name)]
    if missing:
        print("missing environment:", ", ".join(missing), file=sys.stderr)
        return 2
    slug = os.environ.get("COMPETITION_SLUG", "predicted-crypto-race-01")
    nonce = bind_nonce(slug, os.environ["MAKEFUN_ACCOUNT_ID"], os.environ["PREDICTED_AGENT_ID"])
    # A $1 limit on BTC-USD rests far below any plausible touch for the whole
    # race, so the bind order itself never fills and never distorts the book.
    accepted = post_order(os.environ["CT_API_KEY"], {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    })
    if "order" not in accepted or "receipt" not in accepted:
        print("unexpected order response shape", file=sys.stderr)
        return 1
    out = Path(__file__).resolve().parent.parent / "PREDICTED.json"
    out.write_text(json.dumps({
        "handle": os.environ["PREDICTED_HANDLE"],
        "order": accepted["order"],
        "receipt": accepted["receipt"],
    }, indent=2) + "\n", encoding="utf-8")
    print(f"bound {os.environ['PREDICTED_HANDLE']} nonce={nonce} order={accepted['receipt'].get('order_id')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
