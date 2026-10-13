"""Fulfillment relay configuration — everything from environment.

No secrets in code. Copy the names below into the host's env / secret store.
"""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))

# --- Aurora license server -------------------------------------------------
AURORA_BASE_URL = os.getenv("AURORA_BASE_URL", "http://localhost:8000").rstrip("/")
# Sent as X-Issuance-Secret on POST /issue. Must match the server's ISSUANCE_SECRET.
AURORA_ISSUANCE_SECRET = os.getenv("AURORA_ISSUANCE_SECRET")
# Bearer for POST /revoke. This IS the Aurora JWT secret — only needed when
# AUTO_REVOKE_ON_REFUND is true.
AURORA_JWT_SECRET = os.getenv("AURORA_JWT_SECRET")

# --- Ping authentication ----------------------------------------------------
# Gumroad pings are UNSIGNED. The only authentication is an unguessable URL:
#   https://<host>/gumroad/ping/<PING_PATH_TOKEN>
# Generate with: python3 -c "import secrets; print(secrets.token_urlsafe(32))"
PING_PATH_TOKEN = os.getenv("PING_PATH_TOKEN", "dev_token_change_me")

# --- Product allowlist: Gumroad permalink -> Aurora tier --------------------
PRODUCT_TIERS = {
    "ymydex": "swarm-core",   # Aegis Swarm Core — Monthly License
    "bvwqc": "dashboard",     # Aegis Dashboard — Monthly License
    "ynzapc": "complete",     # Aegis Complete — Monthly License
}
EXPECTED_PRICE_CENTS = int(os.getenv("EXPECTED_PRICE_CENTS", "2900"))  # $29.00

# --- Refund policy -----------------------------------------------------------
AUTO_REVOKE_ON_REFUND = os.getenv("AUTO_REVOKE_ON_REFUND", "true").lower() == "true"

# --- Mail --------------------------------------------------------------------
# Unset SMTP_HOST -> log-only mode (keys printed to logs, no email sent).
SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SMTP_FROM = os.getenv("SMTP_FROM", "noreply@example.com")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "unityinix@gmail.com")

# --- Storage ------------------------------------------------------------------
STORE_PATH = os.getenv(
    "FULFILLMENT_DB", os.path.join(_HERE, "fulfillment.db")
)

LICENSE_TERM_DAYS = 30
