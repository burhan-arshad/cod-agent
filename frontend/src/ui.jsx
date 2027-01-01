
import { Link, useNavigate } from "react-router-dom";
export const rs = (n) => `Rs ${Number(n || 0).toLocaleString("en-PK")}`;
export const Stat = ({ label, value, children }) => <div className="ticket"><div className="mono">{label}</div><h2>{value}</h2>{children}</div>;
export function OrderTable({ rows, empty = "No orders here yet." }) {
  const go = useNavigate();
  if (!rows.length) return <div className="ticket mb-3">{empty}</div>;
  return (
    <div className="sheet"><table className="table table-hover">
      <thead><tr><th>Order</th><th>Customer</th><th>Phone</th><th>Source</th><th>Status</th><th className="text-end">Total</th></tr></thead>
      <tbody>{rows.map((o) => (
        <tr key={o.order_id} style={{ cursor: "pointer" }} onClick={() => go(`/orders/${o.order_id}`)}>
          <td><Link to={`/orders/${o.order_id}`}>#{o.order_id}</Link>{o.needs_attention && <span title="Needs attention"> ⚠️</span>}</td>
          <td>{o.customer_name}</td><td>{o.phone}</td><td>{o.source}</td>
          <td><span className={`stamp s-${o.status}`}>{o.status}</span></td><td className="text-end">{rs(o.total)}</td>
        </tr>))}</tbody>
    </table></div>
  );
}

