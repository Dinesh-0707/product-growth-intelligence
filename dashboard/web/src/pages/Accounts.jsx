import { useState } from "react";
import { count, label, money, pct } from "../format.js";
import { Card, Table } from "../ui.jsx";

export default function Accounts({ health, segment }) {
  const rows = health.top.filter((r) => segment === "all" || r.company_size === segment);
  const [picked, setPicked] = useState(null);
  const selected = rows.includes(picked) ? picked : rows[0];

  return (
    <div className="stack">
      <div className="tiles">
        {["at_risk", "watch", "healthy"].map((band) => (
          <Card key={band} title={label(band)}>
            <p className="kpi-value">{count(health.counts[band] ?? 0)}</p>
            <p className="note">active accounts, all sizes</p>
          </Card>
        ))}
      </div>
      <div className="split">
        <Card title="Accounts with the most margin at risk" note="From the 100 highest across all sizes. Select a row to see why.">
          <Table
            rows={rows}
            selected={selected}
            onRow={setPicked}
            columns={[
              { title: "Account", cell: (r) => <button className="link">{r.account_id}</button> },
              { title: "Size", cell: (r) => label(r.company_size) },
              { title: "MRR", num: true, cell: (r) => money(r.mrr) },
              { title: "Cancel risk (90d)", num: true, cell: (r) => pct(r.churn_probability, 0) },
              { title: "Margin at risk", num: true, cell: (r) => money(r.margin_at_risk) },
            ]}
          />
        </Card>
        {selected && (
          <Card
            title={`Why ${selected.account_id}?`}
            note="SHAP drivers of the churn model. They explain the prediction; they are not proof of what causes cancellation."
          >
            <ul className="drivers">
              {selected.drivers.map((d) => (
                <li key={d.feature}>
                  <span>{label(d.feature)}: <strong>{String(d.value)}</strong></span>
                  <span className={d.shap > 0 ? "bad" : "good"}>{d.shap > 0 ? "▲ raises risk" : "▼ lowers risk"}</span>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </div>
  );
}
