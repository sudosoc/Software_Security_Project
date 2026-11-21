# How we work (Git + Pull Requests)

Nobody pushes directly to `main` or `baseline`. Every change goes through a **pull request (PR)** that a teammate reviews.

| Ref | What it is | Who changes it |
|-----|-----------|----------------|
| `baseline-v1` (tag) and `baseline` (branch) | The original, intentionally vulnerable version. **Frozen.** | Nobody |
| `main` | The hardened version we submit | Only through merged PRs |
| `fix/<topic>-<name>` | A Blue Team fix | The Blue member |
| `red/<name>-<finding>` | A Red Team report / evidence | The Red member |

## One-time setup (everyone)
```powershell
git clone https://github.com/sudosoc/Software_Security_Project.git
cd Software_Security_Project
git config user.name  "Your Name"
git config user.email "the email of your GitHub account"
docker compose up --build        # http://127.0.0.1:5000
```
Log in with the test accounts from the README. To reset the database: `docker compose down -v`.

## Blue Team: fix one weakness
1. Start from an up-to-date `main`, then make your branch (one topic per branch):
   ```powershell
   git switch main
   git pull
   git switch -c fix/<topic>-<yourname>
   ```
2. Edit the code in `secureshop/` (the running container reloads by itself) and test it in the browser.
3. Commit with a clear message, then push your branch:
   ```powershell
   git add -A
   git commit -m "Fix <topic>: <what you changed and why>"
   git push -u origin fix/<topic>-<yourname>
   ```
4. Open the PR: GitHub shows a **Compare & pull request** button after the push, or run `gh pr create --base main`.
   Write what the weakness was, the root cause, and how you fixed it.
5. A teammate reviews it. The leader merges after approval.
6. After the merge, update your copy:
   ```powershell
   git switch main
   git pull
   ```

## Red Team: report a finding
1. Attack the **baseline** (tag `baseline-v1`), not `main`. It runs on its own port, next to the hardened version:
   ```powershell
   docker compose -f docker-compose.baseline.yml up --build     # http://127.0.0.1:5001
   ```
2. Copy `red-team/findings/_TEMPLATE.md` to `red-team/findings/<NN>-<short-name>.md` and fill it in:
   what you tried, the request used, the result, the severity. Put screenshots in `red-team/evidence/`.
3. Branch `red/<yourname>-<finding>`, commit, push, open a PR to `main` (same steps as above).
4. When Blue merges a fix, re-test it and add the result under `red-team/retest/`.

The full Red guide is in [red-team/README.md](red-team/README.md); the Blue guide is in [blue-team/README.md](blue-team/README.md).

## Rules
- Never force-push (`git push --force`) and never rewrite history on shared branches.
- One topic per branch, small commits, meaningful messages. Every member needs commits.
- Attack only our own SecureShop, locally. Never other teams' repos or any real site.
- Do not copy code from other teams. Cite any library or snippet you use.

## If something goes wrong
- Merge conflict after `git pull`: ask in the group chat, do not delete other people's changes.
- Committed to the wrong branch (before pushing): `git switch -c <right-branch>` keeps the commit, then fix the old branch with the leader.
