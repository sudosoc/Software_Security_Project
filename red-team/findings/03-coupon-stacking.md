# Penetration Test Finding — RT-COUPON-03

| Field | Value |
|---|---|
| **Finding ID** | RT-COUPON-03 |
| **Title** | Coupon stacking: same code accepted multiple times through alternation |
| **Severity** | Medium |
| **Affected component** | `POST /cart/coupon` — `secureshop/shop.py`, function `apply_coupon()` |
| **Vulnerability class** | Business Logic / Insufficient Coupon Validation (OWASP A04) |
| **STRIDE** | Tampering |
| **CWE** | CWE-840: Business Logic Errors |
| **Course mapping** | Lab 1 — Excessive trust in client-side controls / coupon logic · BL-02 |
| **Status** | Confirmed / Exploited |
| **Tester** | Seif Alsayed (Red Team) |
| **Date** | 22 / 11 / 2026 |

---

## 1. Summary

The coupon application endpoint only checks whether the submitted code equals the **last** code applied, rather than checking whether it has been used at any previous point in the session. By alternating between two valid coupon codes (`NEWCUST5` and `SIGNUP30`), both codes can be re-applied indefinitely, stacking the discount far beyond the intended limit. The attack was confirmed end-to-end: a Sticker pack priced at $4.99 accumulated a **40% discount** (down to $3.00) through three coupon applications, with the same code appearing twice in the applied list.

---

## 2. Description

The application tracks coupons as a simple list and only compares the incoming code against the most recently applied entry. The intended behaviour is that each code can be used once; the actual behaviour allows any code to be re-applied as long as a different code is applied in between. Additionally, the `SIGNUP30` coupon can be obtained without a real subscription — the newsletter form in the page footer emails it to any address supplied, and that address's mailbox is publicly readable at `/outbox` without authentication, allowing an attacker to collect both codes before logging in.

---

## 3. Proof of Concept

**Environment:** SecureShop baseline, local instance (`127.0.0.1:5000`).  
**Account:** `alice` / `alice-pass-2026` ($80.01 store credit).  
**Tool:** Browser only (no proxy required).

**Steps:**

1. While not logged in, submit `attacker@example.com` to the newsletter form in the page footer.  
   → Flash message: *"Thanks for subscribing! Your coupon is in your mailbox."*  
   *(Demonstrates that the coupon is available to anyone who provides any email address.)*

2. Navigate to `http://127.0.0.1:5000/outbox` and enter `attacker@example.com`.  
   → Email visible: *"Thanks for subscribing! Use coupon SIGNUP30 for 30% off."*  
   *(No login required — the mailbox is publicly readable.)*

3. Log in as `alice`. Add **Sticker pack** ($4.99) to cart.  
   → Cart shows: Subtotal $4.99, Discount (0%), Total **$4.99**.  

4. Apply coupon `NEWCUST5`.  
   → Cart shows: Applied: NEWCUST5 · Discount (5%) −$0.24 · Total **$4.75**  

5. Apply coupon `SIGNUP30`.  
   → Cart shows: Applied: NEWCUST5, SIGNUP30 · Discount (35%) −$1.74 · Total **$3.25**  

6. Apply coupon `NEWCUST5` **a second time**.  
   → Cart shows: Applied: **NEWCUST5, SIGNUP30, NEWCUST5** · Discount (40%) −$1.99 · Total **$3.00**  
   *(The same code appears twice. The re-application was accepted without any error.)*

**Figure 1** — Newsletter subscription confirmation ("Thanks for subscribing! Your coupon is in your mailbox.")  
**Figure 2** — Public mailbox at `/outbox` showing SIGNUP30 without authentication.  
**Figure 3** — alice's 2FA code visible at `/outbox?to=alice@example.com` without authentication.  
**Figure 4** — Cart with Sticker pack at full price ($4.99, Discount 0%).  
**Figure 5** — After NEWCUST5: Discount 5%, Total $4.75.  
**Figure 6** — After SIGNUP30: Discount 35%, Total $3.25.  
**Figure 7** — After NEWCUST5 again: **Applied: NEWCUST5, SIGNUP30, NEWCUST5** · Discount 40% · Total $3.00.

*(Screenshots in `red-team/evidence/` — to be added)*

---

## 4. Request Used

```
POST /cart/coupon HTTP/1.1
Host: 127.0.0.1:5000
Content-Type: application/x-www-form-urlencoded
Cookie: session=<alice session>

code=NEWCUST5
```

The same request is sent three times (once with NEWCUST5, once with SIGNUP30, once with NEWCUST5 again). The server accepts all three without error.

---

## 5. Impact

An attacker who obtains two valid coupon codes can apply them in alternation an unlimited number of times, stacking the discount toward 100%. In the demonstrated case, three applications produced a 40% discount. With more iterations the total approaches zero. This represents a direct financial loss on every product in the catalogue, exploitable by any authenticated user with two coupon codes. The coupon SIGNUP30 is obtainable by anyone who submits any email address to the newsletter form, making the attack fully self-contained.

**Severity justification (Medium):** The attack is reliable and requires no special tools, but it does not make products free in a single step — it requires multiple requests and the discount accumulates gradually.

---

## 6. Root Cause

In `secureshop/shop.py`, function `apply_coupon()`, the duplicate check only compares the new code against the last applied entry:

```python
# Only rejects if the new code equals the last one used — full history is ignored
if cart.get("last_coupon") == code:
    flash("Coupon already applied.", "warning")
    return redirect(url_for("shop.cart"))
# Updates last_coupon but does not record the full set of used codes
```

The list of applied coupons is accumulated without deduplication, and `last_coupon` is overwritten with each application, so alternating codes bypass the check entirely.

---

## 7. Remediation

Track all applied coupon codes in a set and reject any code that already appears in that set:

```python
# In apply_coupon(): maintain a set of all used codes, not just the last one
used = set(cart.get("used_coupons", []))
if code in used:
    flash("Coupon already applied.", "warning")
    return redirect(url_for("shop.cart"))
used.add(code)
cart["used_coupons"] = list(used)
```

Additional hardening: add a server-side cap on the total discount percentage (e.g. max 30%), and require authentication before the mailbox can be read.

---

## 8. Retest

After remediation, apply `NEWCUST5`, then `SIGNUP30`, then `NEWCUST5` again.

**Expected result:** The third application is rejected with *"Coupon already applied."*, the discount stays at 35%, and the applied list does not contain `NEWCUST5` twice.

*(Attach post-fix screenshot here once the Blue Team ships the fix.)*
