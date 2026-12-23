# Security fixes applied to SecureShop

| Area | Fix | File |
|------|-----|------|
| Session secret | No default key in code (environment or random), HttpOnly and SameSite cookies | `config.py`, `docker-compose.yml` |
| Price | Always read from the products table | `shop.py`, `product.html` |
| Quantity | 1 to 99, checked on add, update and checkout | `shop.py` |
| Coupons | Once per cart and per account, 50% cap, one personal newsletter code per address | `shop.py`, `db.py`, `schema.sql` |
| Checkout | One locked transaction; confirmation page only displays an existing order | `shop.py` |
| Registration | Over-long email rejected; new accounts are always `user` | `auth.py` |
| Two-step login | State in signed session, 6-digit secure code, 5 minutes, 5 attempts | `auth.py`, `schema.sql` |
| Password guessing | 5 failures per user and address (20 per address), then 15 minutes wait | `auth.py` |
| Mailbox | A browser reads only its own addresses | `auth.py` |
| CSRF | Token on every POST form | `security.py`, templates |
| Headers | CSP, nosniff, frame denial, referrer policy, no-store | `security.py` |
| Other | Input length limits, same-site redirect, trusted hosts | several |
| Sessions | 30 minute idle timeout; logout and password change end older cookies | `security.py`, `auth.py`, `account.py` |
| Rate limits | Emailed codes, registration, newsletter, ticket replies, password change | several |
| Weak passwords | Common passwords rejected | `auth.py` |
| CDN files | Subresource Integrity on Bootstrap | `base.html` |

## Added controls (Labs 4-5)

| Control | Behaviour | File |
|---------|-----------|------|
| Authenticator app | TOTP (RFC 6238); a code cannot be reused; replaces the emailed code once enabled | `factors.py` |
| Passkeys | WebAuthn with user verification and a fresh challenge; needs `http://localhost:5000` | `factors.py`, `static/passkey.js` |
| Access hours | Set by an administrator per account or for all customers, with days; off by default; also ends open sessions | `admin.py`, `access.py` |
| Disable, unlock, reset 2FA | Administrator actions on any account (not disabling or limiting your own) | `admin.py` |
| Location | Warning and log entry beyond 50 km of the saved home; never blocks | `access.py` |
| Typing rhythm | Warning in the log after 5 normal sign-ins; never blocks | `access.py`, `static/login.js` |
| Security log | Sign-ins, failures, warnings and administrator actions | `admin/events` |

## Hardening pass

| Issue | Fix | File |
|-------|-----|------|
| A coupon could count twice with parallel requests | Unique index, and redeemed codes are ignored when totals are computed | `extras.sql`, `shop.py` |
| Attempt limits could be overrun by parallel requests | Count and record under one write lock | `security.py`, `auth.py` |
| Cookie carried part of the password hash | Keyed HMAC digest instead | `security.py` |
| Shared Docker address could lock everyone out | Per-address limit 100; per user and address stays 5 | `config.py`, `auth.py` |
| No notice of account changes | Mail on password, second factor and role changes; admin actions logged | `account.py`, `factors.py`, `admin.py` |
| Confirmation links never expired | 24 hours; signing in sends a new one | `auth.py`, `db.py` |
| Container ran as root | Unprivileged user, dropped capabilities, read-only code mounts, pinned packages | `Dockerfile`, `docker-compose.yml`, `requirements.txt` |

## Security Arena (`/admin/arena`, administrators only)
A red team / blue team walk-through of 21 defences. Each scenario runs the real routes on a temporary
copy of the shop and shows the request passing every check until one stops it, with the risk, the fix
and the source lines. "Without the fix" is a simulation only: no weak code exists in the app.
Live mode replays the security log (last 2000 events).

## Limits
- Only direct dependencies are pinned, without hashes.
- The per-address limit cannot tell clients apart behind Docker without a reverse proxy.
- Location and typing timings come from the browser, so they can be faked or left out. They are signals, not proof.
- The authenticator secret is stored unencrypted in the database.
- HTTPS (`Secure` cookie, HSTS): the lab runs on local HTTP.
- The mailbox is a simulation: registering an unused address grants this browser access to it.
