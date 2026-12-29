import { Link, useOutletContext } from "react-router-dom";
import { Status, useLoad } from "../useLoad";

export default function Manual() {
  const { storeId } = useOutletContext();
  const { data, error, run } = useLoad(`/stores/${storeId}/messages/manual`);
  if (!data) return <Status error={error} />;

  return (
    <>
      <h1>Manual send</h1>
      <p className={data.warning ? "alert alert-warning" : ""}>
        {data.service_this_month} of {data.limit} free service messages used this month.
      </p>
      {error && <div className="alert alert-danger">{error}</div>}
      {data.chats.map((c) => (
        <div className="ticket mb-3" key={c.id}>
          <div className="mono">Chat needs you · {c.phone}</div>
          <p>{c.details}</p>
          <button className="btn btn-line" onClick={() => run(`/chats/${c.id}/done`)}>Done</button>
        </div>
      ))}
      {data.items.length === 0 && <div className="ticket">Nothing to send by hand.</div>}
      {data.items.map((m) => (
        <div className="ticket mb-3" key={m.id}>
          <div className="mono"><Link to={`/orders/${m.order_id}`}>Order #{m.order_id}</Link> · {m.phone}</div>
          <p style={{ whiteSpace: "pre-wrap" }}>{m.body}</p>
          <a className="btn btn-ink me-2" href={m.link} target="_blank" rel="noreferrer">Open WhatsApp</a>
          <button className="btn btn-line" onClick={() => run(`/messages/${m.id}/sent`)}>Mark as sent</button>
        </div>
      ))}
    </>
  );
}