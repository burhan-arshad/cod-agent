
import { Link, useOutletContext } from "react-router-dom";
import { Status, useLoad } from "../useLoad";

export default function Manual() {
  const { storeId } = useOutletContext();
  const { data, error, run } = useLoad(`/stores/${storeId}/messages/manual`);
  if (!data) return <Status error={error} />;

  return (
    <>
      <h1>Manual send</h1>
      <div className={`ticket mb-3 ${data.warning ? "alert-warning" : ""}`}>
        {data.items.length} to send. Free messages used: {data.service_this_month} of {data.limit}
        <div className="meter"><i style={{ width: `${Math.min(100, (100 * data.service_this_month) / data.limit)}%` }} /></div>
        Open WhatsApp, press Send there, then mark it as sent.
      </div>
      {error && <div className="alert alert-danger">{error}</div>}
      {data.chats.map((c) => (
        <div className="ticket mb-3" key={c.id}>
          <div className="mono">Chat needs you · {c.phone}</div>
          <p>{c.details}</p>
          <button className="btn btn-line" onClick={() => run(`/chats/${c.id}/done`)}>Done</button>
        </div>
      ))}
      {data.items.length === 0 && <div className="ticket">Nothing to send by hand.</div>}
      <div className="grid">
      {data.items.map((m) => (
        <div className="ticket" key={m.id}>
          <div className="mono"><Link to={`/orders/${m.order_id}`}>Order #{m.order_id}</Link> · {m.phone}</div>
          <p style={{ whiteSpace: "pre-wrap" }}>{m.body}</p>
          <a className="btn btn-ink me-2" href={m.link} target="_blank" rel="noreferrer">Open WhatsApp</a>
          <button className="btn btn-line" onClick={() => run(`/messages/${m.id}/sent`)}>Mark as sent</button>
        </div>
      ))}
      </div>
    </>
  );
}
