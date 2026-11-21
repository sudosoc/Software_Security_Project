# Finding NN: <short title>

| Field | Value |
|-------|-------|
| Reporter | <your name> |
| Date | YYYY-MM-DD |
| Target | baseline (tag `baseline-v1`) |
| Feature / page | e.g. Cart, `/cart/add` |
| Course topic | e.g. Excessive trust in client-side controls |
| Severity | Critical / High / Medium / Low |

## Summary
One or two sentences: what is wrong and what an attacker gains.

## What I tried
Step-by-step, so a teammate can repeat it.
1.
2.
3.

## Request used
```http
POST /example HTTP/1.1
Host: 127.0.0.1:5001
Cookie: ...

param=value
```

## Result
What the server answered and what changed (screenshots in `red-team/evidence/NN-...`).

## Root cause (your guess)
Why does the application allow this?

## Suggested fix
What the Blue Team should change.

## Status
- [ ] Reported
- [ ] Fixed by Blue (PR link: )
- [ ] Re-tested (see `red-team/retest/`)
