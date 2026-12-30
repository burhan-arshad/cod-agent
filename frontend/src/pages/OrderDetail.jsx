import { useState } from "react";
import { useParams } from "react-router-dom";
import { Items, Status, useLoad } from "../useLoad";

export default function OrderDetail() {
  const { id } = useParams();
  const order = useLoad(`/orders/${id}`);
  const history = useLoad(`/orders/${id}/history`);
  const risk = useLoad(`/orders/${id}/risk`);
  const [tracking, setTracking] = useState("");
  const [date, setDate] = useState("");
  const o = order.data;
  if (!o) return <Status error={order.error} />;

  async function move(status) {
    const extra = status === "Dispatched" ? { tracking_number: tracking || null, expected_delivery_date: date || null } : {};
    await order.run(`/orders/${id}/status`, { status, actor: "seller", ...extra });
    history.reload();
  }

  return (
    <>
      <h1>Order #{o.id} <span className="stamp fs-6">{o.status}</span></h1>
      {risk.data && (
        <div className={`alert alert-${{ high: "danger", medium: "warning", low: "success" }[risk.data.level]}`}>
          Return risk: {risk.data.level} ({risk.data.score}/100). {risk.data.reasons.join(", ")}
        </div>
      )}
      <div className="ticket mb-3">
        <strong>{o.customer_name}</strong> {o.phone}
        <div>{o.shipping_address}{o.city && ` (${o.city})`}</div>
        <hr />
        <Items items={o.items} />
        {o.delivery_preference && <div>Preferred time: {o.delivery_preference}</div>}
        <div className="fw-bold">Total: {o.total}</div>
        {o.duplicate_of && <div>Possible duplicate of order #{o.duplicate_of}</div>}
        {o.customer_note && <div>Note: {o.customer_note}</div>}
        {o.tracking_number && <div>Tracking: {o.tracking_number}</div>}

      </div>
      {order.error && <div className="alert alert-danger">{order.error}</div>}
      <div className="d-flex flex-wrap gap-2 mb-2">
        <input className="form-control w-auto" placeholder="Tracking number" value={tracking} onChange={(e) => setTracking(e.target.value)} />
        <input className="form-control w-auto" type="date" aria-label="Expected delivery date" value={date} onChange={(e) => setDate(e.target.value)} />
      </div>
      <div className="d-flex flex-wrap gap-2 mb-4">
        {["Packed", "Dispatched", "Delivered", "Returned", "Cancelled"].map((s) => (
          <button key={s} className="btn btn-line" onClick={() => move(s)}>{s}</button>
        ))}
        <button className="btn btn-ink" onClick={() => order.run(`/orders/${id}/send-confirmation`)}>Send confirmation</button>
      </div>
      <h2 className="h5">History</h2>
      {history.data?.map((h, n) => (
        <div key={n} className="mb-1">
          <span className="mono">{new Date(h.at + "Z").toLocaleString()}</span> {h.from} → <strong>{h.to}</strong> by {h.actor} {h.reason}
        </div>
      ))}
    </>
  );
}