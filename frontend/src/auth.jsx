
import { createContext, useContext, useState } from "react";
import { request } from "./api";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [auth, setAuth] = useState(() => JSON.parse(sessionStorage.getItem("auth")));

  function keep(next) {
    sessionStorage.setItem("auth", JSON.stringify(next));
    setAuth(next);
  }

  async function login(url, email, password, signup) {
    const base = url.replace(/\/+$/, "");
    const res = await request({ url: base }, signup ? "/auth/signup" : "/auth/login", { method: "POST", body: { email, password } });
    keep({ url: base, token: res.token });
  }

  async function adminLogin(url, key) {
    const next = { url: url.replace(/\/+$/, ""), key };
    await request(next, "/admin/accounts"); // wrong key throws here
    keep(next);
  }

  function logout() {
    sessionStorage.removeItem("auth");
    setAuth(null);
  }

  async function api(path, options) {
    const data = await request(auth, path, options);
    if (options?.method && options.method !== "GET") window.dispatchEvent(new Event("data-changed"));
    return data;
  }

  return <AuthContext.Provider value={{ auth, login, adminLogin, logout, api }}>{children}</AuthContext.Provider>;
}
