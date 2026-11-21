# Fix NN: <short title>

| Field | Value |
|-------|-------|
| Author | <your name> |
| Date | YYYY-MM-DD |
| Branch / PR | `fix/<topic>-<name>` / link |
| Course topic | e.g. Flawed enforcement of business rules |
| Related finding | `red-team/findings/NN-...md` (or "found during self-test") |

## The weakness
What could an attacker do, and in which feature?

## Root cause
Why was the application vulnerable? (the wrong assumption in the design or code)

## The fix
What you changed and why it closes the hole.

## Where in the code
| File | Function / area | Change |
|------|-----------------|--------|
| `secureshop/....py` | `function_name` | |

## Other features checked
Where else does the same root cause apply? What did you check or fix there?

## How I tested
- [ ] Normal flow still works (describe)
- [ ] The attack from the finding now fails (describe the response)
- [ ] Unexpected input / unexpected order of steps (describe)

## Evidence
Screenshots or outputs (put files in `blue-team/fixes/evidence/` if needed).
