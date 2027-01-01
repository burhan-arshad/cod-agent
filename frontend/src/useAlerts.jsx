
import { useEffect, useRef, useState } from "react";

const read = (k) => { try { return Number(localStorage.getItem(k)); } catch { return 0; } };
const write = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

// Checks every 15s. Orders badge = orders newer than the last one you saw on the Orders page.
export function useAlerts(api, storeId, pathname) {
  const [counts, setCounts] = useState({});
  const [toast, setToast] = useState("");
  const last = useRef(null);
  const path = useRef(pathname);
  path.current = pathname;

  useEffect(() => {
    if (!storeId) return;
    let live = true, timer;
    last.current = null;
    setCounts({});
    setToast("");
    async function check() {
      try {
        const [orders, queue, manual] = await Promise.all([
          api(`/stores/${storeId}/orders?limit=200`),
          api(`/stores/${storeId}/call-queue`),
          api(`/stores/${storeId}/messages/manual`),
        ]);
        if (!live) return;
        const key = `seen-${storeId}`;
        const max = Math.max(0, ...orders.map((o) => o.order_id));
        if (!read(key) || path.current === "/orders") write(key, max);
        const next = {
          "/orders": orders.filter((o) => o.order_id > read(key)).length,
          "/queue": queue.length,
          "/manual": manual.items.length + manual.chats.length,
          max,
        };
        const old = last.current;
        if (old && max > old.max) setToast("New order received");
        else if (old && next["/queue"] > old["/queue"]) setToast("A customer needs a call");
        else if (old && next["/manual"] > old["/manual"]) setToast("A message is waiting to be sent");
        last.current = next;
        setCounts(next);
        document.title = next["/orders"] ? `(${next["/orders"]}) ParcelPilot` : "ParcelPilot";
      } catch { /* try again on the next tick */ }
      finally { if (live) timer = setTimeout(check, 15000); }
    }
    check();
    const now = () => { clearTimeout(timer); check(); };
    window.addEventListener("data-changed", now);
    return () => { live = false; clearTimeout(timer); window.removeEventListener("data-changed", now); };
  }, [storeId]);

  useEffect(() => {
    if (pathname !== "/orders" || !last.current) return;
    write(`seen-${storeId}`, last.current.max);
    setCounts((c) => ({ ...c, "/orders": 0 }));
    document.title = "ParcelPilot";
  }, [pathname]);

  return { counts, toast, dismiss: () => setToast("") };
}

