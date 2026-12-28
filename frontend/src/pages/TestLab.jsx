import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useAuth } from "../auth";

async function hmac(secret, text) {
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(text)));
}

export default function TestLab() {
  const { storeId } = useOutletContext();
  const { auth, api } = useAuth();
  const [f, setF] = useState({ domain: "", secret: "", orderId: "1001", variant: "111", qty: "1", house: "1",
    phone: "03001234567", text: "1", appSecret: "", phoneId: "", agentKey: "", agentVariant: "1" });
  const [out, setOut] = useState(null);

  const field = (k, label, type = "text") => (
    <label className="col-sm-4" key={k}>{label}
      <input className="form-control" type={type} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
    </label>
  );

  // Call the backend like an outsider would, then show the reply, bot messages and latest orders.
  async function send(path, body, headers = {}) {
    try {
      const res = await fetch(auth.url + path, { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body });
      const response = await res.text();
      const orders = await api(`/stores/${storeId}/orders?limit=5`);
      const outbox = await fetch(auth.url + "/dev/outbox").then((r) => (r.ok ? r.json() : []));
      setOut({ status: res.status, response, orders, outbox: outbox.slice(-3) });
    } catch (e) {
      setOut({ error: e.message });
    }
  }

  async function shopify() {
    const body = JSON.stringify({ id: Number(f.orderId), phone: f.phone,
      shipping_address: { name: "Ali", address1: `House ${f.house}`, city: "Lahore" },
      line_items: [{ variant_id: Number(f.variant), quantity: Number(f.qty), price: "2500.00" }] });
    const signature = btoa(String.fromCharCode(...(await hmac(f.secret, body))));
    send("/webhooks/shopify/orders", body, { "X-Shopify-Hmac-Sha256": signature, "X-Shopify-Shop-Domain": f.domain });
  }

  async function meta() {
    const body = JSON.stringify({ entry: [{ changes: [{ field: "messages", value: {
      metadata: { phone_number_id: f.phoneId },
      messages: [{ id: `test-${Date.now()}`, from: f.phone.replace(/^0/, "92"), type: "text", text: { body: f.text } }] } }] }] });
    const hex = [...(await hmac(f.appSecret, body))].map((b) => b.toString(16).padStart(2, "0")).join("");
    send("/webhooks/whatsapp", body, { "X-Hub-Signature-256": `sha256=${hex}` });
  }

  const agent = () => send("/agent/orders/import", JSON.stringify({ external_id: `wa-${f.orderId}`, customer_name: "Sara",
    phone: f.phone, address: `House ${f.house}, Lahore`, items: [{ variant_id: Number(f.agentVariant), quantity: Number(f.qty) }] }),
    { "X-Agent-Key": f.agentKey });

  const box = (title, inputs, buttons) => (
    <div className="ticket mb-3">
      <h2 className="h5">{title}</h2>
      <div className="row g-2 mb-2">{inputs}</div>
      <div className="d-flex gap-2">{buttons.map(([text, fn]) => <button key={text} className="btn btn-ink" onClick={fn}>{text}</button>)}</div>
    </div>
  );

  return (
    <>
      <h1>Test lab</h1>
      <p>Fake orders and replies, for development only. Phone, quantity, house and order ID are shared by all boxes.</p>
      {box("Shopify order", [field("domain", "Shop domain"), field("secret", "Webhook secret", "password"), field("orderId", "Order ID"),
        field("variant", "Shopify variant ID"), field("qty", "Quantity"), field("house", "House no.")], [["Send order", shopify]])}
      {box("Customer reply", [field("phone", "Customer phone"), field("text", "Message"), field("phoneId", "Phone number ID (Meta)"),
        field("appSecret", "App secret (Meta)", "password")],
        [["Send via /dev", () => send("/dev/incoming", JSON.stringify({ store_id: storeId, phone: f.phone, text: f.text }))],
         ["Send as Meta webhook", meta]])}
      {box("WhatsApp agent import", [field("agentKey", "Agent key", "password"), field("agentVariant", "Variant ID")], [["Import order", agent]])}
      {out && (
        <div className="ticket" role="status">
          {out.error ? <div className="alert alert-danger">{out.error}</div> : (
            <>
              <h2 className="h5">Response <span className="stamp">{out.status}</span></h2>
              <pre>{out.response}</pre>
              <div className="mono">Latest orders</div>
              {out.orders.map((o) => <div key={o.order_id}>#{o.order_id} {o.customer_name}: {o.status}{o.needs_attention && " (needs attention)"}</div>)}
              <div className="mono mt-2">Last bot messages (/dev/outbox)</div>
              {out.outbox.map((m, i) => <pre key={i}>{JSON.stringify(m)}</pre>)}
            </>
          )}
        </div>
      )}
    </>
  );
}