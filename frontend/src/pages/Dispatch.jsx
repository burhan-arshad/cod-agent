
import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { useAuth } from "../auth";
import { Status, useLoad } from "../useLoad";
import { OrderTable, rs } from "../ui";

export default function Dispatch() {
  const { storeId } = useOutletContext();
  const { api } = useAuth();
  const { data, error, reload } = useLoad(`/stores/${storeId}/shipments/problems`);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const failed = useLoad(`/stores/${storeId}/failed-deliveries`);

  const orders = useLoad(`/stores/${storeId}/orders?limit=200`);
  const ready = (orders.data || []).filter((o) => o.status === "Confirmed" || o.status === "Packed");
  const moving = (orders.data || []).filter((o) => o.status === "Dispatched");

  async function dispatch() {
    if (!window.confirm(`Book ${ready.length} order(s) with the courier?`)) return;
    setBusy(true);
    try {
      const r = await api(`/stores/${storeId}/dispatch`, { method: "POST" });
      setMessage(`Booked ${r.booked}, failed ${r.failed}, unknown ${r.unknown}.`);
      await reload();
      await orders.reload();
    } catch (e) {
      setMessage(e.message);
    }
    setBusy(false);
  }

  async function poll() {
    try {
      const r = await api(`/stores/${storeId}/poll`, { method: "POST" });
      setMessage(`${r.changed} parcel(s) changed.`);
      failed.reload();
      orders.reload();
    } catch (e) {
      setMessage(e.message);
    }
  }

  return (
    <>
      <h1>Dispatch</h1>
      <div className="alert alert-warning">Without a PostEx token in Settings this uses a mock courier.</div>
      <button className="btn btn-ink mb-3" disabled={busy || !ready.length} onClick={dispatch}>
        {busy ? "Booking..." : `Dispatch ${ready.length} order(s)`}
      </button>
      <button className="btn btn-line mb-3 ms-2" onClick={poll}>Check courier status</button>
      {message && <p role="status">{message}</p>}
      <h2 className="h5">Ready to dispatch, items total {rs(ready.reduce((a, o) => a + o.total, 0))}</h2>
      <OrderTable rows={ready} empty="Nothing to book. Orders appear here once customers confirm them." />
      <h2 className="h5">With the courier</h2>
      <OrderTable rows={moving} empty="No parcels on the way." />
      <h2 className="h5">Problems</h2>
      {data?.length === 0 && !failed.data?.length && <div className="ticket">No problems.</div>}
      {failed.data?.map((f) => (
        <div className="ticket mb-3" key={f.order_id}>
          <div className="mono"><Link to={`/orders/${f.order_id}`}>Order #{f.order_id}</Link> · delivery failed</div>
          <strong>{f.name}</strong> <a href={`tel:${f.phone}`}>{f.phone}</a>
          <div>Preferred time: {f.preference || "not told yet"}</div>
        </div>
      ))}
      {!data ? <Status error={error} /> : data.map((s) => (
        <div className="ticket mb-3" key={s.order_id}>
          <div className="mono"><Link to={`/orders/${s.order_id}`}>Order #{s.order_id}</Link> · {s.state}</div>
          <div>{s.error}</div>
          {s.state === "unknown" && (
            <button className="btn btn-line mt-2" onClick={async () => { await api(`/orders/${s.order_id}/booking-not-found`, { method: "POST" }); reload(); }}>
              Not on courier portal, allow retry
            </button>
          )}
        </div>
      ))}
    </>
  );
}
