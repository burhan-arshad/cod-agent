import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { useAuth } from "../auth";
import { Status, useLoad } from "../useLoad";

export default function Payments() {
  const { storeId } = useOutletContext();
  const { api } = useAuth();
  const { data, error, reload } = useLoad(`/stores/${storeId}/reconciliation`);
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [problem, setProblem] = useState("");

  async function save(e) {
    e.preventDefault();
    setProblem("");
    try {
      setResult(await api(`/stores/${storeId}/payments`, { method: "POST", body: { text } }));
      await reload();
    } catch (err) {
      setProblem(err.message);
    }
  }

  if (!data) return <Status error={error} />;
  return (
    <>
      <h1>Payments</h1>
      <p>Delivered COD: {data.expected} · Received: {data.received} · Difference: {data.expected - data.received}</p>
      <form className="ticket mb-4" onSubmit={save}>
        <label className="d-block mb-2">Paste payments, one per line: tracking,amount
          <textarea className="form-control" rows="5" required value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <button className="btn btn-ink">Save payments</button>
        {problem && <div className="alert alert-danger mt-2">{problem}</div>}
        {result && <p className="mt-2 mb-0">Saved {result.saved}.</p>}
        {result?.problems.map((p, i) => <div key={i}>{p}</div>)}
      </form>
      <h2 className="h5">Not fully paid</h2>
      {data.open.length === 0 && <div className="ticket">Every delivered order is paid.</div>}
      {data.open.map((o) => (
        <div className="ticket mb-3" key={o.order_id}>
          <div className="mono"><Link to={`/orders/${o.order_id}`}>Order #{o.order_id}</Link> · {o.tracking}</div>
          <div>Expected {o.expected}, received {o.received ?? "nothing yet"}</div>
        </div>
      ))}
    </>
  );
}