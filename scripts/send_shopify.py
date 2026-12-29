"""Send a signed fake Shopify order to the local backend (manual testing only).
python -m scripts.send_shopify 1001 [--qty 2] [--house 7] [--variant 999] [--bad]
"""
import argparse
import base64
import hashlib
import hmac
import json

import httpx

p = argparse.ArgumentParser()
p.add_argument("order_id", type=int)
p.add_argument("--qty", type=int, default=1)
p.add_argument("--house", type=int, help="default: order id, so orders are not duplicates")
p.add_argument("--variant", type=int, default=111)
p.add_argument("--bad", action="store_true", help="wrong signature")
p.add_argument("--domain", default="demo.myshopify.com")
p.add_argument("--secret", default="s3cret")
a = p.parse_args()

body = json.dumps({
    "id": a.order_id,
    "phone": "03001234567",
    "shipping_address": {"name": "Ali", "address1": f"House {a.house or a.order_id}", "city": "Lahore"},
    "line_items": [{"variant_id": a.variant, "quantity": a.qty, "price": "2500.00"}],
}).encode()
secret = "wrong" if a.bad else a.secret
signature = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
r = httpx.post(
    "http://localhost:8000/webhooks/shopify/orders", content=body,
    headers={"X-Shopify-Hmac-Sha256": signature, "X-Shopify-Shop-Domain": a.domain},
)
print(r.status_code, r.text)