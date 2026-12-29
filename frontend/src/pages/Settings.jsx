import { useEffect, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useAuth } from "../auth";

// One small form: fields = [name, label, type, default]. toBody turns "" into null.
function Box({ title, fields, path, initial, children }) {
  const { api } = useAuth();
  const [form, setForm] = useState(() => Object.fromEntries(fields.map(([k, , , d]) => [k, initial?.[k] ?? d])));
  const [message, setMessage] = useState("");

  async function save(e) {
    e.preventDefault();
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === "" ? null : v]));
    try {
      await api(path, { method: "POST", body });
      setMessage("Saved.");
    } catch (err) {
      setMessage(err.message);
    }
  }

  return (
    <form className="ticket mb-3" onSubmit={save}>
      <h2 className="h5">{title}</h2>
      {fields.map(([k, label, type]) => (
        <label className="d-block mb-2" key={k}>{label}
          <input className="form-control" type={type} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
        </label>
      ))}
      <button className="btn btn-ink">Save</button> <span className="ms-2">{message}</span>
      {children}
    </form>
  );
}

export default function Settings() {
  const { storeId } = useOutletContext();
  const { api } = useAuth();
  const [store, setStore] = useState(null);
  const [key, setKey] = useState("");
  const [note, setNote] = useState("");

  useEffect(() => { api(`/stores/${storeId}`).then(setStore).catch((e) => setNote(e.message)); }, [storeId]);
  if (!store) return <p>{note || "Loading..."}</p>;

  const act = (fn) => fn().catch((e) => setNote(e.message));
  return (
    <>
      <h1>Settings</h1>
      {note && <div className="alert alert-info">{note}</div>}
      <Box title={`WhatsApp ${store.has_whatsapp_token ? "(connected)" : "(not connected)"}`} path={`/stores/${storeId}/whatsapp`}
        initial={{ ...store, phone_number_id: store.whatsapp_phone_number_id }}
        fields={[["phone_number_id", "Phone number ID", "text", ""], ["access_token", "Access token (enter it every time you save)", "password", ""],
        ["confirmation_template", "Confirmation template", "text", ""], ["template_language", "Template language", "text", "en"]]} />
      <Box title="PostEx (unofficial API, booking off by default)" path={`/stores/${storeId}/postex`}
        fields={[["token", "API token", "password", ""], ["pickup_code", "Pickup address code", "text", ""]]} />

      <Box title="Delivery reminders" path={`/stores/${storeId}/reminders`} initial={store}
        fields={[["reminder_template", "Reminder template", "text", ""], ["reminder_hour", "Hour (0-23)", "number", 9],
        ["timezone_name", "Timezone", "text", "Asia/Karachi"]]}>
        <button type="button" className="btn btn-line ms-2"
          onClick={() => act(async () => { const r = await api("/reminders/run", { method: "POST" }); setNote(`Reminders sent: ${r.sent}, failed: ${r.failed}`); })}>
          Run now
        </button>
      </Box>
      <div className="ticket">
        <h2 className="h5">Agent key</h2>
        <p>{store.has_agent_key ? "A key exists. Creating a new one stops the old one." : "No key yet."} It is shown only once.</p>
        <button className="btn btn-ink" onClick={() => act(async () => setKey((await api(`/stores/${storeId}/agent-key`, { method: "POST" })).agent_key))}>Create key</button>
        {key && (
          <div className="input-group mt-2">
            <input className="form-control" readOnly value={key} aria-label="New agent key" />
            <button className="btn btn-line" onClick={() => navigator.clipboard.writeText(key)}>Copy</button>
          </div>
        )}
        <pre className="mt-3 mb-0">{`POST /agent/orders/import   header: X-Agent-Key
{"external_id":"wa-1","customer_name":"Sara","phone":"03211234567",
 "address":"House 9, Lahore","items":[{"variant_id":1,"quantity":1}]}`}</pre>
      </div>
    </>
  );
}