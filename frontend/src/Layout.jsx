import { Link, Navigate, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "./auth";
import ThemeToggle from "./ThemeToggle";

export default function Layout() {
  const { auth, logout } = useAuth();
  if (!auth) return <Navigate to="/login" replace />;
  return (
    <div className="shell">
      <aside className="rail">
        <Link className="brand" to="/stores">Pakka<b>.</b></Link>
        <NavLink className="nav" to="/stores">Stores</NavLink>
      </aside>
      <div>
        <header className="top">
          <ThemeToggle />
          <button className="btn btn-sm btn-line" onClick={logout}>Log out</button>
        </header>
        <main className="page">
          <Outlet />
        </main>
      </div>
    </div>
  );
}