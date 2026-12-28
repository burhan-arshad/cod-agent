import { useEffect, useState } from "react";
import { useAuth } from "../auth";

export default function Overview() {
  const { api } = useAuth();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      const [health, stores] = await Promise.all([api("/health"), api("/stores")]);
      const queues = await Promise.all(stores.map((s) => api(`/stores/${s.id}/call-queue`)));
      setData({ Server: health.status ?? "ok", Stores: stores.length, "Calls waiting": queues.flat().length });
    }
    load().catch((e) => setError(e.message));
  }, []);

  if (!data) return <p>{error || "Loading..."}</p>;
  return (
    <>
      <h1>Overview</h1>
      <div className="row g-4">
        {Object.entries(data).map(([label, value]) => (
          <div className="col-sm-4" key={label}>
            <div className="ticket"><div className="mono">{label}</div><h2 className="display-5 mb-0">{value}</h2></div>
          </div>
        ))}
      </div>
    </>
  );
}