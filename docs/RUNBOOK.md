# Runbook

All commands run in the project directory on the server. In production
add `-f docker-compose.yml` so the dev override is not loaded; the
examples use `DC="docker compose -f docker-compose.yml"`.

## One-time GitHub setup
```bash
gh repo create interview-trainer --private --source . --push
gh api -X PUT repos/:owner/interview-trainer/branches/main/protection --input - <<'JSON'
{"required_status_checks":{"strict":true,"contexts":["check","compose"]},
 "enforce_admins":false,
 "required_pull_request_reviews":{"required_approving_review_count":1},
 "restrictions":null}
JSON
```
Then put real usernames into `.github/CODEOWNERS`.

## Status, restart, logs
```bash
$DC ps
curl -s https://your.domain/health
$DC restart api worker
$DC logs -f --tail=200 api worker
$DC logs api | jq 'select(.request_id=="<id>")'   # trace one request
```
Logs are JSON lines (`LOG_JSON=false` for plain text). A failing user
request id is in the `X-Request-ID` response header.

## Deploy a new version
```bash
git pull && $DC --profile prod up -d --build   # api applies migrations
```

## Backups
`deploy/backup.sh` writes `db-<date>.sql.gz` and `uploads-<date>.tar.gz` to
`./backups` and removes files older than 14 days. Cron (daily 03:00):
```
0 3 * * * cd /opt/interview-trainer && ./deploy/backup.sh >> backups/backup.log 2>&1
```
Copy `backups/` off the server too (rsync, rclone); a backup on the same
disk does not survive a disk failure.

## Restore
```bash
$DC stop api worker
gunzip -c backups/db-<date>.sql.gz | $DC exec -T db psql -U app -d app   # into an EMPTY database
docker run --rm -v interview-trainer_uploads:/data -v $PWD/backups:/backup alpine \
    sh -c "rm -rf /data/* && tar xzf /backup/uploads-<date>.tar.gz -C /data"
$DC start api worker
```
To restore into a non-empty DB: `$DC exec db psql -U app -c 'DROP DATABASE app' postgres`
then `CREATE DATABASE app OWNER app`. Test a restore on a spare machine at
least once.

## Rotate keys
- **OpenRouter key.** Edit `OPENROUTER_API_KEY` in `.env`, then run
  `$DC up -d --force-recreate api worker`.
- **Anthropic key:** edit `ANTHROPIC_API_KEY` in `.env`, then
  `$DC up -d api worker`.
- **SECRET_KEY:** changing it logs everyone out (JWTs become invalid).
- **DB password:** change in `.env` *and* inside the database
  (`ALTER USER app PASSWORD '...'`), keep `DATABASE_URL` in sync.

## Typical problems
- *Submission stuck in `uploaded`*: worker is down: `$DC logs worker`.
- *`failed` with a model API error.* Check the worker logs and the key and
  quota for the provider selected in `LLM_PROVIDER`.
- *Users get 429 on login*: 5 failures/min/IP; wait a minute. Behind
  Caddy the real client IP is taken from `X-Forwarded-For`.
- *Made a user admin by mistake*: `POST /admin/users/{id}/role`.
