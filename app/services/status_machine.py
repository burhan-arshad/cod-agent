"""Order status machine: which status can move to which."""


class InvalidTransition(Exception):
    pass


ALLOWED: dict[str, list[str]] = {
    "New": ["Confirming", "Pending", "Cancelled"],
    "Confirming": ["Confirmed", "Pending", "Cancelled"],
    "Pending": ["Confirming", "Cancelled"],
    "Confirmed": ["Packed", "Cancelled"],
    "Packed": ["Dispatched", "Cancelled"],
    "Dispatched": ["Delivered", "Returned"],
    "Delivered": [],
    "Cancelled": [],
    "Returned": [],
}


def can_move(current: str, new: str) -> bool:
    return new in ALLOWED.get(current, [])


def change_status(order, new: str) -> None:
    if not can_move(order.status, new):
        raise InvalidTransition(f"Cannot move order from {order.status} to {new}")
    order.status = new