# SecureShop (CET431 Software Security project)

A small e-commerce website (Flask + SQLite) that runs in Docker.

The repository starts from a **baseline** version that has every required feature but is **deliberately not hardened**.
The **Red Team** attacks the baseline and writes reports. The **Blue Team** fixes the weaknesses.
The result is the hardened SecureShop we submit.

> Lab use only. Run it on your own computer. Never expose it to a network and never attack anything except our own SecureShop.

## What you need
- [Git](https://git-scm.com/downloads)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (must be running)
- A GitHub account that the team leader has invited to this repository

## 1. Download the project (everyone, once)
Open PowerShell and run these commands one by one:
```powershell
mkdir C:\CET431
cd C:\CET431
git clone https://github.com/sudosoc/Software_Security_Project.git
cd Software_Security_Project
git config user.name  "Your Name"
git config user.email "the email of your GitHub account"
```
You now have the project in `C:\CET431\Software_Security_Project`. Always run the next commands from inside that folder.
(You can use another folder than `C:\CET431`.)

## 2. Run it
```powershell
docker compose up --build
```
Wait until the log says the server is listening, then open **http://127.0.0.1:5000**.
The database and the sample data (users, products, coupons) are created automatically on first start.

| Task | Command |
|------|---------|
| Stop | `Ctrl+C`, or `docker compose down` |
| Start again | `docker compose up` |
| Reset the data to the original sample data | `docker compose down -v` then `docker compose up --build` |
| Show logs | `docker compose logs -f` |

Changes you make in `secureshop/` are picked up automatically; no rebuild is needed.
If you change `requirements.txt` or the `Dockerfile`, add `--build`.

**Which version am I running?** `docker compose up` runs whatever is checked out (normally `main`).
To run the frozen **baseline** (the weak version) at **http://127.0.0.1:5001**, use:
```powershell
docker compose -f docker-compose.baseline.yml up --build
```
Both can run at the same time (ports 5000 and 5001).

## 3. Test accounts
| Role  | Username | Password          | Email                |
|-------|----------|-------------------|----------------------|
| Admin | `admin`  | `Admin#Demo-2026` | admin@secureshop.com |
| User  | `alice`  | `alice-pass-2026` | alice@example.com    |
| User  | `carlos` | `carlos-pass-2026`| carlos@example.com   |

Users start with $100.00 store credit (admin $1,000.00). Public coupon: `NEWCUST5`.
The newsletter form in the page footer emails a second coupon.

**How login works:** password first, then a 4-digit code sent by email. There is no real mail server:
open the **Mailbox** page (`/outbox`), type the email address you own, and read the code there.
Registration also sends its confirmation link to that mailbox.

## 4. The work cycle (how a change gets into the project)
Nobody pushes directly to `main`. Every change travels in a **pull request** (PR):

```
 your computer                         GitHub
 -------------                         ------
 git switch -c <your-branch>   ->      (new branch)
 edit files, test
 git add / git commit
 git push                      ->      your branch appears
                                       open a Pull Request  ->  teammate reviews  ->  leader merges into main
 git switch main
 git pull                      <-      everyone gets the new main
```

Full commands, with examples, are in your team's guide:
- **Blue Team:** [blue-team/README.md](blue-team/README.md)
- **Red Team:** [red-team/README.md](red-team/README.md)
- General rules and troubleshooting: [CONTRIBUTING.md](CONTRIBUTING.md)

## 5. What is in this repository
| Name | What it is | Can I change it? |
|------|-----------|------------------|
| `main` (branch) | The current version of SecureShop. Starts as the baseline, gets better with every merged Blue fix. | Only through a merged pull request |
| `baseline` (branch) and `baseline-v1` (tag) | The original weak version, **frozen**. Used by Red to attack and for the demo. | No one |
| `fix/...` branches | One Blue fix each | The author |
| `red/...` branches | One Red finding or report each | The author |

Folders:
```
secureshop/             the application (Blue edits this)
  auth.py               register, confirm, login, 2FA, mailbox
  shop.py               catalogue, cart, coupons, newsletter, checkout
  account.py            account page, order detail
  admin.py              admin panel
  db.py, schema.sql     database and sample data
  templates/, static/
red-team/               findings, evidence, exploit scripts, re-tests (Red edits this)
blue-team/              fix notes (Blue edits this)
Dockerfile, docker-compose.yml, docker-compose.baseline.yml, run.py
CONTRIBUTING.md         rules and troubleshooting
```

## Features
Registration with email confirmation, login/logout with email 2FA, product catalogue with search/filter/sort,
cart (add/remove/change quantity), coupons and newsletter, checkout with store credit, order confirmation and history,
account page (profile and own orders), admin panel (users, products, coupons).

## Run without Docker (optional, Windows)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py          # http://127.0.0.1:5000
```
The database is created in `instance/secureshop.db`. To reset it, stop the app and delete the `instance` folder.

## Troubleshooting
| Problem | What to do |
|---------|------------|
| `docker: command not found` or "cannot connect to the Docker daemon" | Start Docker Desktop and wait until it says it is running |
| Port 5000 already in use | Stop the other program, or stop the old container with `docker compose down` |
| The data looks broken or old | `docker compose down -v` then `docker compose up --build` |
| `git push` is rejected for `main` | Expected. Push your own branch and open a pull request |
| Merge conflict after `git pull` | Do not delete other people's changes. Ask in the group chat |
