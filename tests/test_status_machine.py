import pytest

from app.services.status_machine import InvalidTransition, can_move, change_status


class FakeOrder:
    def __init__(self, status):
        self.status = status


def test_normal_flow():
    order = FakeOrder("New")
    for step in ["Confirming", "Confirmed", "Packed", "Dispatched", "Delivered"]:
        change_status(order, step)
    assert order.status == "Delivered"


def test_cannot_skip_steps():
    assert not can_move("New", "Delivered")


def test_cannot_cancel_after_dispatch():
    assert not can_move("Dispatched", "Cancelled")


def test_dispatched_can_be_returned():
    assert can_move("Dispatched", "Returned")


def test_final_statuses_are_final():
    for status in ["Delivered", "Cancelled", "Returned"]:
        assert not can_move(status, "New")


def test_invalid_change_raises():
    with pytest.raises(InvalidTransition):
        change_status(FakeOrder("Dispatched"), "Cancelled")