import { Navigate, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "./auth";

export default function Layout() {
  const { auth, logout } = useAuth();
  if (!auth) return <Navigate to="/login" replace />;
  return (
    <>
      <nav className="navbar navbar-dark topbar">
        <div className="container">
          <span className="navbar-brand">COD Verify console</span>
          <NavLink className="nav-link text-white me-auto" to="/stores">Stores</NavLink>
          <button className="btn btn-sm btn-outline-light" onClick={logout}>Logout</button>
        </div>
      </nav>
      <main className="container py-4">
        <Outlet />
      </main>
    </>
  );
}