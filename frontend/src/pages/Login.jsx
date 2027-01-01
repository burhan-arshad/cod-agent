import { useState } from "react";
import { useNavigate } from "react-router-dom";
import ThemeToggle from "../ThemeToggle";
import { useAuth } from "../auth";

export default function Login() {
  const { login, adminLogin } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState("login");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const url = import.meta.env.VITE_API_URL || "http://localhost:8000";

  async function submit(e) {
    e.preventDefault();
    const f = new FormData(e.target);
    setBusy(true);
    setError("");
    try {
      if (mode === "admin") await adminLogin(url, f.get("key"));
      else await login(url, f.get("email"), f.get("password"), mode === "signup");
      navigate(mode === "admin" ? "/admin" : "/overview");
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }
  return (
    <div className="login">
      <section>
        <div className="d-flex justify-content-between align-items-center">
          <span className="brand">Parcel<b>Pilot</b></span>
          <ThemeToggle />
        </div>
        <h1 className="mt-5">Confirm it before you ship it.</h1>
        <p className="fs-5">Orders, confirmations, dispatch and COD payments in one place.</p>
      </section>
      <form className="ticket align-self-center" onSubmit={submit} key={mode}>
        <h2 className="h4">{{ login: "Sign in", signup: "Create your account", admin: "Admin sign in" }[mode]}</h2>
        {mode === "admin" ? (
          <input name="key" type="password" className="form-control mt-3" placeholder="Admin key" aria-label="Admin key" required />
        ) : (
          <>
            <input name="email" type="email" className="form-control mt-3" placeholder="Email" aria-label="Email" required />
            <input name="password" type="password" minLength="8" className="form-control mt-2" placeholder="Password (8+ characters)" aria-label="Password" required />
          </>
        )}
        {error && <div className="alert alert-danger mt-3 mb-0">{error}</div>}
        <button className="btn btn-ink w-100 mt-3" disabled={busy}>{busy ? "Please wait..." : "Continue"}</button>
        <div className="d-flex justify-content-between mt-2">
          <button type="button" className="btn btn-link btn-sm p-0" onClick={() => setMode(mode === "login" ? "signup" : "login")}>{mode === "login" ? "Create account" : "Owner sign in"}</button>
          <button type="button" className="btn btn-link btn-sm p-0" onClick={() => setMode("admin")}>Admin</button>
        </div>
      </form>
    </div>
  );
}
