from app.services.payments import reconciliation, record_payments


def test_payments_are_matched_and_shortfall_is_shown(session, store, order):
    order.status, order.tracking_number = "Delivered", "TN1"
    session.commit()
    result = record_payments(session, store.id, "TN1,4800\nXX,100\nTN1,abc\n")
    assert (result["saved"], len(result["problems"])) == (1, 2)
    report = reconciliation(session, store.id)
    assert (report["expected"], report["received"]) == (5000, 4800)
    assert report["open"][0]["order_id"] == order.id


def test_undelivered_order_cannot_be_paid(session, store, order):
    order.tracking_number = "TN2"
    session.commit()
    assert record_payments(session, store.id, "TN2,5000")["saved"] == 0