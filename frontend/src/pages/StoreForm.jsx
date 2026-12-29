import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../auth";

const EMPTY = {
  name: "", business_description: "an online store", default_country: "PK", reply_language: "roman_urdu",
  currency: "PKR", timezone_name: "Asia/Karachi", duplicate_window_minutes: 30,
  shopify_domain: "", shopify_webhook_secret: "", delivery_charge: 0,
};
const FIELDS = [
  ["name", "Store name", { required: true, maxLength: 100 }],
  ["business_description", "Business description", { maxLength: 200 }],
  ["default_country", "Country code", { required: true, maxLength: 2, minLength: 2 }],
  ["currency", "Currency", { required: true, minLength: 3, maxLength: 5 }],
  ["timezone_name", "Timezone", { required: true }],
  ["duplicate_window_minutes", "Duplicate window (minutes)", { type: "number", min: 1, max: 1440, required: true }],
  ["delivery_charge", "Delivery charge (WhatsApp orders)", { type: "number", min: 0, required: true }],
  ["shopify_domain", "Shopify domain", { placeholder: "demo.myshopify.com", maxLength: 100 }],
  ["shopify_webhook_secret", "Shopify webhook secret", { type: "password", maxLength: 100 }],
];

export default function StoreForm() {
  const { id } = useParams();
  const { api } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [hasSecret, setHasSecret] = useState(false);
  const [loading, setLoading] = useState(Boolean(id));
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) return;
    api(`/stores/${id}`)
      .then((s) => {
        const values = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, s[k] ?? EMPTY[k]]));
        setForm(values);
        setHasSecret(s.has_shopify_secret);
        setLoading(false);
      })
      .catch((e) => setError(e.message));
  }, [id]);

  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setError("");
    try {
      await api(id ? `/stores/${id}` : "/stores", { method: id ? "PUT" : "POST", body: form });
      navigate("/stores");
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return error ? <div className="alert alert-danger">{error}</div> : <p>Loading...</p>;
  return (
    <form className="ticket" onSubmit={submit}>
      <h1 className="h4">{id ? `Store #${id}` : "New store"}</h1>
      <div className="row g-3">
        {FIELDS.map(([name, label, props]) => (
          <div className="col-md-6" key={name}>
            <label className="form-label" htmlFor={name}>{label}</label>
            <input id={name} name={name} className="form-control" value={form[name]} onChange={change} {...props} />
            {name === "shopify_webhook_secret" && hasSecret && (
              <div className="form-text">Already saved. Leave empty to keep it.</div>
            )}
          </div>
        ))}
        <div className="col-md-6">
          <label className="form-label" htmlFor="reply_language">Reply language</label>
          <select id="reply_language" name="reply_language" className="form-select" value={form.reply_language} onChange={change}>
            <option value="english">English</option>
            <option value="roman_urdu">Roman Urdu</option>
          </select>
        </div>
      </div>
      {error && <div className="alert alert-danger mt-3 mb-0">{error}</div>}
      <button className="btn btn-ink mt-3">Save store</button>
    </form>
  );
}