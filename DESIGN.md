# Aegis fulfillment relay — DESIGN

**What it is:** a small FastAPI service that turns a Gumroad sale into an
Aurora license key, automatically. Gumroad pings the relay on purchase →
relay calls Aurora `POST /issue` → buyer gets key + token by email.
Refund pings revoke the key.

**Status:** built and tested locally only. Nothing deployed, no Gumroad
webhooks created, no live products touched.

## Verified facts (not assumptions)

- Aurora key issuance (private `unityinix-ai/project-aurora`,
  `aurora/license_server/server.py` v1.2):
  - `POST /issue?licensee=<email>&tier=<tier>` + header `X-Issuance-Secret`
    (only enforced if the server's `ISSUANCE_SECRET` is set).
  - Returns `{"api_key": "aurora_live_…", "token": <JWT>, "price_usd": 29,
    "term_days": 30}`. **The JWT `token` is what `/verify` checks** — the
    buyer needs the token, not just the api_key. Both are emailed.
  - **No renewal endpoint.** Each issue = a fresh 30-day term. A monthly
    subscriber gets a *new* key each billing period (see decision 4).
  - `POST /revoke?api_key=…` needs `Authorization: Bearer <JWT secret>`.
  - **`PAID_DB` is in-memory** — all issued keys vanish on server restart
    (see decision 7).
- The public `vanguard/aurora` service is a different thing (WebSocket LLM
  router) — not involved in licensing.
- Gumroad ping (official docs, https://gumroad.com/ping):
  - Form-encoded POST to the ping URL you set per product in Gumroad
    settings. Fields used: `sale_id`, `resource_name` (`sale`|`refund`),
    `product_permalink`, `price` (USD cents), `email`, `subscription_id`,
    `recurrence`, `refunded`, `test`, `retry_count`.
  - **Unsigned.** Treat as trigger, not truth — relay validates product
    allowlist + price and fails closed.
  - At-least-once, unordered; dedup on (`sale_id`,`resource_name`) — a refund
    reuses the sale's `sale_id`.
  - Retry only on 499/500/502/503/504 (1m/3m/10m/1h, then stops). **5-second
    response budget** — relay ACKs immediately, works in background.
  - Refund pings can arrive *before* the sale ping.

## What was built (`~/workspace/product/fulfillment/`)

- `relay.py` — FastAPI: `POST /gumroad/ping/{token}`, `GET /health`.
  Path token is the auth (unguessable URL). Strict allowlist:
  `ymydex→swarm-core`, `bvwqc→dashboard`, `ynzapc→complete`, price == 2900¢.
  Test purchases never issue keys. Aurora calls use `trust_env=False` so
  host proxy settings can't break or intercept the issuance secret.
- `store.py` — SQLite: ping dedup + sale→key records.
- `mailer.py` — SMTP email; **log-only until `SMTP_HOST` is set**.
- `tests/test_relay.py` — **11/11 pass**: sale→issue→email, tier mapping,
  dedup, unknown product, price mismatch, test-mode skip, bad token,
  missing sale_id, refund→revoke, refund of unknown sale, health.
- End-to-end smoke against the *real* Aurora server: ping → key issued and
  stored → `/verify` = **allow** → refund ping → revoke → `/verify` =
  **deny**. All green.

## Decisions for Alexander (his call)

1. **Hosting.** The relay needs a public HTTPS URL for Gumroad's ping.
   Options: free tier (Render/Railway/Fly) or his own machine + tunnel.
   Not deployed — his word picks the host.
2. **Secrets** (his hand, via vault/env on the host):
   `PING_PATH_TOKEN` (generate: `python3 -c "import secrets;
   print(secrets.token_urlsafe(32))"`), `AURORA_ISSUANCE_SECRET` (must match
   the Aurora server's), `AURORA_JWT_SECRET` (only if auto-revoke stays on),
   `SMTP_HOST/PORT/USER/PASSWORD`, `SMTP_FROM`.
3. **Sender email + delivery format.** Current: plain email with api_key +
   token from `SMTP_FROM`. Alternatives: a claim page, or stuffing Gumroad's
   own license field. His call.
4. **Renewal semantics.** Aurora can't renew — each monthly charge issues a
   brand-new 30-day key, emailed to the buyer. Acceptable, or build a
   `/renew` endpoint on Aurora first?
5. **Refunds.** Auto-revoke is ON by default. Keep, or switch to a manual
   review queue?
6. **Trust depth.** Relay validates product + price; stronger = read the sale
   back via the Gumroad API (needs his Gumroad access token — his hand).
7. **Key persistence.** Aurora's `PAID_DB` is in-memory: a restart wipes every
   issued key. Persist to SQLite/Postgres before launch, or accept the risk.
8. **Reconciliation.** No periodic job yet — recommend a daily check of
   Gumroad sales vs. issued keys. Build on request.
9. **Gumroad dashboard steps** (his hand): set each product's ping URL to
   `https://<relay-host>/gumroad/ping/<PING_PATH_TOKEN>`.
10. **Dead letters.** If Aurora `/issue` fails *after* the relay ACKed the
    ping, it's logged only — no retry queue yet. Add one before launch, or
    accept manual reconciliation.
