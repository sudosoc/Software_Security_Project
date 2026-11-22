# Finding 01: Client-controlled item price accepted at checkout

| Field | Value |
|-------|-------|
| Reporter | Ammar Yasser |
| Date | 2026-11-22 |
| Target | baseline (tag `baseline-v1`) |
| Feature / page | Cart, `/cart/add` |
| Course topic | Excessive trust in client-side controls (Lab 1) |
| Severity | Critical |

## Summary
The add-to-cart request carries the item price, and the server stores and charges that value. Any logged-in user can buy any product at any price (e.g. one cent), or use a negative price to increase their own store credit.

## What I tried
1. Logged in as `alice` (balance $100.00) and opened a product.
2. Intercepted `POST /cart/add` in Burp; the body already contained a `price` field sent by the page.
3. Changed `price` to `1` and forwarded the request.
4. Opened the cart: the item now showed $0.01.
5. Completed checkout and confirmed the order.

## Request used
```http
POST /cart/add HTTP/1.1
Host: 127.0.0.1:5001
Content-Type: application/x-www-form-urlencoded
Cookie: session=...

productId=6&quantity=1&price=1
```

## Result
The server accepted the request (302) and stored `unit_price = 1`. A Coffee mug priced at $12.99 was bought for $0.01 each; order #1 was confirmed with **Total paid $0.02**, and `alice`'s credit dropped only from $100.00 to **$99.98**. So the tampered price is really charged, not just displayed.
Evidence: `red-team/evidence/01-price-tamper-1-request-original.png` … `-5-order.png`.

## Root cause (your guess)
In `secureshop/shop.py`, `cart_add()` (line 99) reads the price from the request:
`price = _int(request.form.get("price"), product["price"])` and inserts it into `cart_items.unit_price`. The browser is trusted to supply the price.

## Suggested fix
Never read `price` from the request. Always use the database value: `price = product["price"]`, and recompute all totals server-side at checkout. Also reject non-positive quantities.

## Status
- [x] Reported
- [ ] Fixed by Blue (PR link: )
- [ ] Re-tested (see `red-team/retest/`)
