"""Module 8 - deliberately undocumented mock API with hidden business rules.

Run it with:

    python mock_api/server.py

Endpoints (no documentation is given to the probing module - that is the point):

    GET /api/refund?amount=<int>&days=<int>&member=<0|1>
    GET /api/price?quantity=<int>&unit_price=<int>
    GET /health

The hidden rules are implemented in ``refund_rules`` and ``price_rules``.  The
probing module never imports these functions; it only observes responses.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from flask import Flask, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

app = Flask(__name__)
CALL_LOG: list[dict] = []


# ---------------------------------------------------------------- hidden rules
def refund_rules(amount: int, days: int, member: int) -> dict:
    """Hidden policy: tiered by days, plus a small loyalty bonus."""
    if amount < 0 or days < 0:
        return {"refund_amount": 0, "policy": "invalid", "error": "negative input"}
    if days <= 30:
        base, policy = amount, "full"
    elif days <= 60:
        base, policy = amount // 2, "half"
    else:
        base, policy = 0, "none"
    bonus = (base * 5) // 100 if member else 0
    return {
        "refund_amount": base + bonus,
        "policy": policy,
        "loyalty_bonus": bonus,
        "days_remaining": max(0, 30 - days),
    }


def price_rules(quantity: int, unit_price: int) -> dict:
    """Hidden pricing: quantity tiers, then shipping, then 18% tax."""
    subtotal = quantity * unit_price
    if quantity >= 50:
        discount = 20
    elif quantity >= 20:
        discount = 10
    elif quantity >= 10:
        discount = 5
    else:
        discount = 0
    discounted = subtotal - (subtotal * discount) // 100
    shipping = 0 if discounted > 500 else 25
    tax = (discounted * 18) // 100
    return {
        "subtotal": subtotal,
        "discount_percent": discount,
        "shipping": shipping,
        "tax": tax,
        "total": discounted + shipping + tax,
    }


# ---------------------------------------------------------------- endpoints
def _int_arg(name: str, default: int = 0) -> int:
    raw = request.args.get(name, default)
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"parameter '{name}' must be an integer") from None


@app.get("/api/refund")
def refund():
    try:
        amount = _int_arg("amount")
        days = _int_arg("days")
        member = 1 if _int_arg("member") else 0
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    payload = refund_rules(amount, days, member)
    CALL_LOG.append({"endpoint": "/api/refund",
                     "params": {"amount": amount, "days": days, "member": member}, "response": payload})
    return jsonify(payload)


@app.get("/api/price")
def price():
    try:
        quantity = _int_arg("quantity")
        unit_price = _int_arg("unit_price", 100)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    payload = price_rules(quantity, unit_price)
    CALL_LOG.append({"endpoint": "/api/price",
                     "params": {"quantity": quantity, "unit_price": unit_price}, "response": payload})
    return jsonify(payload)


@app.get("/health")
def health():
    return jsonify({"status": "ok", "calls": len(CALL_LOG)})


@app.get("/api/_log")
def log():
    """Debug helper only; the probe module never uses it."""
    return jsonify(CALL_LOG[-100:])


def main() -> None:
    parser = argparse.ArgumentParser(description="Mock black-box API for the project demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5005)
    args = parser.parse_args()
    print(f"Mock API listening on http://{args.host}:{args.port} (endpoints: /api/refund, /api/price)")
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
