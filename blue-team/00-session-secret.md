# Fix 00: Hard-coded session secret (W0)

| Field | Value |
|-------|-------|
| Author | Zoher Mohamed |
| Date | 2026-11-22 |
| Branch / PR | `fix/session-secret-zoher` / <PR link> |
| Course topic | Authentication (session integrity) |
| Related finding | found during self-test (Blue Team guide, W0) |

## The weakness
Flask signs the login cookie with `SECRET_KEY`. The key was written in the source code as `"dev-secret"` and the repository is public. Anyone who knows the key can forge a valid session cookie for any user (including the admin), which bypasses the login, the 2FA and the admin checks. Every other defense depends on this cookie being trustworthy.

## Root cause
A secret stored in source code is not a secret. The code had a known default value, so even a deployment that forgot to set the variable ran with a publicly known key.

## The fix
- `SECRET_KEY` is now read from the `SECRET_KEY` environment variable only. If it is missing, a random 64-character hex key is generated at start-up (`secrets.token_hex(32)`), so there is never a known default.
- Each team member keeps their own key in a local `.env` file. `.env` is listed in `.gitignore`, so it is never committed.
- `docker-compose.yml` passes the variable to the container (`SECRET_KEY: ${SECRET_KEY:-}`).
- Safer cookie flags: `SESSION_COOKIE_HTTPONLY = True` (JavaScript cannot read the cookie) and `SESSION_COOKIE_SAMESITE = "Lax"` (the cookie is not sent on cross-site POST requests).
- `SESSION_COOKIE_SECURE` is left in the code as a comment, because the lab runs over plain HTTP on 127.0.0.1. It must be enabled when the app is served over HTTPS.

## Where in the code
| File | Function / area | Change |
|------|-----------------|--------|
| `secureshop/config.py` | `Config.SECRET_KEY` | Removed the `"dev-secret"` default; use the env var or a random key from `secrets.token_hex(32)` |
| `secureshop/config.py` | `Config` | Added `SESSION_COOKIE_HTTPONLY` and `SESSION_COOKIE_SAMESITE` (and a commented `SESSION_COOKIE_SECURE`) |
| `docker-compose.yml` | service `web` | Added `environment: SECRET_KEY: ${SECRET_KEY:-}` |
| `.env` (local, not committed) | - | Each member's own random key |

## Other features checked
- Searched the whole repository for other hard-coded secrets: none found (`git grep -n "dev-secret"` returns nothing).
- `.env` is already in `.gitignore` and does not appear in `git status`.
- Limitation to mention in the report: if no `SECRET_KEY` is set, a new random key is generated on every restart (and on every auto-reload), so all users are logged out. That is why the `.env` file is used during development.

## How I tested
- [x] Normal flow still works (register, confirm, log in with the 2FA code from the mailbox, browse, add to cart).
- [ ] The attack now fails: a cookie signed with the old key `dev-secret` is rejected (user is treated as logged out).
- [ ] Changing `SECRET_KEY` in `.env` and restarting (`docker compose up -d --build`) logs out the existing session (old cookie no longer valid).
- [ ] `git grep -n "dev-secret"` finds nothing, and `.env` does not appear in `git status`.

## Evidence
Screenshots or outputs (put files in `blue-team/fixes/evidence/` if needed).
