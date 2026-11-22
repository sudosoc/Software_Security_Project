# Finding 02: Payment step bypassed via order-confirmation URL

| Field | Value |
|-------|-------|
| Reporter | Ammar Yasser |
| Date | 2026-11-22 |
| Target | baseline (tag `baseline-v1`) |
| Feature / page | Checkout, `/cart/order-confirmation` |
| Course topic | Insufficient workflow validation (Lab 2.3) |
| Severity | Critical |

## Summary
Requesting the order-confirmation URL directly creates a paid order from the cart without checking or deducting store credit. Any logged-in user gets goods for free.

## What I tried
1. Logged in as `alice` (balance $99.98).
2. Added the `Lightweight l33t leather jacket` ($1,337.00) to the cart — far above the balance, so a normal checkout would be refused.
3. Instead of paying, navigated straight to `/cart/order-confirmation?order-confirmation=true`.
4. Checked the order page and the account balance.

## Request used
```http
GET /cart/order-confirmation?order-confirmation=true HTTP/1.1
Host: 127.0.0.1:5001
Cookie: session=...
```

## Result
Order #2 was created with **status: paid** for the $1,337.00 jacket, while `alice`'s balance stayed at **$99.98** — nothing was charged. The jacket was obtained for free.
Evidence: `red-team/evidence/02-payment-bypass-1-cart.png`, `-2-order.png`.

## Root cause (your guess)
In `secureshop/shop.py`, `order_confirmation()` (lines 215–230) creates the order whenever the query parameter `order-confirmation=true` is present:
`_create_order(db, uid, lines, cart_totals(...)["total"])`. It never verifies credit and never deducts it — that logic lives only in the separate `checkout` handler, which can simply be skipped. The workflow is enforced by a client-controlled URL parameter.

## Suggested fix
The confirmation page must only display an already-completed order, never create one. Order creation, the credit check and the credit deduction must all happen in a single server-side transaction triggered by the checkout POST only.

## Status
- [x] Reported
- [ ] Fixed by Blue (PR link: )
- [ ] Re-tested (see `red-team/retest/`)
