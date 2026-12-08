import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { COLORS, count, label, money, monthLabel, pct } from "../format.js";
import { Card } from "../ui.jsx";

const expansion = (r) => r.upgrade_mrr + r.seat_mrr;
const nrr = (r) => (r.retained_mrr + expansion(r)) / r.start_mrr;
const churn = (r) => r.churned_accounts / r.start_accounts;

// Arrow shows direction of the change; colour shows whether that change is good.
function Delta({ value, text, goodWhenUp = true, since }) {
  const up = value >= 0;
  return (
    <p className="delta">
      <span className={up === goodWhenUp ? "good" : "bad"}>
        {up ? "▲" : "▼"} {text}
      </span>{" "}
      {since}
    </p>
  );
}

function Trend({ data, dataKey, name, color, domain }) {
  return (
    <div>
      <p className="series-name">
        <span style={{ background: color }} /> {name}
      </p>
      <ResponsiveContainer width="100%" height={215}>
        <AreaChart data={data} margin={{ top: 6, right: 12, bottom: 0, left: 0 }} syncId="retention">
          <CartesianGrid stroke={COLORS.grid} strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="month" tickFormatter={monthLabel} tick={{ fontSize: 12, fill: COLORS.ink }} tickLine={false} />
          <YAxis domain={domain} tickFormatter={(v) => `${+(v * 100).toFixed(1)}%`} tick={{ fontSize: 12, fill: COLORS.ink }} axisLine={false} tickLine={false} width={44} />
          <Tooltip formatter={(v) => [pct(v), name]} labelFormatter={monthLabel} />
          <Area dataKey={dataKey} stroke={color} strokeWidth={2} fill={color} fillOpacity={0.08} dot={{ r: 3, fill: "#fff" }} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

function Bars({ rows }) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  const total = rows.reduce((s, r) => s + r.value, 0) || 1;
  return rows.map((r) => (
    <div className="hbar" key={r.name}>
      <div className="hbar-head">
        <span>{r.name}</span>
        <strong>{money(r.value)}</strong>
      </div>
      <div className="hbar-track" title={`${pct(r.value / total, 0)} of expansion`}>
        <div style={{ width: `${(r.value / max) * 100}%` }} />
      </div>
    </div>
  ));
}

export default function Retention({ revenue, window, range, segment }) {
  const series = revenue[segment][window];
  const shown = series.slice(-range);
  const now = series.at(-1);
  const before = series.at(-2);
  const prior = `from ${monthLabel(before.month)}`;
  const period = { monthly: "last month", quarterly: "last 3 months", annual: "last 12 months" }[window];
  const trend = shown.map((r) => ({ month: r.month, nrr: nrr(r), churn: churn(r) }));

  const sizes = ["smb", "mid_market", "enterprise"].map((s) => ({
    name: label(s),
    value: expansion(revenue[s][window].at(-1)),
  }));

  const breakdown = [
    { name: "Retained", value: now.retained_mrr, color: COLORS.blue },
    { name: "New", value: now.new_mrr, color: COLORS.light },
    { name: "Expansion", value: expansion(now), color: COLORS.light },
    { name: "Churn loss", value: now.churned_mrr, color: COLORS.red },
  ];

  return (
    <div className="retention">
      <Card className="hero" title="Net Revenue Retention (NRR)">
        <p className="hero-value">{pct(nrr(now))}</p>
        <Delta value={nrr(now) - nrr(before)} text={`${((nrr(now) - nrr(before)) * 100).toFixed(1)} pts`} since={prior} />
      </Card>
      <Card className="kpi k1" title="Churn Rate">
        <p className="kpi-value">{pct(churn(now))}</p>
        <Delta value={churn(now) - churn(before)} text={`${(Math.abs(churn(now) - churn(before)) * 100).toFixed(1)} pts`} goodWhenUp={false} />
        <p className="note">{count(now.churned_accounts)} accounts, {period}</p>
      </Card>
      <Card className="kpi k2" title="Expansion Revenue">
        <p className="kpi-value">{money(expansion(now))}</p>
        <Delta value={expansion(now) - expansion(before)} text={pct(Math.abs(expansion(now) / expansion(before) - 1), 0)} />
        <p className="note">MRR added, {period}</p>
      </Card>
      <Card className="kpi k3" title="Churned Revenue">
        <p className="kpi-value">{money(now.churned_mrr)}</p>
        <Delta value={now.churned_mrr - before.churned_mrr} text={pct(Math.abs(now.churned_mrr / before.churned_mrr - 1), 0)} goodWhenUp={false} />
        <p className="note">MRR lost, {period}</p>
      </Card>

      <Card className="trends" title="Revenue Retention Trends">
        <Trend data={trend} dataKey="nrr" name="NRR %" color={COLORS.blue} domain={[(min) => Math.floor(min * 20) / 20, (max) => Math.ceil(max * 20) / 20]} />
        <Trend data={trend} dataKey="churn" name="Churn rate %" color="#8a93a6" domain={[0, (max) => Math.ceil(max * 20) / 20]} />
      </Card>

      <Card className="expansion" title="Customer Expansion">
        <p className="group">By type</p>
        <Bars rows={[{ name: "Added seats", value: now.seat_mrr }, { name: "Plan upgrades", value: now.upgrade_mrr }]} />
        {segment === "all" && (
          <>
            <p className="group">By company size</p>
            <Bars rows={sizes} />
          </>
        )}
      </Card>

      <Card className="breakdown" title="Revenue Breakdown">
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={breakdown} margin={{ top: 22, right: 4, bottom: 0, left: 4 }}>
            <XAxis dataKey="name" tick={{ fontSize: 12, fill: COLORS.ink }} tickLine={false} interval={0} />
            <YAxis hide />
            <Tooltip formatter={(v) => [money(v), "MRR"]} cursor={{ fill: "#f2f4f8" }} />
            <Bar dataKey="value" radius={[4, 4, 0, 0]} minPointSize={3} isAnimationActive={false}>
              {breakdown.map((b) => (
                <Cell key={b.name} fill={b.color} />
              ))}
              <LabelList dataKey="value" position="top" formatter={money} style={{ fontSize: 12, fill: "#26344f" }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Card>

      <Card className="mrr">
        <div>
          <span className="mrr-title">Monthly Recurring Revenue</span>
          <strong className="mrr-value">{money(now.end_mrr)}</strong>
        </div>
        <dl>
          <div><dt>Logo retention</dt><dd>{pct(1 - churn(now), 0)}</dd></div>
          <div><dt>New MRR</dt><dd className="good">+{money(now.new_mrr)}</dd></div>
          <div><dt>Expansion MRR</dt><dd className="good">+{money(expansion(now))}</dd></div>
          <div><dt>Churn MRR</dt><dd className="bad">-{money(now.churned_mrr)}</dd></div>
        </dl>
      </Card>
    </div>
  );
}
