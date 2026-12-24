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

## Next: Module 2, Order status machine
`New → Confirming → Confirmed → Packed → Dispatched → Delivered`, plus `Pending`, `Cancelled`, `Returned`.
Sawal baqi: `Dispatched` ke baad customer cancel kahe to system kya kare, aur kyun?


## Module 1: done (tables + tests)
## Module 2: status machine done
- Dispatched ke baad Cancelled allowed nahi, sirf Delivered ya Returned.
- Delivered, Cancelled, Returned final statuses hain.
- Order ka status sirf change_status() se badlega, seedha nahi.