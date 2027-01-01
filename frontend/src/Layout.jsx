

import { useAuth } from "./auth";
import ThemeToggle from "./ThemeToggle";
import { useAlerts } from "./useAlerts";
import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation } from "react-router-dom";

// [path, label, colour, icon path]
const GROUPS = [
    ["Daily work", [
        ["/overview", "Overview", "#ffb020", "M3 11l9-8 9 8v10H3z"],
        ["/orders", "Orders", "#ff5c8a", "M5 7h14l-1 14H6zM9 7a3 3 0 016 0"],
        ["/queue", "Call queue", "#22c55e", "M5 3h4l2 5-3 2a12 12 0 006 6l2-3 5 2v4C10 21 3 14 3 5z"],
        ["/manual", "Manual send", "#38bdf8", "M3 11l18-8-8 18-2-8z"],
        ["/dispatch", "Dispatch", "#a78bfa", "M2 6h12v10H2zM14 10h4l4 4v2h-8M6 19h.1M18 19h.1"],
        ["/loadsheet", "Load sheet", "#fb923c", "M6 3h12v18H6zM9 8h6M9 12h6M9 16h4"],
    ]],
    ["Business", [
        ["/catalog", "Catalog", "#2dd4bf", "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"],
        ["/insights", "Insights", "#f472b6", "M4 20V10M10 20V4M16 20v-7M22 20H2"],
        ["/payments", "Payments", "#a3e635", "M2 6h20v12H2zM12 9a3 3 0 100 6 3 3 0 000-6"],
    ]],
    ["Setup", [
        ["/stores", "Stores", "#60a5fa", "M4 10v11h16V10M3 10l2-6h14l2 6z"],
        ["/settings", "Settings", "#cbd5e1", "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4"],
        ["/testlab", "Test lab", "#facc15", "M9 3h6M10 3v6L4 20h16L14 9V3"],
    ]],
];

export default function Layout() {
    const { auth, logout, api } = useAuth();
    const { pathname } = useLocation();
    const [stores, setStores] = useState([]);
    const [picked, setPicked] = useState(null);
    const storeId = picked ?? stores[0]?.id;

    useEffect(() => {
        if (auth) api("/stores").then(setStores).catch(() => { });
    }, [auth, pathname]);
    const { counts, toast, dismiss } = useAlerts(api, auth ? storeId : undefined, pathname);
    const waiting = (counts["/orders"] || 0) + (counts["/queue"] || 0) + (counts["/manual"] || 0);
    if (!auth) return <Navigate to="/login" replace />;
    return (
        <div className="shell">
            <aside className="rail">
                <Link className="brand" to="/stores">Parcel<b>Pilot</b></Link>
                {GROUPS.map(([title, links]) => (
                    <div className="group" key={title}>
                        <span>{title}</span>
                        {links.map(([path, label, color, icon]) => (
                            <NavLink key={path} className="nav" to={path} style={{ "--c": color }}>
                                <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg>
                                {label}
                                {counts[path] > 0 && <b className="count">{counts[path]}</b>}
                            </NavLink>
                        ))}
                    </div>
                ))}
            </aside>
            <div>
                <header className="top">
                    <select className="form-select form-select-sm w-auto me-auto" aria-label="Store" value={storeId ?? ""} onChange={(e) => setPicked(Number(e.target.value))}>
                        {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                    <Link className="bell" to={counts["/orders"] ? "/orders" : counts["/queue"] ? "/queue" : counts["/manual"] ? "/manual" : "/orders"} aria-label={`${waiting} notifications`}>
                        🔔{waiting > 0 && <b className="count">{waiting}</b>}
                    </Link>
                    <ThemeToggle />
                    <button className="btn btn-sm btn-line" onClick={logout}>Log out</button>
                </header>
                <main className="page">
                    {storeId || pathname.startsWith("/stores") || pathname === "/overview" || pathname.startsWith("/orders/")
                        ? <Outlet context={{ storeId }} key={storeId} />
                        : <div className="ticket">Create a store first.</div>}
                </main>
            </div>
            {toast && (
                <div className="toast-new" role="status">
                    {toast}
                    <button type="button" onClick={dismiss} aria-label="Dismiss">×</button>
                </div>
            )}
        </div>
    );
}

