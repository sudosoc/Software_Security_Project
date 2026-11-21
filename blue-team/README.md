# Blue Team folder

This folder is where the Blue Team documents its work. The actual fixes go in the application code (`secureshop/`);
here you write **what you fixed and why**, so the reports and the Security Coverage Matrix can be built from it.

## Folder layout
```
blue-team/
  fixes/   one Markdown file per fix (copy fixes/_TEMPLATE.md)
```

## Step by step

### 1. Get the project and run it
```powershell
mkdir C:\CET431        # any folder you like
cd C:\CET431
git clone https://github.com/sudosoc/Software_Security_Project.git
cd Software_Security_Project
docker compose up --build
```
Open http://127.0.0.1:5000. Your code changes in `secureshop/` appear after you save (the app reloads itself).
Test accounts are in the main README. Reset the data with `docker compose down -v`.

### 2. Pick one weakness and fix it
Take one finding from `red-team/findings/` (or one topic from the course). **One weakness per branch.**
```powershell
git switch main
git pull
git switch -c fix/<topic>-<yourname>
```
Example: `fix/coupon-stacking-sara`.
Change the code in `secureshop/`, then test the normal flow and the attack in the browser.

### 3. Document the fix
```powershell
copy blue-team\fixes\_TEMPLATE.md blue-team\fixes\01-short-name.md
```
Fill it in: the weakness, the root cause, what you changed (files), and how you tested it.

### 4. Commit, push and open a pull request
```powershell
git add -A
git commit -m "Fix <topic>: what you changed and why"
git push -u origin fix/<topic>-<yourname>
```
On GitHub click **Compare & pull request**, base = `main`. Describe the weakness and the fix. A teammate reviews it
(someone other than you), and the leader merges it. Then update your copy:
```powershell
git switch main
git pull
```

### 5. Red re-tests
The Red Team repeats the attack on the fixed `main` and records the result in `red-team/retest/`.
If the attack still works, reopen your fix on a new branch.

## Good habits
- Defend on the **server**. Hiding a button or checking only in the browser is not a defense.
- Fix the root cause and apply it to every feature where it matters (not only the page that was attacked).
- Test with unexpected input and unexpected order of steps, not only the normal path.
- Small commits with clear messages. Every member needs commits in the history.
