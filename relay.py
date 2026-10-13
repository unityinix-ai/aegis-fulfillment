"""Aegis fulfillment relay: Gumroad ping -> Aurora license key -> buyer email.

Flow:
  1. Gumroad POSTs an x-www-form-urlencoded ping to
     /gumroad/ping/<PING_PATH_TOKEN> on every sale / refund.
  2. The relay validates (path token, product allowlist, price), dedups on
     (sale_id, resource_name), and ACKs immediately (Gumroad allows 5s).
  3. A background task calls Aurora POST /issue and emails the buyer the key.
  4. Refund pings revoke the issued key (if AUTO_REVOKE_ON_REFUND).

Gumroad pings are UNSIGNED — the unguessable path token is the auth.
Treat the ping as a trigger: strict allowlist validation, fail closed.

Run:  uvicorn relay:app --host 0.0.0.0 --port 8787
"""
import hmac
import logging

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request

import config
from mailer import Mailer
from store import Store

log = logging.getLogger("fulfillment.relay")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Aegis fulfillment relay")


def _aurora_client() -> httpx.Client:
    # trust_env=False: host proxy settings must never break or intercept
    # these calls — they carry the issuance secret.
    return httpx.Client(trust_env=False, timeout=15)


def _issue_key_aurora(email: str, tier: str) -> dict:
    """POST /issue?licensee=<email>&tier=<tier> with X-Issuance-Secret."""
    headers = {}
    if config.AURORA_ISSUANCE_SECRET:
        headers["X-Issuance-Secret"] = config.AURORA_ISSUANCE_SECRET
    with _aurora_client() as c:
        r = c.post(
            f"{config.AURORA_BASE_URL}/issue",
            params={"licensee": email, "tier": tier},
            headers=headers,
        )
    r.raise_for_status()
    return r.json()


def _revoke_key_aurora(api_key: str) -> dict:
    """POST /revoke?api_key=<key> with Bearer <JWT secret>."""
    if not config.AURORA_JWT_SECRET:
        raise RuntimeError("AURORA_JWT_SECRET is required for revocation")
    with _aurora_client() as c:
        r = c.post(
            f"{config.AURORA_BASE_URL}/revoke",
            params={"api_key": api_key},
            headers={"Authorization": f"Bearer {config.AURORA_JWT_SECRET}"},
        )
    r.raise_for_status()
    return r.json()


def _build_state():
    return {
        "issue_key": _issue_key_aurora,
        "revoke_key": _revoke_key_aurora,
        "mailer": Mailer(
            host=config.SMTP_HOST, port=config.SMTP_PORT,
            user=config.SMTP_USER, password=config.SMTP_PASSWORD,
            sender=config.SMTP_FROM, support_email=config.SUPPORT_EMAIL,
            term_days=config.LICENSE_TERM_DAYS,
        ),
        "store": Store(config.STORE_PATH),
    }


_state = _build_state()
app.state.issue_key = _state["issue_key"]
app.state.revoke_key = _state["revoke_key"]
app.state.mailer = _state["mailer"]
app.state.store = _state["store"]


@app.get("/health")
def health():
    return {"ok": True, "service": "aegis-fulfillment-relay"}


def _is_true(value) -> bool:
    return str(value or "").strip().lower() == "true"


def _handle_sale(form: dict, tier: str):
    """Background: issue key via Aurora, record it, email the buyer."""
    sale_id = form.get("sale_id")
    email = form.get("email")
    subscription_id = form.get("subscription_id")
    try:
        result = app.state.issue_key(email, tier)
        api_key = result["api_key"]
        token = result["token"]
    except Exception:
        # Fail loud; operator replays or reconciles. (Dead-letter TODO: persist
        # the failed form for a retry worker — see DESIGN.md.)
        log.exception("Aurora /issue failed for sale_id=%s email=%s", sale_id, email)
        return
    app.state.store.record_issuance(sale_id, api_key, token, email, tier,
                                    subscription_id)
    try:
        mode = app.state.mailer.send_license(email, api_key, token, tier)
    except Exception:
        log.exception("email failed for sale_id=%s email=%s (key issued, recorded)", sale_id, email)
        return
    log.info("fulfilled sale_id=%s tier=%s email=%s via=%s", sale_id, tier, email, mode)


def _handle_refund(form: dict):
    """Background: revoke the key issued for the refunded sale."""
    sale_id = form.get("sale_id")
    if not config.AUTO_REVOKE_ON_REFUND:
        log.info("refund ping for sale_id=%s noted (auto-revoke OFF)", sale_id)
        return
    row = app.state.store.key_for_sale(sale_id)
    if not row:
        log.warning("refund ping for unknown sale_id=%s — nothing to revoke", sale_id)
        return
    try:
        app.state.revoke_key(row["api_key"])
    except Exception:
        log.exception("revoke failed for sale_id=%s", sale_id)
        return
    log.info("revoked key for refunded sale_id=%s email=%s", sale_id, row["email"])


@app.post("/gumroad/ping/{token}")
async def gumroad_ping(token: str, request: Request, background: BackgroundTasks):
    # 1. Auth: unguessable path token (pings are unsigned).
    if not hmac.compare_digest(token, config.PING_PATH_TOKEN):
        raise HTTPException(status_code=404, detail="not found")

    form = dict(await request.form())
    sale_id = form.get("sale_id")
    resource = form.get("resource_name", "sale") or "sale"
    if not sale_id:
        raise HTTPException(status_code=400, detail="missing sale_id")

    store = app.state.store
    if store.seen_ping(sale_id, resource):
        return {"ok": True, "dedup": True}

    # 2. Refunds route to revocation regardless of other fields.
    if resource == "refund" or _is_true(form.get("refunded")):
        background.add_task(_handle_refund, form)
        return {"ok": True, "queued": "refund"}

    # 3. Test pings (buying your own product) never issue keys.
    if _is_true(form.get("test")):
        return {"ok": True, "skipped": "test"}

    # 4. Strict validation, fail closed. Non-2xx is NOT retried by Gumroad,
    #    so a rejection here is final — it means config/data is wrong, fix it.
    permalink = form.get("product_permalink")
    tier = config.PRODUCT_TIERS.get(permalink)
    if tier is None:
        log.error("ping for unknown product_permalink=%r sale_id=%s", permalink, sale_id)
        raise HTTPException(status_code=400, detail="unknown product")
    try:
        price_cents = int(form.get("price"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="bad price")
    if price_cents != config.EXPECTED_PRICE_CENTS:
        log.error("price mismatch sale_id=%s got=%s expected=%s",
                  sale_id, price_cents, config.EXPECTED_PRICE_CENTS)
        raise HTTPException(status_code=400, detail="price mismatch")
    email = (form.get("email") or "").strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="missing email")

    # 5. ACK fast; do the slow work after (Gumroad budget: 5s).
    background.add_task(_handle_sale, form, tier)
    return {"ok": True, "queued": "sale"}
