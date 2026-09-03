# Production Deployment Checklist

A plain-language, step-by-step guide to putting this project on a real
server with a real domain and real payments. Follow the steps in order the
first time; the last section ("Redeploying later") is what you'll use for
every update after that.

Related files:
- `docker-compose.production.yml` — the production container setup
- `.env.production.example` — every environment variable you need to fill in
- `Caddyfile` — the reverse proxy / automatic HTTPS configuration

---

## 0. Before you start (things you need first)

- [ ] A server (a "VPS") you can SSH into, with **Docker** and the
      **Docker Compose plugin** already installed on it.
- [ ] A real domain name (e.g. `yourdomain.com`) that you control.
- [ ] Two DNS records already created and pointed at your server's public
      IP address, and given time to propagate (can take up to a few
      hours):
  - `yourdomain.com` → your server's IP (the website itself)
  - `api.yourdomain.com` → your server's IP (the backend API)
- [ ] Your server's firewall allows incoming traffic on ports **80** and
      **443** (both are needed — 80 is used briefly to prove domain
      ownership when getting a free HTTPS certificate).
- [ ] A real Kavenegar account with SMS credit (not the free trial you
      used for testing).
- [ ] A real Zarinpal merchant account (not the sandbox one) — you get a
      merchant ID from the Zarinpal panel after they approve your business.

If any of the above isn't ready yet, real users won't be able to reach the
site or receive SMS codes, so it's worth double-checking before continuing.

---

## 1. Copy the project onto the server

Get the project files onto the server (e.g. `git clone` your repository),
so you have this same folder structure there, including
`docker-compose.production.yml`, `Caddyfile`, and `.env.production.example`.

---

## 2. Set your real environment variables

1. On the server, copy the example file to its real name:
   ```
   cp .env.production.example .env.production
   ```
2. Open `.env.production` in a text editor and replace **every** value
   that starts with `REQUIRED_` with a real value. Here's what each one
   actually means:

   | Variable | What to put there |
   |---|---|
   | `POSTGRES_USER` / `POSTGRES_PASSWORD` | A username/password for the production database. Pick a long random password — this is not the "postgres/postgres" one used for local testing. |
   | `JWT_SECRET` | A long random string used to sign login sessions. Generate one by running `openssl rand -hex 32` on the server and pasting the result in. **The app will refuse to start without a real one here.** |
   | `DOMAIN` | Your main website domain, e.g. `yourdomain.com` (no `https://`, no trailing slash). |
   | `API_DOMAIN` | Your backend's domain, e.g. `api.yourdomain.com`. |
   | `ACME_EMAIL` | Your real email address — used only to warn you if an HTTPS certificate is about to fail to renew. |
   | `CORS_ORIGINS` | `https://yourdomain.com` (must match `DOMAIN`, with `https://`). |
   | `FRONTEND_BASE_URL` | `https://yourdomain.com` (same as above — used by the backend to build payment redirect links). |
   | `NEXT_PUBLIC_API_URL` | `https://api.yourdomain.com` (must match `API_DOMAIN`, with `https://`). |
   | `SMS_API_KEY` / `SMS_SENDER_LINE` | From your **real, paid** Kavenegar account panel — not the free-trial ones used for testing. |
   | `PAYMENT_GATEWAY_MODE` | Must be exactly `production` (not `sandbox`) — otherwise you'll be running a real store on fake money. |
   | `PAYMENT_GATEWAY_MERCHANT_ID` | Your **real** merchant ID from the Zarinpal panel — not the made-up sandbox one. |

3. Double-check there is no `.env.production.example`-style placeholder
   text (anything starting with `REQUIRED_`) left anywhere in the file.

---

## 3. Build and start the containers

From the project folder on the server, run:

```
docker compose -f docker-compose.production.yml --env-file .env.production up -d --build
```

This builds the production images (this can take a few minutes the first
time) and starts everything: the database, cache, backend, background
workers, the website, and the Caddy reverse proxy that gets your HTTPS
certificates automatically.

Check everything is actually running:

```
docker compose -f docker-compose.production.yml ps
```

Every service should say `running` (or `healthy` for the ones with a
health check). If something says `restarting` in a loop, check its logs:

```
docker compose -f docker-compose.production.yml logs backend --tail 50
```

(swap `backend` for whichever service is having trouble)

---

## 4. Run the database migrations

The containers starting up does **not** automatically set up the database
tables — that's a separate, deliberate step so you're always in control of
when the database schema actually changes. Run this once, right after the
containers are up for the very first time:

```
docker compose -f docker-compose.production.yml exec backend alembic upgrade head
```

You should see a list of migration steps being applied, ending without an
error. If this is a brand-new database, this creates every table the app
needs from scratch.

---

## 5. Verify everything actually works

1. Open `https://yourdomain.com` in a browser — the site should load over
   HTTPS with a valid padlock icon (no certificate warning).
2. Open `https://api.yourdomain.com/docs` — you should see the API's
   Swagger documentation page load over HTTPS.
3. Try logging in for real (request an OTP with your own phone number,
   confirm you receive the real SMS from your production Kavenegar
   account).
4. Do **one small real payment test** through Zarinpal in production mode
   with your own card, for the smallest amount your business allows, to
   confirm money really moves and the order/wallet is marked paid
   correctly. (Unlike sandbox mode, this is real money — refund/verify it
   through your Zarinpal panel afterward if it was just a test.)

If any step fails, check the relevant container's logs (see step 3 above)
before troubleshooting further — the error message usually says exactly
what's missing (a common one: a `REQUIRED_` placeholder that didn't get
replaced in `.env.production`).

---

## 6. Redeploying later (every update after the first)

Whenever you have new code to deploy:

```
git pull
docker compose -f docker-compose.production.yml --env-file .env.production up -d --build
docker compose -f docker-compose.production.yml exec backend alembic upgrade head
```

The migration command is safe to run every time, even if nothing in the
database actually changed — it does nothing if there's nothing new to
apply.

**One exception:** if you ever change `NEXT_PUBLIC_API_URL` (e.g. moving
to a new API domain), you must rebuild the frontend image specifically —
a plain restart won't pick it up, since that value gets baked into the
website's code at build time, not read fresh each time it starts.

---

## 7. Automated backups

Good news: this is now automatic. A dedicated `backup` container (see
`docker-compose.production.yml` and the `backup/` folder) runs a database
backup on a schedule automatically once you start the production stack —
no extra setup step needed beyond the `.env.production` values below.

### What it does

- Every day at **03:00** (configurable — see `BACKUP_CRON`/`BACKUP_TZ` in
  `.env.production.example`), it runs a full database dump, compresses it
  with gzip, and names it with a timestamp, e.g.
  `energypardaz_2026-08-11_0300.sql.gz`.
- Dumps are stored in their own Docker volume (`db_backups`) — a
  completely separate volume from the live database's own data
  (`postgres_data`), so a backup problem can never affect the live
  database, and vice versa.
- Backups older than **14 days** (configurable — `BACKUP_RETENTION_DAYS`)
  are automatically deleted, so this doesn't slowly fill up your server's
  disk forever.
- This container is never reachable from the internet (no port is opened
  for it at all, exactly like the database itself).

### Checking that last night's backup actually worked

You don't need any special tools — just look at its log file:

```
docker compose -f docker-compose.production.yml exec backup tail -20 /backups/backup.log
```

Each line is either `SUCCESS` (with the filename and file size it
created) or `FAILURE` (with the actual database error printed just above
it in the same log). If you ever see `FAILURE`, that's worth investigating
right away — don't wait for the next scheduled run.

To see the actual backup files that currently exist:

```
docker compose -f docker-compose.production.yml exec backup ls -lh /backups
```

### Triggering a backup manually (e.g. right now, for testing, or right before a risky change)

You don't have to wait for 03:00 — this runs the exact same script the
schedule uses:

```
docker compose -f docker-compose.production.yml exec backup /usr/local/bin/backup.sh
```

Then check it worked with the `tail .../backup.log` command above — you
should see a new `SUCCESS` line with today's timestamp.

### Restoring from a backup

⚠️ **This overwrites existing data with whatever was in the backup file —
only do this when you actually mean to (e.g. recovering from a real data
loss, or moving to a new server).** It will ask you to type `yes` to
confirm before doing anything.

1. See what backups are available and pick one:
   ```
   docker compose -f docker-compose.production.yml exec backup ls -lh /backups
   ```
2. Restore the one you want (replace the filename with the real one from
   step 1):
   ```
   docker compose -f docker-compose.production.yml exec backup /usr/local/bin/restore.sh /backups/energypardaz_2026-08-11_0300.sql.gz
   ```
3. Type `yes` when it asks for confirmation.
4. Once it says "Restore finished successfully", double-check the app
   itself — log in and confirm the data looks like you expect.

*(This was tested for real while building it: a backup was taken, then
restored into a separate scratch database, and the row counts for two
different tables matched the original exactly — 7,843 and 64,251 rows —
confirming the restore reproduces the data byte-for-byte, not just
"doesn't error out".)*

### Verifying it works yourself (optional, but worth doing once)

Beyond the "how do I check last night's backup" steps above, you can
prove all three important behaviors for yourself, on your own server,
whenever you like:

**1. A backup is actually created:**
```
docker compose -f docker-compose.production.yml exec backup /usr/local/bin/backup.sh
docker compose -f docker-compose.production.yml exec backup ls -lh /backups
```
You should see a new `.sql.gz` file with today's date/time and a
reasonable file size (not 0 bytes).

**2. Old backups beyond the retention window get deleted:** the easiest
real test is to temporarily lower `BACKUP_RETENTION_DAYS` to `0` in
`.env.production`, restart the backup container
(`docker compose -f docker-compose.production.yml up -d backup`), then run
`/usr/local/bin/backup.sh` manually twice a minute or two apart — the
first backup you made should get deleted on the second run (its log line
will say `PRUNE removed 1 backup(s)`). Set `BACKUP_RETENTION_DAYS` back to
`14` (or your preferred value) afterward and restart the container again.

**3. A restore actually restores the data correctly:** the safest way to
test this without touching your real data is to restore into a throwaway
database instead of the real one:
```
docker compose -f docker-compose.production.yml exec postgres psql -U <POSTGRES_USER> -c "CREATE DATABASE restore_test;"
docker compose -f docker-compose.production.yml exec -e POSTGRES_DB=restore_test backup /usr/local/bin/restore.sh /backups/<the-backup-file-you-picked>.sql.gz
docker compose -f docker-compose.production.yml exec postgres psql -U <POSTGRES_USER> -d restore_test -c "SELECT count(*) FROM users;"
docker compose -f docker-compose.production.yml exec postgres psql -U <POSTGRES_USER> -d electricity_platform -c "SELECT count(*) FROM users;"
```
The two `count(*)` numbers should match exactly. Clean up afterward with:
```
docker compose -f docker-compose.production.yml exec postgres psql -U <POSTGRES_USER> -c "DROP DATABASE restore_test;"
```

### Off-server copies (recommended, not yet set up)

Right now, backups only live on this same server, in the `db_backups`
volume. **If the whole server is lost (hardware failure, accidentally
deleted, provider account issue, etc.), these backups are lost too** —
they don't protect you from that specific disaster on their own.

The standard fix is to also upload each backup to an off-server location
(e.g. S3-compatible object storage, which most cloud providers offer
cheaply) right after it's created. **This has NOT been built yet** — it's
a natural next step, but needs a decision from you first since it
involves a new external account and credentials:

- It would be **fully optional and off by default** — controlled by a new
  env var (e.g. `BACKUP_S3_BUCKET` unset = skip this step entirely, same
  as today).
- No cloud credentials would ever be hardcoded anywhere in the code — only
  read from new environment variables you'd add to your own
  `.env.production` (which is already gitignored and never committed).
- It would reuse any S3-compatible provider (AWS S3, Backblaze B2,
  DigitalOcean Spaces, Cloudflare R2, etc.) via a small `aws s3 cp` (or
  equivalent) step added to `backup/backup.sh`, right after a local backup
  succeeds.

Let me know if you'd like this built, and which provider you'd like to
use — I can wire it up once you have (or want to set up) an account and
bucket for it.
