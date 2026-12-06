# Free ways to run the app for the whole team

The app needs five things: the API, a Celery worker, PostgreSQL, Redis and
a disk for uploads. That rules out most "free web hosting" and leaves two
realistic options. Free-tier rules change often, so re-check them before
you rely on any of this (last reviewed December 2026).

| Option | Cost | Uptime | Good for |
|---|---|---|---|
| A. One teammate's computer + Cloudflare Quick Tunnel | free, no account | only while that computer and the tunnel run | demos, the course/hackathon defence |
| B. Oracle Cloud "Always Free" ARM VM | free, needs a card | 24/7 | a real always-on server |
| C. Render, Vercel, Netlify, Railway free plans | free or trial | see below | **not suitable** for this app |

## A. Teammate's computer + Cloudflare Quick Tunnel

Everyone opens the same public HTTPS link and works with the same database.
The computer must be on, and it must be able to reach OpenRouter (see the
region note in the README).

```bash
# 1. start the stack (the dev override publishes port 8000)
docker compose up -d --build
docker compose exec api python -m scripts.create_admin you@mail.com 'strong-password'

# 2. open a free tunnel (no account needed)
docker run --rm --network host cloudflare/cloudflared:latest \
    tunnel --url http://localhost:8000
```

The command prints an address like `https://random-words.trycloudflare.com`;
share it with the team. Notes:

- The address changes every time the tunnel restarts and the tunnel dies with
  the terminal. Run it inside `tmux`/`screen`, or in the background with
  `-d` instead of `--rm`.
- Quick tunnels have no uptime guarantee and are meant for testing and
  demos. A permanent address needs a free Cloudflare account and your own
  domain (named tunnel).
- Do **not** run `scripts.seed` with the demo admin on a public address.

## B. Oracle Cloud Always Free VM (a real server)

Oracle's free tier includes Arm-based Ampere A1 virtual machines (up to
4 OCPUs and 24 GB RAM in total) without a time limit, plus two small AMD
instances. Things to know:

- Sign-up requires a credit or debit card (prepaid and virtual cards are not
  accepted), and a phone number. Cards issued in some countries may not
  pass; check this before planning around it.
- A1 capacity is limited: creating an instance may fail with "Out of
  capacity" in a busy region; retry later or choose another availability
  domain.
- Accounts idle for a long time can be reclaimed; keep the VM in use.

Steps (Ubuntu image, Arm shape `VM.Standard.A1.Flex`, 2 OCPU / 12 GB is
plenty):

1. In the VCN security list open ingress TCP ports 22, 80 and 443; on the
   VM also allow them in the firewall (`sudo ufw allow 80,443/tcp`).
2. Install Docker: `curl -fsSL https://get.docker.com | sudo sh`.
3. `git clone` the repository, `cp .env.example .env`, set real secrets
   (`SECRET_KEY`, the PostgreSQL password, `OPENROUTER_API_KEY`) and
   `DOMAIN`.
4. A domain is required for HTTPS. Free options: a DuckDNS subdomain, or
   `<ip-with-dashes>.sslip.io` which resolves to your IP without registering
   anything.
5. Start: `docker compose --profile prod -f docker-compose.yml up -d --build`,
   then `python -m scripts.seed --no-admin` and `scripts.create_admin`.
6. Add the daily backup cron from [RUNBOOK.md](RUNBOOK.md).

All images used by the project (python, postgres, redis, caddy) are
multi-architecture, so Arm works. Being outside your home region also
removes the OpenRouter 403 problem.

## C. Why typical free plans do not fit

- **Render free:** web services sleep after about 15 minutes without traffic
  and take around a minute to wake; the free Postgres database expires after
  30 days; there is no free background worker and no persistent disk for
  uploads.
- **Vercel / Netlify:** designed for static sites and serverless functions;
  they cannot run a Celery worker, Redis or a long (minutes-long) model
  request.
- Trial-credit platforms stop working when the credit is used up.

## Before exposing the app publicly

- Do not use the demo admin; create your own admin with a strong password.
- Set a long random `SECRET_KEY` and change the database password.
- Remember that anyone with the link can register and upload files, which
  spends your free LLM quota (`MAX_ACTIVE_SUBMISSIONS_PER_USER` limits the
  damage per user). Share the link only with the team, or add an invite
  check before opening it wider.
- Rotate the OpenRouter key if it was ever pasted in a chat or committed.
