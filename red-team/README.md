# Red Team folder

This folder is where the Red Team puts everything it produces: findings, evidence, exploit scripts and re-test results.

## Rules (read first)
- Attack **only our own SecureShop**, running **on your own computer**. Never other teams' repos, other students' machines, university systems or real websites.
- Attack the frozen **baseline** (tag `baseline-v1`). That is the version that contains the weaknesses.
- Keep your work inside this folder. Do not edit the application code in `secureshop/` (that is the Blue Team's job).

## Folder layout
```
red-team/
  findings/   one Markdown file per finding (copy findings/_TEMPLATE.md)
  evidence/   screenshots and request/response captures (name them after the finding: 01-price-tamper-1.png)
  exploits/   your own scripts and notes for reproducing a finding
  retest/     results of re-testing after Blue merges a fix (retest/_TEMPLATE.md)
```

## Step by step

### 1. Get the project and the baseline running
```powershell
mkdir C:\CET431        # any folder you like
cd C:\CET431
git clone https://github.com/sudosoc/Software_Security_Project.git
cd Software_Security_Project
docker compose -f docker-compose.baseline.yml up --build
```
Open http://127.0.0.1:5001. This is the **baseline** (weak version). Test accounts are in the main README.
Stop it with `Ctrl+C`; reset its data with `docker compose -f docker-compose.baseline.yml down -v`.

### 2. Attack it and write a finding
Use the tools from the labs (Burp Suite, your browser, scripts). For every problem you find, copy the template:
```powershell
copy red-team\findings\_TEMPLATE.md red-team\findings\01-short-name.md
```
Fill it in: what you tried, the exact request, the result, the severity. Put screenshots in `red-team/evidence/`.

### 3. Send it to the team with a pull request
```powershell
git switch main
git pull
git switch -c red/<yourname>-01-short-name
git add red-team
git commit -m "Red: finding 01 - short name"
git push -u origin red/<yourname>-01-short-name
```
Then open GitHub: click **Compare & pull request**, base = `main`, and write one line about the finding.
A teammate reviews it and the leader merges it. After that, run `git switch main` and `git pull`.

### 4. Re-test when Blue fixes it
When a Blue fix for your finding is merged, `git pull`, run the **hardened** app (`docker compose up --build`, http://127.0.0.1:5000),
repeat your attack, and record the result in `red-team/retest/` (copy `retest/_TEMPLATE.md`). The attack should now fail.

## Severity scale
| Level | Meaning |
|-------|---------|
| Critical | Full takeover: admin access, free orders, access to other users' accounts |
| High | Serious abuse of money, data or accounts that needs little effort |
| Medium | Abuse that needs special conditions or gives limited gain |
| Low | Minor weakness or information leak |
