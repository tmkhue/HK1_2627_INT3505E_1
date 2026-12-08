"""Local configuration shared by the payment and merchant services."""

import hashlib
import hmac
import os
from pathlib import Path


HOST = "127.0.0.1"
SENDER_PORT = int(os.getenv("SENDER_PORT", "5000"))
RECEIVER_PORT = int(os.getenv("RECEIVER_PORT", "5001"))
WEBHOOK_URL = os.getenv(
    "WEBHOOK_URL", f"http://localhost:{RECEIVER_PORT}/webhooks/payment"
)
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "local-webhook-demo-secret").encode("utf-8")
DATABASE_PATH = Path(
    os.getenv("WEBHOOK_DB_PATH", str(Path(__file__).with_name("merchant.sqlite3")))
)

HTTP_TIMEOUT_SECONDS = 5
RETRY_DELAYS_SECONDS = (1, 2, 4, 8)
MAX_JITTER_SECONDS = 0.5
MAX_PAYMENT_AMOUNT = 2**63 - 1  # SQLite's largest signed integer.


def sign_webhook(body: bytes) -> str:
    """Sign the exact bytes sent in the webhook request."""
    digest = hmac.new(WEBHOOK_SECRET, body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def valid_payment(order_id: object, amount: object, currency: object) -> bool:
    """Validate the payment fields shared by the API request and webhook."""
    return (
        isinstance(order_id, str)
        and bool(order_id.strip())
        and type(amount) is int
        and 0 < amount <= MAX_PAYMENT_AMOUNT
        and isinstance(currency, str)
        and len(currency) == 3
        and currency.isascii()
        and currency.isalpha()
        and currency.isupper()
    )
