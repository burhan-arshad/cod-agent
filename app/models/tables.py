"""Module 1: yahan tum apne 5 tables likhoge.

TODO (khud likho, pehle PROGRESS.md ka design dobara parho):
- Customer: id, name, phone (normalized +92...)
- Product: id, name
- Variant: id, product_id (FK), size, colour, stock
- Order: id, customer_id (FK), status, source, shipping_address, created_at
- OrderItem: id, order_id (FK), variant_id (FK), quantity, unit_price
  -> UNIQUE (order_id, variant_id)

Rule: unit_price order ke waqt ki price hai, variants se live mat uthana.
"""
from app.db import Base  # noqa: F401
