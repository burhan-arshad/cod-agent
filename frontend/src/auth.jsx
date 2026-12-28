import { createContext, useContext, useState } from "react";
import { request } from "./api";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [auth, setAuth] = useState(() => JSON.parse(sessionStorage.getItem("auth")));

  async function login(url, key) {
    const next = { url: url.replace(/\/+$/, ""), key };
    await request(next, "/stores"); // wrong key throws here
    sessionStorage.setItem("auth", JSON.stringify(next));
    setAuth(next);
  }

  function logout() {
    sessionStorage.removeItem("auth");
    setAuth(null);
  }

  const api = (path, options) => request(auth, path, options);

  return <AuthContext.Provider value={{ auth, login, logout, api }}>{children}</AuthContext.Provider>;
}