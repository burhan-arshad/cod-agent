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

## Module 7: Order lifecycle + stock (done)
- `POST /orders/{id}/status` for Packed, Dispatched (tracking number), Delivered, Returned, Cancelled.
- Stock is taken when an order becomes Confirmed, given back on Cancelled or Returned.
  `stock_reserved` flag makes sure it is never taken or returned twice.
- Check all items first, then take: an order never reserves half its items.
- Not enough stock: customer text confirm goes to a human, call confirm returns 409.
- All of it lives inside `transition()`, so every path (bot, call, seller) keeps stock correct.
- `GET /stores/{id}/products` and `POST /variants/{id}/stock` for stock counts.
- Known limit: two confirmations at the same instant on SQLite; PostgreSQL row locks later.


## Module 8: WhatsApp Cloud API (done)
- `GET /webhooks/whatsapp` (verify token handshake) and `POST /webhooks/whatsapp`
  (Meta signature X-Hub-Signature-256 with the app secret, always 200 after a valid signature).
- Inbound parsing: text, button, interactive; statuses ignored; other types get the help text.
- Dedupe by Meta message id (`processed_messages`), because Meta retries.
- Store found by `metadata.phone_number_id`; each store has its own number, token and template.
- `WhatsAppMessenger` (send_text, send_template). Business-initiated first message must be an
  approved template; replies inside the 24h window are plain text.
- New clean Shopify order starts the confirmation automatically; duplicates stay with a human.
  If WhatsApp fails the order stays New (never lost). `POST /orders/{id}/send-confirmation` resends.
- Known limits: webhook runs synchronously, token not encrypted yet, one Meta app assumed.

## Module 9: Delivery-day reminders (done)
- Seller gives `expected_delivery_date` when dispatching (not in the past, store's timezone).
- Store settings: `timezone_name`, `reminder_template`, `reminder_hour`
  (`POST /stores/{id}/reminders`).
- `run_reminders`: only Dispatched orders, only on the delivery day (store-local date), after the
  reminder hour, once per order. Claim first (atomic UPDATE), release the claim if sending fails.
- Background loop in the app (`REMINDER_INTERVAL_MINUTES`, default 15, 0 = off) and
  `POST /reminders/run` for cron/manual runs. Business-initiated, so it uses a template.
- Known limits: date given by the seller (no courier API yet), no endpoint to change the date,
  loop sleeps when the host sleeps, missed day = no reminder.

## Module 10: WhatsApp orders via an agent (done)
- Orders are placed on Shopify (webhook) or collected by a WhatsApp agent (AI or human) that imports them.
- `create_order()` is the single place that creates an order; Shopify and the agent only map their data.
- Agent routes: `GET /agent/catalog`, `POST /agent/orders/import`, key in header `X-Agent-Key`.
- Per-store agent key (`POST /stores/{id}/agent-key`): random, shown once, only its SHA-256 hash is stored;
  a new key replaces the old one. The agent key cannot open admin routes and the admin key cannot open
  agent routes. The store comes from the key, so one store can never touch another.
- Prices always come from the catalog (`variants.price`), never from the agent.
- Idempotent by `external_id`. Imported orders get duplicate check, confirmation, stock and
  reminders exactly like Shopify orders.
- Format and the agent prompt: `docs/WHATSAPP_AGENT_FORMAT.md`.
- Known limits: no rate limit, leaked key can create fake orders until replaced, no edit after import.

## Module 11: Security hardening (done)
- Store secrets (Shopify webhook secret, WhatsApp token) are encrypted in the database with Fernet
  via the `EncryptedString` column type. The master key is only in `SECRETS_ENCRYPTION_KEY` (.env).
  Several keys (new,old) allow rotation; `python -m scripts.encrypt_existing` migrates old plaintext
  rows and re-encrypts after a rotation. The app refuses to start without the key.
- Rate limit on wrong admin/agent keys (default 5 in 15 min, then 429 + Retry-After, even for the
  right key). X-Forwarded-For is trusted only when TRUST_PROXY_HEADERS=1.
- `scripts/check_secrets.py` (also as a pre-commit hook) finds API keys, tokens and .env/.db files.
- Known limits: limiter is in memory (per process), key and database on one server, one shared admin key.


## Fixes before frontend (done)
- Duplicate column lines had overridden EncryptedString: secrets were saved as plaintext. Removed.
- Rules confirm/cancel only unambiguous messages; questions and "cancel nahi" go to the LLM.
- A reply goes to the Confirming order before a Pending duplicate.
- Shopify line without variant_id is rejected.

## Frontend support endpoints (done)
- GET/PUT /stores/{id} (no secrets returned), GET /orders/{id}.
- CORS: PUT, X-Agent-Key, exposes Retry-After.
- DEV_FAKE_WHATSAPP=1 (dev only; app refuses to start otherwise).

## Frontend part 1 (done)
- React + Vite + Router + Bootstrap: login, store list, create and edit store.
- Admin key in sessionStorage; 401 and 429 shown clearly.

## Frontend complete (done)
- Pages: overview, orders, order detail, call queue, catalog, stores, settings, test lab.
- CORS allows the signature headers used by the test lab.

## Next
- Module 12: analytics (confirm and return rate, by source and by day).
- Then: risk score, the final recap file with a quiz test.
- Later: React dashboard (Abdullah), AI voice calls, WooCommerce, courier APIs.
