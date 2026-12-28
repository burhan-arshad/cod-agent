import { useCallback, useEffect, useState } from "react";
import { useAuth } from "./auth";

// GET a path; returns data, error, reload, and run() for actions that reload afterwards.
export function useLoad(path) {
  const { api } = useAuth();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const reload = useCallback(
    () => api(path).then(setData).catch((e) => setError(e.message)),
    [path]
  );
  useEffect(() => { setData(null); setError(""); reload(); }, [reload]);

  async function run(url, body) {
    setError("");
    try {
      await api(url, { method: "POST", body });
      await reload();
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    }
  }
  return { data, error, run, reload };
}

export const Status = ({ error }) =>
  error ? <div className="alert alert-danger">{error}</div> : <p>Loading...</p>;
export const Items = ({ items }) =>
  items.map((i, n) => <div key={n}>{i.quantity} × {i.product} ({i.label}) at {i.unit_price}</div>);