import { Link, useOutletContext } from "react-router-dom";
import { Status, useLoad } from "../useLoad";

export default function Insights() {
  const { storeId } = useOutletContext();
  const { data, error } = useLoad(`/stores/${storeId}/insights`);
  if (!data) return <Status error={error} />;

  return (
    <>
      <h1>Insights</h1>
      <h2 className="h5">Suspicious orders (last 24 hours)</h2>
      {data.alerts.length === 0 && <div className="ticket mb-4">Nothing suspicious.</div>}
      {data.alerts.map((a) => (
        <div className="ticket mb-3" key={a.reason + a.order_ids[0]}>
          <strong>{a.reason}</strong>
          <div>{a.order_ids.map((id) => <Link className="me-2" key={id} to={`/orders/${id}`}>#{id}</Link>)}</div>
        </div>
      ))}
      <h2 className="h5 mt-4">Return rate by city</h2>
      {data.cities.length === 0 ? <div className="ticket">No finished parcels yet.</div> : (
        <table className="table table-sm">
          <thead><tr><th>City</th><th>Delivered</th><th>Returned</th><th>Return rate</th></tr></thead>
          <tbody>
            {data.cities.map((c) => (
              <tr key={c.city}><td>{c.city}</td><td>{c.delivered}</td><td>{c.returned}</td><td>{c.return_rate}%</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}