# Deploy the Aegis fulfillment relay for $0 — Render free tier

Same proven path as the Aurora license server: no credit card, no coin.
Render's free tier runs the Dockerfile and gives the relay a public HTTPS
URL that Gumroad's pings can reach.

## The always-on decision (read this first)

Render's free tier is **750 instance-hours/month — exactly one always-on
service**. Yesterday's warm-urls.txt comment assigns that slot to the
**license server**. That assignment is backwards, and here's why:

- The **relay** faces Gumroad directly. Gumroad gives the ping **5 seconds**
  and retries only on 499/500/502/503/504. A sleeping relay cold-starts in
  30–60s — the ping times out, Gumroad likely doesn't retry, and **a paying
  buyer silently never gets their key**. The relay is the one service that
  cannot sleep.
- The **license server** only talks to the relay (background task, no time
  pressure — a cold start there is invisible) and to buyers' `/verify`
  calls (30–60s once in a while, tolerable at launch).

So: **the relay gets the one always-on slot.** The license server sleeps and
wakes on demand. When the first $29 covers it, Starter ($7/mo) can keep both
awake — your call, not a launch blocker.

The warm-ping cron should curl the **relay's** `/health`, not the license
server's `/pricing`. That's a change to the Paimon alarm schedule — needs
Alexander's word before anyone touches it.

## Alexander's hand only (~15 minutes)

1. Sign up at https://render.com — free account, no card (GitHub sign-in
   with `unityinix-ai` if the repo lives there; or deploy from this folder
   — see layout note).
2. Dashboard → **New → Web Service** → point at the repo/folder.
   - Runtime **Docker**, Dockerfile path `./Dockerfile`, plan **Free**.
3. **Environment → Environment Variables** — add (generate secrets with
   `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`):
   - `PING_PATH_TOKEN` = a long random token (this is the auth — the ping
     URL is `https://<relay>/gumroad/ping/<PING_PATH_TOKEN>`).
   - `AURORA_BASE_URL` = the deployed license server URL
     (e.g. `https://aurora-license-server.onrender.com`).
   - `AURORA_ISSUANCE_SECRET` = must match the license server's
     `ISSUANCE_SECRET`.
   - `AURORA_JWT_SECRET` = must match the license server's `JWT_SECRET`
     (needed for refund auto-revoke).
   - `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` /
     `SMTP_FROM` = the mailbox license emails come from. **Leave SMTP_HOST
     unset to start in log-only mode** — keys print to the Render logs, no
     email sent, nothing breaks.
4. Deploy. Health check hits `/health` → `{"ok": true, ...}`.
5. Copy the public URL, then in the **Gumroad dashboard** open each of the
   three $29 products → Settings → **Ping URL** and paste:
   `https://<relay-host>/gumroad/ping/<PING_PATH_TOKEN>`
   (products: `ymydex` Swarm Core, `bvwqc` Dashboard, `ynzapc` Complete).
6. Buy your own product ($29, refund it after) — a test ping never issues a
   key, so the relay logs should show `skipped: test` and nothing emailed.

## Repo layout note

`render.yaml`, `Dockerfile`, and `requirements.txt` live in
`~/workspace/product/fulfillment/` (this folder), because Render builds from
the repo root. App source is `relay.py` (+ `config.py`, `mailer.py`,
`store.py`) in the same folder.

## What changed since the build (2026-10-13)

- **Aurora key persistence is fixed.** `server.py` v1.4: `PAID_DB` now writes
  through to SQLite (`paid_db.sqlite3`, path via `PAID_DB_PATH`). Verified:
  issue → kill → reboot → `/verify` still allows; revoke → reboot →
  `/verify` denies. Survives sleep/wake; a redeploy wipes the disk (Render
  free tier), and the relay's own SQLite keeps issuance records for that
  case. Change is local + verified, **not committed** — commit/push on
  Alexander's word alongside yesterday's uncommitted IZANAGI work.
- **`python-multipart` added to the relay's requirements.** Without it the
  deployed relay 500s on every ping (form parsing needs it). Caught and
  fixed before deploy; all 11 relay tests still pass.

## Known limitations (unchanged by this deploy)

- Dead letters: if Aurora `/issue` fails *after* the relay ACKed the ping,
  it's logged only — manual reconciliation for now (see DESIGN.md #10).
- Renewal: Aurora has no `/renew` — each monthly charge issues a fresh
  30-day key (DESIGN.md #4).
- The license server still needs its own Render deploy (its DEPLOY_RENDER.md
  stands — just don't give it the always-on slot; see above).
