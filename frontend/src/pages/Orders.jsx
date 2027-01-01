import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { Status, useLoad } from "../useLoad";
import { OrderTable } from "../ui";

const TABS = ["All", "Confirming", "Pending", "Confirmed", "Packed", "Dispatched", "Delivered", "Cancelled", "Returned"];
export default function Orders() {
  const { storeId } = useOutletContext();
  const { data, error } = useLoad(`/stores/${storeId}/orders?limit=200`);
  const [tab, setTab] = useState("All");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  if (!data) return <Status error={error} />;
  const hit = data.filter((o) => `#${o.order_id} ${o.customer_name} ${o.phone}`.toLowerCase().includes(q.toLowerCase()));
  const rows = hit.filter((o) => tab === "All" || o.status === tab);
  return (
    <>
      <h1>Orders</h1>
      <div className="tabs">{TABS.map((t) => (
        <button key={t} className={`btn btn-sm ${t === tab ? "btn-ink" : "btn-line"}`} onClick={() => { setTab(t); setPage(0); }}>
          {t} {t === "All" ? hit.length : hit.filter((o) => o.status === t).length}
        </button>))}</div>
      <input className="form-control mb-3" placeholder="Search order number, name or phone" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
      <OrderTable rows={rows.slice(page * 20, page * 20 + 20)} empty="No orders match." />
      {rows.length > 20 && <div className="d-flex gap-2">
        <button className="btn btn-line" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
        <button className="btn btn-line" disabled={(page + 1) * 20 >= rows.length} onClick={() => setPage(page + 1)}>Next</button>
      </div>}
      {data.length === 200 && <p className="mono mt-2">Showing the latest 200 orders.</p>}
    </>
  );
}
