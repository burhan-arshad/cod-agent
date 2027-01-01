import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { useAuth } from "../auth";
import { Status, useLoad } from "../useLoad";
import { Stat, rs } from "../ui";

export default function Payments() {
  const { storeId } = useOutletContext();
  const { api } = useAuth();
  const { data, error, reload } = useLoad(`/stores/${storeId}/reconciliation`);
  const [text, setText] = useState("");
  const [note, setNote] = useState([]);
  async function save(lines) {
    try {
      const r = await api(`/stores/${storeId}/payments`, { method: "POST", body: { text: lines } });
      setNote([`Saved ${r.saved} payment(s).`, ...r.problems]);
      await reload();
    } catch (e) { setNote([e.message]); }
  }
  if (!data) return <Status error={error} />;
  const paid = data.expected ? Math.min(100, Math.round((100 * data.received) / data.expected)) : 0;
  return (
    <>
      <h1>Payments</h1>
      <div className="grid">
        <Stat label="Delivered COD" value={rs(data.expected)} />
        <Stat label="Received from courier" value={rs(data.received)}><div className="meter"><i style={{ width: `${paid}%` }} /></div>{paid}% received</Stat>
        <Stat label="Still to collect" value={rs(data.expected - data.received)}>{data.open.length} order(s) open</Stat>
      </div>
      {note.map((n, i) => <div className="alert alert-info py-2" key={i}>{n}</div>)}
      <h2 className="h5">Waiting for payment</h2>
      {!data.open.length ? <div className="ticket mb-3">Every delivered order is paid.</div> : (
        <div className="sheet"><table className="table">
          <thead><tr><th>Order</th><th>Tracking</th><th>Expected</th><th>Received</th><th /></tr></thead>
          <tbody>{data.open.map((o) => (
            <tr key={o.order_id}><td><Link to={`/orders/${o.order_id}`}>#{o.order_id}</Link></td><td>{o.tracking}</td>
              <td>{rs(o.expected)}</td><td>{o.received == null ? "Nothing yet" : rs(o.received)}</td>
              <td><button className="btn btn-sm btn-line" onClick={() => window.confirm(`Mark ${rs(o.expected)} as received?`) && save(`${o.tracking},${o.expected}`)}>Paid in full</button></td></tr>))}</tbody>
        </table></div>)}
      <form className="ticket" onSubmit={(e) => { e.preventDefault(); save(text); }}>
        <strong>Add many at once</strong>
        <p className="mb-2">Choose a CSV file or paste lines as tracking,amount (no header row).</p>
        <input type="file" accept=".csv,.txt" className="form-control mb-2" onChange={async (e) => e.target.files[0] && setText(await e.target.files[0].text())} />
        <textarea className="form-control mb-2" rows="4" required aria-label="Payment lines" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn btn-ink">Save payments</button>
      </form>
    </>
  );
}
