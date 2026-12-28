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
      <div className="d-flex justify-content-between align-items-end mb-4">
        <div>
          <div className="mono">{stores.length} registered</div>
          <h1>Your stores</h1>
        </div>
        <Link className="btn btn-ink" to="/stores/new">+ New store</Link>
      </div>
      {stores.length === 0 && <div className="ticket">No stores yet. Create your first one to start receiving orders.</div>}
      <div className="row g-4">
        {stores.map((s) => (
          <div className="col-sm-6" key={s.id}>
            <Link className="ticket" to={`/stores/${s.id}`}>
              <div className="mono">Store no. {String(s.id).padStart(4, "0")} · {s.currency}</div>
              <h2 className="h4 mt-2 mb-0">{s.name}</h2>
              <div className="barcode" />
            </Link>
          </div>
        ))}
      </div>
    </>
  );
}