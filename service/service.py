import os
import random
import time
from datetime import datetime, timezone

SERVICE_NAME = os.environ.get("SERVICE_NAME", "unknown-service")
LOG_FILE = os.environ.get("LOG_FILE", "/logs/service.log")

# --------------------------------------------------------------------------- #
# Domain-specific log message templates per service
# --------------------------------------------------------------------------- #
MESSAGES = {
    "order-service": [
        ("INFO",    "Order #{id} created for user {user}"),
        ("INFO",    "Order #{id} status updated to PROCESSING"),
        ("INFO",    "Order #{id} dispatched via courier"),
        ("INFO",    "Order #{id} delivered successfully"),
        ("WARNING", "Order #{id} delayed — carrier issue"),
        ("ERROR",   "Order #{id} payment failed, rolling back"),
        ("INFO",    "Order #{id} cancelled by user {user}"),
    ],
    "payment-service": [
        ("INFO",    "Payment ${amount} initiated by user {user}"),
        ("INFO",    "Payment #{id} authorised by gateway"),
        ("INFO",    "Payment #{id} settled successfully"),
        ("WARNING", "Payment #{id} gateway timeout, retrying"),
        ("ERROR",   "Payment #{id} declined: insufficient funds"),
        ("ERROR",   "Fraud alert triggered for payment #{id}"),
        ("INFO",    "Refund ${amount} processed for order #{id}"),
    ],
    "user-service": [
        ("INFO",    "User {user} registered successfully"),
        ("INFO",    "User {user} logged in from {ip}"),
        ("INFO",    "User {user} updated profile"),
        ("WARNING", "User {user} failed login attempt (attempt {n}/5)"),
        ("ERROR",   "User {user} account locked after too many failed attempts"),
        ("INFO",    "User {user} password reset requested"),
        ("INFO",    "User {user} session expired"),
    ],
}

FALLBACK = [
    ("INFO",    "Service heartbeat ok"),
    ("WARNING", "High memory usage detected"),
    ("ERROR",   "Unexpected error in request handler"),
]


def next_log():
    templates = MESSAGES.get(SERVICE_NAME, FALLBACK)
    level, template = random.choice(templates)
    message = template.format(
        id=random.randint(1000, 9999),
        user=f"user_{random.randint(1, 200)}",
        amount=round(random.uniform(5.0, 999.99), 2),
        ip=f"10.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}",
        n=random.randint(1, 4),
    )
    return level, message


def main():
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    print(f"[{SERVICE_NAME}] Writing logs to {LOG_FILE}", flush=True)

    with open(LOG_FILE, "a", buffering=1) as fh:
        while True:
            ts = datetime.now(timezone.utc).isoformat()
            level, message = next_log()
            line = f"{ts} {level} [{SERVICE_NAME}] {message}\n"
            fh.write(line)
            print(line, end="", flush=True)
            time.sleep(random.uniform(0.5, 2.5))


if __name__ == "__main__":
    main()
