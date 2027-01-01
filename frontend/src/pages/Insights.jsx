import { Link, useOutletContext } from "react-router-dom";
import { Status, useLoad } from "../useLoad";

export default function Insights() {
  const { storeId } = useOutletContext();
  const { data, error } = useLoad(`/stores/${storeId}/insights`);
  if (!data) return <Status error={error} />;
  const sum = (k) => data.cities.reduce((a, c) => a + c[k], 0);
  const delivered = sum("delivered"), returned = sum("returned"), done = delivered + returned;
  const success = done ? Math.round((100 * delivered) / done) : 0;
  const worst = data.cities.find((c) => c.returned > 0);
  return (
    <>
      <h1>Insights</h1>
      <div className="grid">
        <div className="ticket d-flex gap-3 align-items-center">
          <div className="ring" style={{ "--p": success }}><b>{done ? `${success}%` : "–"}</b></div>
          <div><strong>Delivery success</strong><div>{delivered} delivered, {returned} returned</div></div>
        </div>
        <div className="ticket"><strong>What to do next</strong>
          <p className="mb-0">{!done ? "Finished parcels will build this report." : worst ? `Call before shipping to ${worst.city}: ${worst.return_rate}% come back.` : "No returns so far."}</p>
        </div>
      </div>
      <h2 className="h5">Returns by city</h2>
      <div className="ticket mb-4">
        {!data.cities.length && "No finished parcels yet."}
        {data.cities.map((c) => (
          <div key={c.city} className="mb-2">{c.city}: {c.return_rate}% returned ({c.returned} of {c.delivered + c.returned})
            <div className="meter"><i style={{ width: `${c.return_rate}%`, background: c.return_rate > 30 ? "#e11d48" : "#16a34a" }} /></div>
          </div>))}
      </div>
      <h2 className="h5">Suspicious orders, last 24 hours</h2>
      {!data.alerts.length && <div className="ticket">Nothing suspicious.</div>}
      <div className="grid">{data.alerts.map((a) => (
        <div className="ticket" key={a.reason + a.order_ids[0]}><strong>⚠️ {a.reason}</strong>
          <div>{a.order_ids.map((id) => <Link className="me-2" key={id} to={`/orders/${id}`}>Check #{id}</Link>)}</div>
        </div>))}</div>
    </>
  );
}
