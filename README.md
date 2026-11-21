# SecureShop – baseline version (CET431 project)

A small e-commerce site (Flask + SQLite). This is the **baseline** that the team starts from:
it has every required feature and is **not hardened**. Red Team attacks it, Blue Team fixes it.

> Lab use only. Never expose this app to a network you do not control.

## Run it with Docker (recommended)

Needs Docker Desktop running. From the project folder:

```powershell
docker compose up --build
```

Open http://127.0.0.1:5000. The database and the seed data (users, products, coupons) are created automatically
on first start and kept in a Docker volume.

| Task | Command |
|------|---------|
| Stop | `docker compose down` |
| Start again (no rebuild) | `docker compose up` |
| Reset the database to the original seed data | `docker compose down -v` then `docker compose up --build` |
| Logs | `docker compose logs -f` |

Your code changes in `secureshop/` are picked up automatically (the folder is mounted into the container and the
server reloads). If you change `requirements.txt` or the `Dockerfile`, add `--build`.
The port is bound to `127.0.0.1` on purpose: the baseline is weak, do not expose it to your network.

## Run it without Docker (Windows, PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py          # http://127.0.0.1:5000
```

The database is created on first start in `instance/secureshop.db`. To reset it, stop the app and delete `instance`.

## Test accounts

| Role  | Username | Password          | Email                |
|-------|----------|-------------------|----------------------|
| Admin | `admin`  | `Admin#Demo-2026` | admin@secureshop.com |
| User  | `alice`  | `alice-pass-2026` | alice@example.com    |
| User  | `carlos` | `carlos-pass-2026`| carlos@example.com   |

Users start with $100.00 store credit (admin $1,000.00).
Public coupon: `NEWCUST5`. The newsletter form (page footer) emails a second coupon.

## How login works
Password, then a 4-digit code sent by email. There is no real mail server:
all emails go to the **Mailbox** page (`/outbox`) – type the address you own to read its mail.
Registration also sends a confirmation link there.

## Features
Registration + email confirmation, login/logout with email 2FA, product catalogue with search/filter/sort,
cart (add/remove/change quantity), coupons + newsletter, checkout with store credit, order confirmation and history,
account page (profile + own orders), admin panel (users, products, coupons).

## Layout
```
Dockerfile, docker-compose.yml   container setup
run.py                   entry point
secureshop/
  __init__.py            app factory
  auth.py                register, confirm, login, 2FA, mailbox
  shop.py                catalogue, cart, coupons, newsletter, checkout
  account.py             account page, order detail
  admin.py               admin panel
  db.py, schema.sql      database + seed data
  mail.py                simulated email
  templates/, static/
```

## Team workflow
Full step-by-step guide (branches, commits, pull requests, Red/Blue folders): see **[CONTRIBUTING.md](CONTRIBUTING.md)**.
Summary:
1. Leader creates the repo and pushes this baseline to `main`, then tags it: `git tag baseline-v1`.
2. Red Team: attack the baseline, write findings (what was tried, request used, result, severity).
   Keep exploit scripts and reports in `red-team/` (own commits).
3. Blue Team: one branch per fix, e.g. `fix/<topic>-<name>`. One topic per branch, with a clear commit message.
   Open a pull request to `main`; another member reviews and merges.
4. After each merge Red Team re-tests that finding and records the result (evidence).
