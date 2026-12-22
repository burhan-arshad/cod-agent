"""Module 2: order status machine.

TODO: ALLOWED mapping poori karo aur can_move() likho.
Pehle sochna: Dispatched ke baad cancel par kya karna hai?
"""

ALLOWED: dict[str, list[str]] = {
    "New": ["Confirming", "Cancelled"],
    # TODO: baqi statuses
}


def can_move(current: str, new: str) -> bool:
    raise NotImplementedError
