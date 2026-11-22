# Fix 01: Price comes from the browser (W1)

| Field | Value |
|-------|-------|
| Author | Zoher Mohamed |
| Date | 2026-11-22 |
| Branch / PR | `fix/price-trust-zoher` / <PR link> |
| Course topic | Excessive trust in client-side controls (Lab 1) |
| Related finding | found during self-test (Blue Team guide, W1) |

## The weakness
The "Add to cart" form on the product page contained a hidden `price` field. `cart_add` read that value from the request, stored it in `cart_items.unit_price`, and `cart_lines` used the stored value to compute the cart total, the order total and the order history. A shopper could change the hidden field in the browser (or send their own request) and pay any price they chose.

## Root cause
The server trusted data that only the client controls. Prices, totals and discounts must always be calculated from the server's own data (the `products` table), never taken from the request.

## The fix
- `cart_add` no longer reads `price` from the request. It always uses `product["price"]` from the database.
- `cart_lines` now reads the price directly from `products` (`p.price AS unit_price`) with a JOIN on every call, so the cart, the coupon calculation, the checkout and the order all use the current catalog price, whatever is stored in `cart_items`.
- `cart_lines` also filters `p.active = 1`, so a product that was deactivated by an admin disappears from the cart and cannot be bought.
- The hidden `price` input was removed from `product.html`.

## Where in the code
| File | Function / area | Change |
|------|-----------------|--------|
| `secureshop/shop.py` | `cart_add` | `price = product["price"]` instead of reading `request.form["price"]` |
| `secureshop/shop.py` | `cart_lines` | `JOIN products` and use `p.price AS unit_price`; added `p.active = 1` |
| `secureshop/templates/product.html` | add-to-cart form | Deleted `<input type="hidden" name="price" ...>` |

## Other features checked
- Cart totals, the coupon discount, the checkout and the order creation (`_create_order`) all use `cart_lines`, so they now share the same server-side price.
- Order history shows the prices saved in `order_items` at the time of checkout, which now come from the catalog.
- Still to check: that no other form carries a money value (cart, checkout, admin product form).

## How I tested
- [x] Normal flow still works: add a product to the cart, the price in the cart equals the catalog price, checkout works.
- [ ] The attack from the finding now fails: changing the hidden `price` field in DevTools (or sending a different `price` in the request) still gives the catalog price in the cart and in the order. (Compared with the baseline on port 5001, where the changed price is accepted.)
- [ ] Unexpected input / order of steps: an admin changing a product's price updates it in carts that already contain the product; a deactivated product is not purchasable.

## Evidence
Screenshots or outputs (put files in `blue-team/fixes/evidence/` if needed).
