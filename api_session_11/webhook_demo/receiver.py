"""Local merchant API that verifies and processes payment webhooks."""

import hmac
import logging
import sqlite3
from contextlib import closing
from datetime import datetime

from flask import Flask, Response, jsonify, request

from config import DATABASE_PATH, HOST, RECEIVER_PORT, sign_webhook, valid_payment


app = Flask(__name__)
logger = logging.getLogger("receiver")


def initialize_database() -> None:
    """Create the tables and initialize the merchant counters."""
    with closing(sqlite3.connect(DATABASE_PATH)) as db:
        db.executescript(
            """
            BEGIN;
            CREATE TABLE IF NOT EXISTS simulated_failures (
                event_id TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS processed_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                payment_id TEXT NOT NULL,
                order_id TEXT NOT NULL,
                amount INTEGER NOT NULL,
                currency TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS merchant_stats (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                total_revenue INTEGER NOT NULL CHECK (typeof(total_revenue) = 'integer'),
                duplicate_events INTEGER NOT NULL
            );
            INSERT INTO merchant_stats (id, total_revenue, duplicate_events)
            VALUES (1, 0, 0) ON CONFLICT(id) DO NOTHING;
            COMMIT;
            """
        )


def valid_event(event: object, header_event_id: str | None) -> bool:
    """Validate a payment.paid payload and its corresponding event header."""
    if not isinstance(event, dict) or not header_event_id or not header_event_id.strip():
        return False
    if event.get("event_id") != header_event_id or event.get("event_type") != "payment.paid":
        return False

    created_at = event.get("created_at")
    if not isinstance(created_at, str):
        return False
    if created_at.endswith("Z"):
        created_at = f"{created_at[:-1]}+00:00"
    try:
        if datetime.fromisoformat(created_at).tzinfo is None:
            return False
    except ValueError:
        return False

    data = event.get("data")
    return (
        isinstance(data, dict)
        and isinstance(data.get("payment_id"), str)
        and bool(data["payment_id"].strip())
        and data.get("status") == "paid"
        and valid_payment(data.get("order_id"), data.get("amount"), data.get("currency"))
    )


def process_event(event: dict) -> str:
    """Simulate the initial failure, then record the event and revenue atomically."""
    event_id = event["event_id"]
    data = event["data"]
    with closing(sqlite3.connect(DATABASE_PATH)) as db, db:
        # Serialize competing deliveries before checking or modifying either table.
        db.execute("BEGIN IMMEDIATE")
        first_attempt = db.execute(
            "INSERT INTO simulated_failures (event_id) VALUES (?) ON CONFLICT(event_id) DO NOTHING",
            (event_id,),
        )
        if first_attempt.rowcount == 1:
            return "simulated_failure"

        insert_event = db.execute(
            """
            INSERT INTO processed_events (
                event_id, event_type, created_at, payment_id, order_id, amount, currency, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING
            """,
            (
                event_id, event["event_type"], event["created_at"], data["payment_id"],
                data["order_id"], data["amount"], data["currency"], data["status"],
            ),
        )
        if insert_event.rowcount == 0:
            db.execute("UPDATE merchant_stats SET duplicate_events = duplicate_events + 1 WHERE id = 1")
            return "duplicate"

        db.execute(
            "UPDATE merchant_stats SET total_revenue = total_revenue + ? WHERE id = 1",
            (data["amount"],),
        )
        return "processed"


@app.post("/webhooks/payment")
def receive_payment() -> tuple[Response, int]:
    """Authenticate and handle a single webhook delivery."""
    body = request.get_data()
    event_id = request.headers.get("X-Event-ID")
    signature = request.headers.get("X-Webhook-Signature", "")
    logger.info("Received event: %r", event_id)
    if not hmac.compare_digest(signature.encode("utf-8"), sign_webhook(body).encode("ascii")):
        logger.warning("Invalid signature for event %r: HTTP 401", event_id)
        return jsonify(error="Invalid webhook signature"), 401
    logger.info("Signature verified for %r", event_id)

    event = request.get_json(silent=True)
    if not valid_event(event, event_id):
        logger.warning("Invalid payload for event %r: HTTP 400", event_id)
        return jsonify(error="Invalid payment event or mismatched X-Event-ID"), 400

    try:
        outcome = process_event(event)
    except sqlite3.Error:
        logger.exception("Database error for event %r", event_id)
        return jsonify(error="Could not process event"), 500

    if outcome == "simulated_failure":
        logger.warning("Simulated failure for %s: HTTP 500", event_id)
        return jsonify(error="Simulated first delivery failure", event_id=event_id), 500
    if outcome == "duplicate":
        logger.info("Duplicate event ignored: %s", event_id)
    else:
        logger.info("Event processed successfully: %s", event_id)
        logger.info("Revenue updated: +%d %s", event["data"]["amount"], event["data"]["currency"])
    return jsonify(event_id=event_id, status=outcome), 200


@app.get("/stats")
def get_stats() -> Response:
    """Report committed revenue and delivery counters in one snapshot."""
    with closing(sqlite3.connect(DATABASE_PATH)) as db:
        processed, revenue, duplicates = db.execute(
            """
            SELECT (SELECT COUNT(*) FROM processed_events), total_revenue, duplicate_events
            FROM merchant_stats WHERE id = 1
            """
        ).fetchone()
    return jsonify(processed_events=processed, total_revenue=revenue, duplicate_events=duplicates)


@app.get("/events")
def get_events() -> Response:
    """List processed events in the original webhook format."""
    with closing(sqlite3.connect(DATABASE_PATH)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT * FROM processed_events ORDER BY rowid").fetchall()
    return jsonify([
        {
            "event_id": row["event_id"],
            "event_type": row["event_type"],
            "created_at": row["created_at"],
            "data": {
                "payment_id": row["payment_id"],
                "order_id": row["order_id"],
                "amount": row["amount"],
                "currency": row["currency"],
                "status": row["status"],
            },
        }
        for row in rows
    ])


initialize_database()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[RECEIVER] %(message)s")
    app.run(host=HOST, port=RECEIVER_PORT)
