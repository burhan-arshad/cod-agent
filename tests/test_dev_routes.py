from app.routes.dev import Incoming, incoming


def test_dev_incoming_confirms_order(session, store, order):
    order.status = "Confirming"
    session.commit()
    result = incoming(Incoming(store_id=store.id, phone="03001234567", text="1"), session)
    assert result == {"order_status": "Confirmed"}