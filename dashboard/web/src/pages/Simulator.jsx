import { useState } from "react";
import { count, label, money, pct } from "../format.js";
import { Card, Table } from "../ui.jsx";

// Same arithmetic as src/growth/decisions.py (economics + prioritise).
export function prioritise(queue, a, { costX, upliftX, saveFactor, budget }) {
  let spent = 0;
  return queue
    .map((r) => {
      const value = r.initial_mrr * 12 * a.gross_margin * saveFactor;
      const cost = a.cost[r.company_size] * costX;
      return { ...r, cost, expected: r.uplift * upliftX * value - cost };
    })
    .filter((r) => r.expected > 0)
    .sort((x, y) => y.expected / y.cost - x.expected / x.cost)
    .filter((r) => (spent += r.cost) <= budget);
}

function Slider({ name, value, set, min, max, step, show }) {
  return (
    <label className="slider">
      <span>{name}<strong>{show(value)}</strong></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => set(Number(e.target.value))} />
    </label>
  );
}

export default function Simulator({ queue, assumptions, segment }) {
  const [costX, setCost] = useState(1);
  const [upliftX, setUplift] = useState(1);
  const [saveFactor, setSave] = useState(assumptions.save_value_factor);
  const [budget, setBudget] = useState(20000);

  const pool = queue.filter((r) => segment === "all" || r.company_size === segment);
  const chosen = prioritise(pool, assumptions, { costX, upliftX, saveFactor, budget });
  const spend = chosen.reduce((s, r) => s + r.cost, 0);
  const gain = chosen.reduce((s, r) => s + r.expected, 0);

  return (
    <div className="stack">
      <Card title="Should we offer guided integration setup?" note="Move the assumptions. The recommendation is only as good as they are.">
        <div className="sliders">
          <Slider name="Budget" value={budget} set={setBudget} min={0} max={20000} step={250} show={money} />
          <Slider name="Cost of the setup" value={costX} set={setCost} min={0.25} max={2} step={0.25} show={(v) => `${v}x`} />
          <Slider name="Size of the effect" value={upliftX} set={setUplift} min={0.25} max={2} step={0.25} show={(v) => `${v}x`} />
          <Slider name="Value of a saved account" value={saveFactor} set={setSave} min={0.25} max={2} step={0.25} show={(v) => `${v}x yearly margin`} />
        </div>
      </Card>
      <div className="tiles">
        <Card title="Accounts to offer it to"><p className="kpi-value">{count(chosen.length)}</p><p className="note">of {count(pool.length)} recent signups</p></Card>
        <Card title="Spend"><p className="kpi-value">{money(spend)}</p></Card>
        <Card title="Expected net value"><p className="kpi-value">{money(gain)}</p></Card>
      </div>
      <Card title="Priority list" note="Best return per dollar first (top 25 shown).">
        {chosen.length === 0 ? (
          <p>No account covers the cost under these assumptions.</p>
        ) : (
          <Table
            rows={chosen.slice(0, 25)}
            columns={[
              { title: "Account", cell: (r) => r.account_id },
              { title: "Size", cell: (r) => label(r.company_size) },
              { title: "Channel", cell: (r) => label(r.channel) },
              { title: "Starting MRR", num: true, cell: (r) => money(r.initial_mrr) },
              { title: "Retention uplift", num: true, cell: (r) => pct(r.uplift * upliftX) },
              { title: "Cost", num: true, cell: (r) => money(r.cost) },
              { title: "Expected value", num: true, cell: (r) => money(r.expected) },
            ]}
          />
        )}
      </Card>
    </div>
  );
}
