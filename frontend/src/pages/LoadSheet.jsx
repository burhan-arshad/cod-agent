

import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useAuth } from "../auth";
import { authHeaders } from "../api";
import { Items, Status, useLoad } from "../useLoad";

export default function LoadSheet() {
  const { storeId } = useOutletContext();
  const { auth } = useAuth();
  const { data, error } = useLoad(`/stores/${storeId}/loadsheet`);
  const [message, setMessage] = useState("");
  const [q, setQ] = useState("");
  if (!data) return <Status error={error} />;

  // The PDF needs the admin key header, so fetch it instead of using a plain link.
  async function airwayBills() {
    const res = await fetch(`${auth.url}/stores/${storeId}/airway-bills`, { headers: authHeaders(auth) });
    if (!res.ok) return setMessage((await res.json()).detail);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await res.blob());
    link.download = "airway-bills.pdf";
    link.click();
  }

  return (
    <>
      <h1>Load sheet</h1>
      <div className="no-print mb-3">
        <button className="btn btn-ink me-2" onClick={() => window.print()}>Print</button>
        <button className="btn btn-line" onClick={airwayBills}>PostEx airway bills (PDF)</button>
        {message && <p className="mt-2">{message}</p>}
      </div>
      <div className="grid">
        <div className="ticket">Date<h2>{new Date().toLocaleDateString("en-GB")}</h2></div>
        <div className="ticket">Parcels<h2>{data.length}</h2></div>
        <div className="ticket">COD to collect<h2>Rs {data.reduce((sum, r) => sum + r.cod, 0).toLocaleString("en-PK")}</h2></div>
      </div>
      {!data.length && <div className="ticket mb-3">No dispatched parcels. Book orders on the Dispatch page first.</div>}
      <input className="form-control no-print mb-3" placeholder="Find a parcel by name, city or tracking" value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="sheet"><table className="table table-sm">
        <thead><tr><th>Order</th><th>Tracking</th><th>Name</th><th>City</th><th>COD</th><th>Received</th></tr></thead>
        <tbody>
          {data.filter((r) => `${r.name} ${r.city} ${r.tracking}`.toLowerCase().includes(q.toLowerCase())).map((r) => (
            <tr key={r.order_id}><td>{r.order_id}</td><td>{r.tracking}</td><td>{r.name}</td><td>{r.city}</td><td>{r.cod}</td><td></td></tr>
          ))}
        </tbody>
      </table></div>
      <h2 className="h5">Packing slips</h2>
      <div className="grid">
      {data.filter((r) => `${r.name} ${r.city} ${r.tracking}`.toLowerCase().includes(q.toLowerCase())).map((r) => (
        <div className="ticket slip mb-3" key={r.order_id}>
          <div className="mono">Order #{r.order_id} · {r.tracking}</div>
          <strong>{r.name}</strong> {r.phone}
          <div>{r.address}, {r.city}</div>
          <Items items={r.items} />
          <div className="fw-bold">Collect: {r.cod}</div>
        </div>
      ))}
      </div>
    </>
  );
}

