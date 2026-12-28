import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Status, useLoad } from "../useLoad";

const STATUSES = ["New", "Confirming", "Pending", "Confirmed", "Packed", "Dispatched", "Delivered", "Cancelled", "Returned"];

export default function Orders() {
  const { storeId } = useOutletContext();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const params = new URLSearchParams({ ...(status && { status }), ...(q && { q }) });
  const { data, error } = useLoad(`/stores/${storeId}/orders?${params}`);

  return (
    <>
      <h1>Orders</h1>
      <div className="d-flex gap-2 mb-3">
        <input className="form-control" placeholder="Search name or phone" maxLength={50} value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="form-select w-auto" aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>
      {!data ? <Status error={error} /> : data.length === 0 ? <div className="ticket">No orders found.</div> : data.map((o) => (
        <Link className="ticket mb-3 d-flex justify-content-between gap-2" key={o.order_id} to={`/orders/${o.order_id}`}>
          <div>
            <div className="mono">Order #{o.order_id} · {o.source}{o.needs_attention && " · needs attention"}</div>
            <strong>{o.customer_name}</strong> {o.phone}
          </div>
          <div className="text-end"><span className="stamp">{o.status}</span><div className="mt-2">{o.total}</div></div>
        </Link>
      ))}
    </>
  );
}