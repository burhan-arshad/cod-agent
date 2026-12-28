import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Items, useLoad } from "../useLoad";

function Call({ call, run }) {
  const [address, setAddress] = useState("");
  const send = (result) =>
    run(`/orders/${call.order_id}/call-result`, { result, actor: "seller", new_address: address || null });

  return (
    <div className="ticket mb-3">
      <div className="mono">
        <Link to={`/orders/${call.order_id}`}>Order #{call.order_id}</Link> · {call.status} · attempts {call.call_attempts}
        {call.duplicate_of && ` · duplicate of #${call.duplicate_of}`}
      </div>
      <strong>{call.customer_name}</strong> <a href={`tel:${call.phone}`}>{call.phone}</a>
      <div>{call.address}</div>
      <Items items={call.items} />
      <div className="fw-bold">Total: {call.total}</div>
      {call.customer_note && <div>Note: {call.customer_note}</div>}
      <input className="form-control my-2" placeholder="New address (only if changed)" maxLength={255} value={address} onChange={(e) => setAddress(e.target.value)} />
      <div className="d-flex gap-2">
        <button className="btn btn-ink" onClick={() => send("confirmed")}>Confirmed</button>
        <button className="btn btn-line" onClick={() => send("cancelled")}>Cancelled</button>
        <button className="btn btn-line" onClick={() => send("no_answer")}>No answer</button>
      </div>
    </div>
  );
}

export default function Queue() {
  const { storeId } = useOutletContext();
  const { data, error, run } = useLoad(`/stores/${storeId}/call-queue`);
  return (
    <>
      <h1>Call queue</h1>
      {error && <div className="alert alert-danger">{error}</div>}
      {!data ? !error && <p>Loading...</p> : data.length === 0 ? <div className="ticket">No calls waiting.</div> :
        data.map((c) => <Call key={c.order_id} call={c} run={run} />)}
    </>
  );
}