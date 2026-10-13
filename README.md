# Aegis fulfillment relay

Gumroad sale → Aurora license key → buyer email. Local build; see
`DESIGN.md` for the full picture and the decisions Alexander still owns,
`DEPLOY_RENDER.md` for the $0 Render deploy path.

## Run the tests

```bash
~/workspace/hermes-venv/bin/python -m pytest tests/ -q
```

## Run locally (smoke)

```bash
cd ~/workspace/product/fulfillment
PING_PATH_TOKEN=dev_token_change_me \
AURORA_BASE_URL=http://localhost:8001 \
~/workspace/hermes-venv/bin/python -m uvicorn relay:app --port 8787
```

Fire a test ping (test purchases never issue keys — drop `test=true`
against a dev Aurora to issue for real):

```bash
curl -X POST http://localhost:8787/gumroad/ping/dev_token_change_me \
  -d "sale_id=s1" -d "resource_name=sale" \
  -d "product_permalink=ymydex" -d "price=2900" \
  -d "email=you@example.com"
```

## Environment

| Var | Purpose | Default |
|---|---|---|
| `AURORA_BASE_URL` | License server | `http://localhost:8000` |
| `AURORA_ISSUANCE_SECRET` | `X-Issuance-Secret` on `/issue` | unset |
| `AURORA_JWT_SECRET` | Bearer for `/revoke` | unset |
| `PING_PATH_TOKEN` | Unguessable ping URL token | `dev_token_change_me` |
| `EXPECTED_PRICE_CENTS` | Required price | `2900` |
| `AUTO_REVOKE_ON_REFUND` | Revoke key on refund ping | `true` |
| `SMTP_HOST/PORT/USER/PASSWORD/FROM` | Email sending (unset = log-only) | unset |
| `SUPPORT_EMAIL` | Shown in the license email | `unityinix@gmail.com` |
| `FULFILLMENT_DB` | SQLite path | `./fulfillment.db` |

## Files

- `relay.py` — FastAPI app: ping endpoint, validation, background fulfill
- `config.py` — env config
- `store.py` — SQLite dedup + issuance records
- `mailer.py` — license email (log-only until SMTP set)
- `tests/test_relay.py` — 11 tests
