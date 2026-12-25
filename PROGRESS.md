# PROGRESS.md: COD Order Verification Agent

## Project
Shopify/WooCommerce aur WhatsApp ke orders ek jagah, COD confirmation (chat + call), duplicate detection, SaaS. Pehla user: apna footwear store. Target: Pakistan.

## Rules of working
- Har module: concept, quiz, tumhara design, code patch, tum samjhao aur test karo, mock viva.
- Pichla module samjhe baghair agla shuru nahi.
- Har session mein ek chhota piece khud likhna.

## Decisions
- Shopify pehle, WooCommerce baad mein.
- Voice: Phase A manual call queue (SIM), Phase B browser mein AI voice test (FYP), Phase C paid telephony jab clients hon.
- Order delete nahi hota, sirf flag hota hai.

## Module 1: Data model (done)
- Tables: `customers`, `products`, `variants`, `orders`, `order_items`.
- `variants.product_id` foreign key; `order_items.order_id` aur `order_items.variant_id` foreign keys.
- `order_items.unit_price` order ke waqt ki price save karti hai, taake baad mein price badalne se purane orders na badlein.
- `orders.shipping_address` order mein save hoti hai, customer ka address badal sakta hai.
- Order total = `SUM(quantity * unit_price)` us order ki rows par.
- Customer ki pehchan: normalized phone (+92...), sirf `customer_id` nahi.

## Module 1: Duplicate rules (done)
- Orders ke beech: same phone + same variants + 30 min ke andar + same address, to "shak wala duplicate" ka flag. Delete nahi, customer se WhatsApp par poochna.
- Address alag ho to duplicate nahi (2 behnon wali misal).
- Ek order ke andar: `UNIQUE (order_id, variant_id)`, same variant dobara aaye to quantity jama.

## Open questions
- Address normalization ("Gali 5" vs "Street 5").
- Customer ka WhatsApp number aur order ka phone alag ho to kya karein?

## Module 2: status machine done
- Dispatched ke baad Cancelled allowed nahi, sirf Delivered ya Returned.
- Delivered, Cancelled, Returned final statuses hain.
- Order ka status sirf change_status() se badlega, seedha nahi.

## Module 3: Shopify order intake (done)
- Webhook signature check (HMAC) with each store's own secret.
- Idempotent intake: same Shopify order twice is saved once.
- Phone normalized with `phonenumbers` (E.164), same variant lines merged.

## Module 4: Confirmation bot + LLM layer (done)
- Rules first (1/2/3, haan, nahi, cancel), free LLM only for unclear messages.
- LLM output validated (Pydantic), confidence >= 0.8 to change status, safe_reply blocks links.
- Text can never confirm an order that needs a human call.

## Module 4b: General SaaS design (done)
- `stores` table holds per-store settings; every table has `store_id`; tenant isolation.
- Language templates (english, roman_urdu); prompt built from store settings.

## Module 5: Status history, onboarding, call queue (done)
- `status_history` audit trail (actor + reason). Admin API protected by `ADMIN_API_KEY`.
- Call queue + call result (confirmed / cancelled / no_answer).

## Module 6: Listing API + duplicate detection (done)
- `GET /stores`, `GET /stores/{id}/orders` (status filter, search), CORS for the React app.
- Duplicate rule: same customer + same items + same address (digits must match) within the
  store's window (default 30 min). Flagged as Pending with `duplicate_of`, never deleted.
- Cancelled earlier orders and retried webhooks are not flagged.

## Next
- Module 7: order lifecycle API (Packed, Dispatched, Delivered, Returned) + stock handling.
- Module 8: real WhatsApp Cloud API (send + receive).
- Module 9: delivery-day reminders.
- Later: React dashboard (Abdullah), AI voice calls, WooCommerce.