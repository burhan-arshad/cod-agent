import { Navigate } from "react-router-dom";
import { useAuth } from "../auth";
import { useLoad } from "../useLoad";

function Panel() {
  const { api, logout } = useAuth();
  const { data, error, reload } = useLoad("/admin/accounts");
  if (!data) return <p className="p-4">{error ? String(error.message || error) : "Loading..."}</p>;
  const act = async (path, body) => { await api(path, { method: "POST", body }); reload(); };
  return (
    <div className="page mx-auto pt-4">
      <div className="d-flex justify-content-between"><h1>ParcelPilot admin</h1><button className="btn btn-line align-self-start" onClick={logout}>Sign out</button></div>
      <div className="grid">
        <div className="ticket">Owners<h2>{data.accounts.length}</h2></div>
        <div className="ticket">Stores<h2>{data.accounts.reduce((n, a) => n + a.stores.length, data.unassigned.length)}</h2></div>
        <div className="ticket">Orders<h2>{data.accounts.reduce((n, a) => n + a.orders, 0)}</h2></div>
      </div>
      <div className="sheet"><table className="table">
        <thead><tr><th>Owner</th><th>Stores</th><th>Orders</th><th>Status</th><th /></tr></thead>
        <tbody>{data.accounts.map((a) => (
          <tr key={a.id}><td>{a.email}</td><td>{a.stores.join(", ") || "None"}</td><td>{a.orders}</td><td>{a.suspended ? "Suspended" : "Active"}</td>
            <td><button className="btn btn-sm btn-line" onClick={() => act(`/admin/accounts/${a.id}/suspend`, { suspended: !a.suspended })}>{a.suspended ? "Activate" : "Suspend"}</button></td></tr>))}</tbody>
      </table></div>
      {data.unassigned.map((s) => (
        <div className="ticket mb-2" key={s.id}>Store without owner: <strong>{s.name}</strong>
          <select className="form-select mt-2" aria-label={`Owner for ${s.name}`} value="" onChange={(e) => act(`/admin/accounts/${e.target.value}/stores/${s.id}`)}>
            <option value="" disabled>Assign to owner...</option>
            {data.accounts.map((a) => <option key={a.id} value={a.id}>{a.email}</option>)}
          </select>
        </div>))}
    </div>
  );
}

export default function Admin() {
  const { auth } = useAuth();
  return auth?.key ? <Panel /> : <Navigate to="/login" replace />;
}
