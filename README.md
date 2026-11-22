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

### The two versions (read this)
`git clone` downloads **everything**, so both versions are on your computer. You choose which one to run:

| Version | What it is | Where it is in Git | Command | Open |
|---------|-----------|--------------------|---------|------|
| **Hardened** (current `main`) | The version the Blue Team improves with every merged fix | branch `main` | `docker compose up --build` | http://127.0.0.1:5000 |
| **Baseline** (weak) | The original version **with the weaknesses**, frozen forever | tag `baseline-v1` (and branch `baseline`) | `docker compose -f docker-compose.baseline.yml up --build` | http://127.0.0.1:5001 |

- At the very start `main` is identical to the baseline, so it is just as weak. After Blue fixes are merged and you run `git pull`, `main` gets stronger. The baseline never changes.
- You can run both at the same time (ports 5000 and 5001) and compare them.
- Stop them separately: `docker compose down` (hardened) and `docker compose -f docker-compose.baseline.yml down` (baseline). Add `-v` to also delete that version's data.
- The baseline is built from the `baseline-v1` tag on GitHub, so the first build needs an internet connection and does not depend on what you have checked out.

| I want to... | Do this |
|--------------|---------|
| Attack the weak version (Red) | Run the **baseline** (port 5001) |
| Develop a fix (Blue) | Run the **hardened** version (port 5000), edit `secureshop/`, save, refresh the browser |
| Check that a fix works (Red re-test) | `git pull`, run the **hardened** version, repeat the attack |
| Compare weak vs fixed | Run both and open 5001 next to 5000 |

**Never edit anything on `baseline`.** All your work starts from `main` on your own branch (see section 4).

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

The same cycle as commands (example for a Blue fix; Red uses `red/<yourname>-<finding>` as the branch name):
```powershell
git switch main                                   # always start from main
git pull                                          # get the latest version
git switch -c fix/coupon-stacking-<yourname>      # your own branch, one topic per branch
# ... edit files, test in the browser ...
git add -A
git commit -m "Fix coupon stacking: allow each code once"
git push -u origin fix/coupon-stacking-<yourname> # sends YOUR branch to GitHub
```
Then open the repository on GitHub, click **Compare & pull request** (base = `main`), describe the change and create it.
A teammate reviews, the leader merges. Afterwards: `git switch main` and `git pull`.
If you try `git push origin main` it is rejected on purpose.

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
