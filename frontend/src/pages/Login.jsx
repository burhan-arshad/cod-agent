import { useState } from "react";
import { useNavigate } from "react-router-dom";
import ThemeToggle from "../ThemeToggle";
import { useAuth } from "../auth";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [url, setUrl] = useState(import.meta.env.VITE_API_URL || "http://localhost:8000");
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(url, key);
      navigate("/stores");
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }
  return (
    <div className="login">
      <section>
        <div className="d-flex justify-content-between align-items-center">
          <span className="brand">Pakka<b>.</b></span>
          <ThemeToggle />
        </div>
        <h1 className="mt-5">Confirm it before you ship it.</h1>
        <p className="fs-5">Pakka checks every cash-on-delivery order, so fewer parcels come back.</p>
        <span className="stamp">Order confirmed</span>
      </section>
      <form className="ticket align-self-center" onSubmit={submit}>
        <div className="mono">Seller console</div>
        <h2 className="h4">Sign in</h2>
        <label className="form-label mt-2" htmlFor="url">Server URL</label>
        <input id="url" type="url" className="form-control" value={url} onChange={(e) => setUrl(e.target.value)} required />
        <label className="form-label mt-2" htmlFor="key">Admin key</label>
        <input id="key" type="password" className="form-control" value={key} onChange={(e) => setKey(e.target.value)} required />
        {error && <div className="alert alert-danger mt-3 mb-0">{error}</div>}
        <button className="btn btn-ink w-100 mt-3" disabled={busy}>{busy ? "Checking..." : "Sign in"}</button>
        <div className="barcode" />
      </form>
    </div>
  );
}