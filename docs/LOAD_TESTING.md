# Load Testing Guide (plain language)

This tests how the API behaves when **50 people use it at the same time** —
logging in, checking their dashboard, pricing a purchase, and checking
their wallet, over and over, like real customers browsing. It uses a free
tool called **Locust**.

Related files:
- `loadtest/locustfile.py` — the actual test script (what each simulated
  "user" does)
- `backend/scripts/seed_load_test_users.py` — creates 50 dummy test
  accounts to log in as

---

## 0. One important setting to temporarily change first

The login endpoint has a built-in security feature: it refuses more than
**20 login attempts from the same computer within 15 minutes** (this stops
hackers from guessing passwords — see the "Security review" entry in
`changelog.md`). That's great for security, but it means if you start this
test as-is, roughly 30 of your 50 simulated logins will fail immediately
with an error, not because anything is actually broken, but because the
test computer itself looks like it's trying to brute-force a login.

So, **only while you're running this test**, temporarily raise that limit:

1. Open `backend/app/modules/auth/router.py` in a text editor.
2. Find this line (near the top of the file):
   ```
   _login_ip_limiter = rate_limiter("login_ip", max_requests=20, window_seconds=900)
   ```
3. Change `max_requests=20` to `max_requests=500`, so it reads:
   ```
   _login_ip_limiter = rate_limiter("login_ip", max_requests=500, window_seconds=900)
   ```
4. Save the file and restart the backend so it picks up the change:
   ```
   docker compose restart backend
   ```
5. **After you're done testing**, change `500` back to `20` and restart the
   backend again — don't leave this raised.

(This is safe to do on your local/dev setup. Never do this to a real
production server's code just to run a load test against it — load-test a
staging copy instead, if you ever need to test the live production
environment.)

---

## 1. Create 50 test accounts to log in as

The test needs 50 real accounts to log in with. Create them once with:

```
docker compose exec backend python -m scripts.seed_load_test_users
```

This creates accounts `loadtest001` through `loadtest050`, all with the
password `LoadTest123!`. They're dummy accounts — safe to create on your
local/dev database, but never run this against a real production database
with real customers on it.

---

## 2. Run the test

You don't need to install anything new — this uses Docker, which you
already have.

Make sure your normal app is already running first (`docker compose up
-d`), then run:

```
docker run --rm -it -p 8089:8089 -v "${PWD}/loadtest:/mnt/locust" locustio/locust -f /mnt/locust/locustfile.py --host http://host.docker.internal:8000
```

(If that `${PWD}` part doesn't work in your terminal, replace it with the
full path to this project folder, e.g.
`-v "C:\cursor\energypardaz\loadtest:/mnt/locust"`.)

*(Alternative, if you already have Python installed and prefer not to use
Docker for this: `pip install -r loadtest/requirements.txt` then `locust -f
loadtest/locustfile.py --host http://localhost:8000`.)*

## 3. Open the control panel and start the test

1. Open your browser to **http://localhost:8089** — this is Locust's own
   control panel.
2. Fill in:
   - **Number of users**: `50`
   - **Ramp up**: `5` (starts 5 simulated users per second, so all 50 are
     running within 10 seconds)
   - **Host**: already filled in from the command above
3. Click **Start**.

Let it run for at least **2–3 minutes** so the numbers settle down, rather
than judging it from the first few seconds.

---

## 4. Reading the results

Locust shows a live table (one row per action, e.g. `/auth/login`,
`/dashboard/summary`, `/purchase/quote`, `/wallet`) and charts. The two
numbers that matter most:

### "Average response time" — how fast the server replied

This is: on average, how many milliseconds did it take the server to
answer each request?

| Average response time | What it means |
|---|---|
| Under ~200ms | 🟢 Good — feels instant to a user |
| ~200–500ms | 🟡 Acceptable — noticeable but not annoying |
| ~500ms–1.5s | 🟠 Concerning — users will feel the app is "slow" |
| Over ~1.5s | 🔴 Bad — users will think something is broken |

Also glance at the **"95%" / "99%" columns** if shown (sometimes labeled
p95/p99) — these show the response time for the *slowest* 5% or 1% of
requests, not just the average. A good average can still hide a bad
experience for some users if the p95/p99 numbers are much higher than the
average — that's worth a second look if it happens.

### "Error rate" / "Failures" — how often the server failed to answer properly

This is the percentage of requests that came back as an error (like "500
Internal Server Error", "502 Bad Gateway", a timeout, or a wrong/unexpected
response) instead of succeeding normally.

| Error rate | What it means |
|---|---|
| 0% | 🟢 Ideal |
| Under ~1% | 🟡 Usually fine — could be a handful of unlucky timing/network blips |
| ~1–5% | 🟠 Concerning — something is struggling under this much load |
| Over ~5% | 🔴 Bad — the app is meaningfully failing real users at this load level |

**Important:** if you skipped step 0 above, you'll see a burst of failures
on `/auth/login` specifically (and nowhere else) — that's the rate limiter
doing exactly what it's supposed to do for security, not a real problem
with the app's capacity. Go back and do step 0 first for an honest result.

---

## 5. Stopping the test and what to do with the results

Click **Stop** in the Locust web page when you're done. You can also
download a CSV/HTML report of the run from Locust's "Download Data" tab if
you want to save the numbers for later comparison (e.g. before/after a
performance change).

If the numbers came back concerning (slow responses or a real error rate,
not just the login-limiter false alarm), that's useful information *before*
real customers hit the same problem — it usually means the server needs
more resources (see `docker-compose.production.yml`'s `--workers` setting
for the backend) or a specific slow endpoint needs investigating (the one
with the worst numbers in Locust's table is exactly where to look first).

Don't forget step 0's last instruction: change the login limit back to
`20` and restart the backend once you're done testing.
