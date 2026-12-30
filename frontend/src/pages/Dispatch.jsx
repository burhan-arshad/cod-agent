import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { useAuth } from "../auth";
import { Status, useLoad } from "../useLoad";

export default function Dispatch() {
  const { storeId } = useOutletContext();
  const { api } = useAuth();
  const { data, error, reload } = useLoad(`/stores/${storeId}/shipments/problems`);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const failed = useLoad(`/stores/${storeId}/failed-deliveries`);

  async function dispatch() {
    setBusy(true);
    try {
      const r = await api(`/stores/${storeId}/dispatch`, { method: "POST" });
      setMessage(`Booked ${r.booked}, failed ${r.failed}, unknown ${r.unknown}.`);
      await reload();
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
    } catch (e) {
      setMessage(e.message);
    }
  }

  return (
    <>
      <h1>Dispatch</h1>
      <div className="alert alert-warning">Without a PostEx token in Settings this uses a mock courier.</div>
      <button className="btn btn-ink mb-3" disabled={busy} onClick={dispatch}>
        {busy ? "Booking..." : "Dispatch all confirmed"}
      </button>
      <button className="btn btn-line mb-3 ms-2" onClick={poll}>Check courier status</button>
      {message && <p role="status">{message}</p>}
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