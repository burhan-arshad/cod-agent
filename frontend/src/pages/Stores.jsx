import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";

export default function Stores() {
  const { api } = useAuth();
  const [stores, setStores] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/stores").then(setStores).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!stores) return <p>Loading...</p>;
  return (
    <>
      <div className="d-flex justify-content-between mb-3">
        <h1 className="h4">Stores ({stores.length})</h1>
        <Link className="btn btn-success" to="/stores/new">New store</Link>
      </div>
      {stores.length === 0 && <p>Abhi koi store nahi. "New store" dabao.</p>}
      <div className="list-group">
        {stores.map((s) => (
          <Link key={s.id} className="list-group-item list-group-item-action" to={`/stores/${s.id}`}>
            #{s.id} {s.name} <span className="badge text-bg-secondary ms-2">{s.currency}</span>
          </Link>
        ))}
      </div>
    </>
  );
}