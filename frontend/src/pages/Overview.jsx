import { Link, useOutletContext } from "react-router-dom";
import { Status, useLoad } from "../useLoad";
import { OrderTable, rs } from "../ui";

const PIPE = ["Confirming", "Pending", "Confirmed", "Dispatched", "Delivered", "Returned"];

function Board({ storeId }) {
  const orders = useLoad(`/stores/${storeId}/orders?limit=200`);
  const calls = useLoad(`/stores/${storeId}/call-queue`);
  if (!orders.data || !calls.data) return <Status error={orders.error || calls.error} />;
  const count = (s) => orders.data.filter((o) => o.status === s).length;
  return (
    <>
      <div className="pipe">
        {PIPE.map((s) => (
          <div className={`stage s-${s}`} key={s}><strong>{count(s)}</strong>{s}</div>
        ))}
      </div>
      <div className="row g-3">
        <div className="col-md-4"><Link className="ticket" to="/queue"><div className="mono">Calls waiting</div><h2>{calls.data.length}</h2>Open call queue</Link></div>
        <div className="col-md-4"><Link className="ticket" to="/dispatch"><div className="mono">Ready to dispatch</div><h2>{count("Confirmed") + count("Packed")}</h2>Open dispatch</Link></div>
        <div className="col-md-4"><Link className="ticket" to="/orders"><div className="mono">COD on the way</div><h2>{rs(orders.data.filter((o) => o.status === "Dispatched").reduce((a, o) => a + o.total, 0))}</h2>Items total, without delivery</Link></div>
        <div className="col-md-4"><Link className="ticket" to="/insights"><div className="mono">Delivery success</div><h2>{count("Delivered") + count("Returned") ? Math.round((100 * count("Delivered")) / (count("Delivered") + count("Returned"))) + "%" : "–"}</h2>Open insights</Link></div>
        <div className="col-md-4"><Link className="ticket" to="/orders"><div className="mono">Orders listed</div><h2>{orders.data.length}</h2>See all orders</Link></div>
      </div>
      <h2 className="h5 mt-4">Latest orders</h2>
      <OrderTable rows={[...orders.data].sort((a, b) => b.order_id - a.order_id).slice(0, 5)} />
    </>
  );
}

export default function Overview() {
  const { storeId } = useOutletContext();
  return (
    <>
      <h1>Overview</h1>
      {storeId ? <Board storeId={storeId} /> : <Link className="ticket" to="/stores/new">Create your first store to see orders here.</Link>}
    </>
  );
}
