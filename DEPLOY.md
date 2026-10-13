# Deploy the fulfillment relay — Alexander's hand (~20 minutes)

Everything buildable is done. The relay code is pushed to the **private**
`unityinix-ai/aegis-fulfillment` repo. What remains needs your Render
account and your Gumroad dashboard — I can't click those for you.

## 0. Prerequisites

- Free Render account: https://render.com (no card). Sign in with GitHub
  as `unityinix-ai` so Render can see the private repos.
- Your ping token is saved locally (never committed):
  `~/workspace/product/fulfillment/.ping_token`

## 1. Deploy Aurora FIRST (the relay calls it)

1. Render dashboard → **New → Web Service** → connect private
   `unityinix-ai/project-aurora`. Plan: **Free**.
2. Environment variables:
   - `JWT_SECRET` = long random string (generate: `openssl rand -hex 32`).
     **Do not leave the dev default.**
   - `ISSUANCE_SECRET` = another long random string. Save both somewhere
     safe — the relay needs the same values below.
3. Deploy. First build takes a few minutes.
4. Verify: open `https://<your-aurora>.onrender.com/pricing` — should show
   `price_usd: 29`.
5. Copy the Aurora URL. You need it in step 2.

## 2. Deploy the relay

1. Render dashboard → **New → Web Service** → connect private
   `unityinix-ai/aegis-fulfillment`. Plan: **Free**.
2. Environment variables:
   - `AURORA_BASE_URL` = your Aurora URL from step 1 (no trailing slash)
   - `AURORA_ISSUANCE_SECRET` = same value as Aurora's `ISSUANCE_SECRET`
   - `AURORA_JWT_SECRET` = same value as Aurora's `JWT_SECRET`
   - `PING_PATH_TOKEN` = contents of `.ping_token` (see step 0)
   - `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` = your mail
     sender (skip all four = log-only mode: keys print to Render logs,
     no email sent)
3. Deploy. Verify: `https://<your-relay>.onrender.com/health` → `{"ok": true}`.
4. Copy the relay URL.

## 3. Keep them awake (tell Paimon)

Free Render sleeps after ~15 min idle; a sleeping relay misses Gumroad's
5-second ping budget. Send Paimon both URLs — they go into the warm-ping
list so the 2-hour alarm keeps them alive, free.

## 4. Gumroad ping URLs (your dashboard)

For each of the three $29/mo products (Swarm Core `ymydex`, Dashboard
`bvwqc`, Complete `ynzapc`): product settings → ping/webhook URL, set to:

```
https://<your-relay>.onrender.com/gumroad/ping/<PING_PATH_TOKEN>
```

## 5. Launch risks (read before first sale)

- **Aurora's key DB is in-memory.** A restart wipes every issued key.
  Persist it (SQLite/Postgres) or accept the risk.
- **No renewal endpoint.** Each monthly charge issues a brand-new 30-day
  key by email. Tell buyers to expect a new key each month, or build
  `/renew` on Aurora first.
- **Dead letters.** If Aurora `/issue` fails after the relay ACKed Gumroad,
  it's logged only — check Render logs after the first sales until a retry
  queue exists.
