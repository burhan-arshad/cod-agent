import { useState } from "react";
import { useNavigate } from "react-router-dom";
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
    <form className="card card-body mx-auto mt-5" style={{ maxWidth: 420 }} onSubmit={submit}>
      <h1 className="h4">COD Verify login</h1>
      <label className="form-label mt-2" htmlFor="url">Backend URL</label>
      <input id="url" type="url" className="form-control" value={url} onChange={(e) => setUrl(e.target.value)} required />
      <label className="form-label mt-2" htmlFor="key">Admin key</label>
      <input id="key" type="password" className="form-control" value={key} onChange={(e) => setKey(e.target.value)} required />
      {error && <div className="alert alert-danger mt-3 mb-0">{error}</div>}
      <button className="btn btn-success mt-3" disabled={busy}>{busy ? "Checking..." : "Login"}</button>
    </form>
  );
}