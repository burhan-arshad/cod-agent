import { useEffect, useState } from "react";
import source from "../checklist.md?raw";

const TESTS = source.trim().split("\n").slice(1).map((line) => {
  const [id, name, panel, steps, expected] = line.split("|").slice(1, -1).map((s) => s.trim());
  return { id, name, panel, steps, expected };
});

export default function Checklist() {
  const [marks, setMarks] = useState(() => JSON.parse(localStorage.getItem("checklist") || "{}"));
  useEffect(() => { localStorage.setItem("checklist", JSON.stringify(marks)); }, [marks]);
  const count = (v) => Object.values(marks).filter((m) => m === v).length;

  return (
    <>
      <h1>Checklist</h1>
      <p>{count("pass")} passed, {count("fail")} failed, of {TESTS.length}.
        <button className="btn btn-sm btn-line ms-2" onClick={() => setMarks({})}>Reset</button></p>
      {TESTS.map((t) => (
        <div className="ticket mb-3" key={t.id}>
          <div className="mono">{t.id} · {t.panel}</div>
          <strong>{t.name}</strong>
          <div>{t.steps}</div>
          <div>Expected: {t.expected}</div>
          {["pass", "fail"].map((v) => (
            <label className="form-check form-check-inline text-capitalize" key={v}>
              <input type="checkbox" className="form-check-input" checked={marks[t.id] === v}
                onChange={(e) => setMarks({ ...marks, [t.id]: e.target.checked ? v : undefined })} />
              {v}
            </label>
          ))}
        </div>
      ))}
    </>
  );
}