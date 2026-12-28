import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useLoad } from "../useLoad";

const EMPTY = { name: "", label: "", stock: 0, price: "", shopify_variant_id: "" };

export default function Catalog() {
  const { storeId } = useOutletContext();
  const { data, error, run } = useLoad(`/stores/${storeId}/products`);
  const [form, setForm] = useState(EMPTY);

  async function add(e) {
    e.preventDefault();
    const { name, label, stock, price, shopify_variant_id } = form;
    const variant = { label, stock: Number(stock), price: price === "" ? null : Number(price),
      shopify_variant_id: shopify_variant_id === "" ? null : Number(shopify_variant_id) };
    if (await run(`/stores/${storeId}/products`, { name, variants: [variant] })) setForm(EMPTY);
  }

  // Save a stock or price box when the user leaves it.
  const save = (v, field, value) => {
    if (value !== "" && Number(value) !== v[field]) run(`/variants/${v.variant_id}/${field}`, { [field]: Number(value) });
  };

  return (
    <>
      <h1>Catalog</h1>
      {error && <div className="alert alert-danger">{error}</div>}
      <form className="ticket row g-2 m-0 mb-4" onSubmit={add}>
        {[["name", "Product name", "text"], ["label", "Variant (size, color)", "text"], ["stock", "Stock", "number"],
          ["price", "Price", "number"], ["shopify_variant_id", "Shopify variant ID", "number"]].map(([key, text, type]) => (
          <div className="col-sm-4" key={key}>
            <input className="form-control" type={type} min="0" placeholder={text} aria-label={text}
              required={key === "name" || key === "label"} value={form[key]}
              onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
          </div>
        ))}
        <div className="col-sm-4"><button className="btn btn-ink w-100">Add product</button></div>
      </form>
      {data?.map((p) => (
        <div className="ticket mb-3" key={p.product_id}>
          <h2 className="h5">{p.name}</h2>
          {p.variants.map((v) => (
            <div className="row g-2 align-items-center mb-1" key={v.variant_id}>
              <div className="col-4">{v.label} <span className="mono">#{v.variant_id}</span></div>
              {["stock", "price"].map((field) => (
                <label className="col-4 input-group w-auto" key={field}>
                  <span className="mono me-2 align-self-center">{field}</span>
                  <input className="form-control" type="number" min="0" style={{ maxWidth: 110 }} defaultValue={v[field] ?? ""}
                    onBlur={(e) => save(v, field, e.target.value)} />
                </label>
              ))}
            </div>
          ))}
        </div>
      ))}
    </>
  );
}