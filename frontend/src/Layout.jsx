import { useAuth } from "./auth";
import ThemeToggle from "./ThemeToggle";
import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation } from "react-router-dom";

export default function Layout() {
    const { auth, logout, api } = useAuth();
    const { pathname } = useLocation();
    const [stores, setStores] = useState([]);
    const [picked, setPicked] = useState(null);
    const storeId = picked ?? stores[0]?.id;

    useEffect(() => {
        if (auth) api("/stores").then(setStores).catch(() => { });
    }, [auth, pathname]);
    if (!auth) return <Navigate to="/login" replace />;
    return (
        <div className="shell">
            <aside className="rail">
                <Link className="brand" to="/stores">Pakka<b>.</b></Link>
                {["Overview", "Orders", "Queue","Manual","Dispatch","LoadSheet", "Catalog","Insights","Payments",  "Stores", "Settings", "TestLab", "Checklist"].map((name) => (
                    <NavLink key={name} className="nav" to={`/${name.toLowerCase()}`}>{{ Queue: "Call queue", TestLab: "Test lab",Manual: "Manual send", Checklist: "Checklist", LoadSheet: "Load sheet" }[name] ?? name}</NavLink>
                ))}
            </aside>
            <div>
                <header className="top">
                    <select className="form-select form-select-sm w-auto me-auto" aria-label="Store" value={storeId ?? ""} onChange={(e) => setPicked(Number(e.target.value))}>
                        {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                    <ThemeToggle />
                    <button className="btn btn-sm btn-line" onClick={logout}>Log out</button>
                </header>
                <main className="page">
                    {storeId || pathname.startsWith("/stores") || pathname === "/overview" || pathname === "/checklist" || pathname.startsWith("/orders/")
                        ? <Outlet context={{ storeId }} key={storeId} />
                        : <div className="ticket">Create a store first.</div>}
                </main>
            </div>
        </div>
    );
}