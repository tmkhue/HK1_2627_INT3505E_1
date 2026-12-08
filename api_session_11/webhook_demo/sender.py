"""Local payment API that creates and delivers payment webhooks."""

import json
import logging
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from uuid import uuid4

import requests
from flask import Flask, Response, jsonify, request

from config import (
    HOST,
    HTTP_TIMEOUT_SECONDS,
    MAX_JITTER_SECONDS,
    RETRY_DELAYS_SECONDS,
    SENDER_PORT,
    WEBHOOK_URL,
    sign_webhook,
    valid_payment,
)


app = Flask(__name__)
logger = logging.getLogger("sender")
event_bodies: dict[str, bytes] = {}


def retry_after_seconds(value: str | None) -> float:
    """Read Retry-After in seconds or as an HTTP date."""
    if not value:
        return 0.0
    value = value.strip()
    try:
        if value.isascii() and value.isdecimal():
            return float(int(value))
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, OverflowError):
        return 0.0


def retry_delay(attempt: int, retry_after: str | None) -> float:
    """Apply exponential backoff, jitter and the server's minimum delay."""
    backoff = RETRY_DELAYS_SECONDS[attempt - 1]
    return max(backoff + random.uniform(0, MAX_JITTER_SECONDS), retry_after_seconds(retry_after))


def deliver_webhook(event_id: str, body: bytes) -> bool:
    """Deliver the same event body for every attempt in this delivery."""
    headers = {
        "Content-Type": "application/json",
        "X-Event-ID": event_id,
        "X-Webhook-Signature": sign_webhook(body),
    }
    max_attempts = len(RETRY_DELAYS_SECONDS) + 1
    for attempt in range(1, max_attempts + 1):
        logger.info("Attempt %d/%d for %s", attempt, max_attempts, event_id)
        retry_after = None
        try:
            response = requests.post(
                WEBHOOK_URL,
                data=body,
                headers=headers,
                timeout=HTTP_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except (requests.Timeout, requests.ConnectionError) as error:
            logger.warning("Delivery error for %s: %s", event_id, error)
        except requests.RequestException as error:
            logger.error("Delivery stopped for %s: %s", event_id, error)
            return False
        else:
            status = response.status_code
            logger.info("Response for %s: HTTP %d", event_id, status)
            if 200 <= status < 300:
                logger.info("Webhook delivered successfully: %s", event_id)
                return True
            if status != 429 and not 500 <= status < 600:
                logger.warning("Delivery stopped for %s after HTTP %d", event_id, status)
                return False
            retry_after = response.headers.get("Retry-After")

        if attempt < max_attempts:
            delay = retry_delay(attempt, retry_after)
            logger.info("Retrying %s after %.2f seconds", event_id, delay)
            time.sleep(delay)

    logger.error("Delivery attempts exhausted for %s", event_id)
    return False


@app.post("/payments")
def create_payment() -> tuple[Response, int]:
    """Simulate a successful payment and send its event to the merchant."""
    payment = request.get_json(silent=True)
    if not isinstance(payment, dict) or not valid_payment(
        payment.get("order_id"), payment.get("amount"), payment.get("currency")
    ):
        return jsonify(error="Expected order_id, positive integer amount and currency code"), 400

    event_id = f"evt_{uuid4().hex}"
    event = {
        "event_id": event_id,
        "event_type": "payment.paid",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data": {
            "payment_id": f"pay_{uuid4().hex}",
            "order_id": payment["order_id"],
            "amount": payment["amount"],
            "currency": payment["currency"],
            "status": "paid",
        },
    }
    body = json.dumps(event, separators=(",", ":")).encode("utf-8")
    event_bodies[event_id] = body
    logger.info("Created event: %s", event_id)
    return jsonify(**event, webhook_delivered=deliver_webhook(event_id, body)), 201


@app.post("/events/<event_id>/redeliver")
def redeliver_event(event_id: str) -> tuple[Response, int]:
    """Resend an event created during the current sender process."""
    body = event_bodies.get(event_id)
    if body is None:
        return jsonify(error="Event not found"), 404

    logger.info("Redelivering event: %s", event_id)
    delivered = deliver_webhook(event_id, body)
    return jsonify(event_id=event_id, webhook_delivered=delivered), 200 if delivered else 502


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[SENDER] %(message)s")
    app.run(host=HOST, port=SENDER_PORT)
