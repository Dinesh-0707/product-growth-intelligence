import { Bar, BarChart, ErrorBar, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { COLORS, count, label, money, pct } from "../format.js";
import { Card, Table } from "../ui.jsx";

export default function Channels({ channels, segment }) {
  const rows = channels
    .filter((c) => c.company_size === segment)
    .sort((a, b) => b.value_to_cac - a.value_to_cac)
    .map((c) => ({
      ...c,
      name: label(c.channel),
      range: [c.value_to_cac - c.value_to_cac_low, c.value_to_cac_high - c.value_to_cac],
    }));

  return (
    <div className="stack">
      <Card
        title="Which channels bring valuable customers?"
        note="Observed 13-month margin divided by acquisition cost, with 95% intervals. These are averages: the next dollar usually buys less."
      >
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={rows} layout="vertical" margin={{ left: 20, right: 20 }}>
            <XAxis type="number" tick={{ fontSize: 12, fill: COLORS.ink }} />
            <YAxis type="category" dataKey="name" width={90} tick={{ fontSize: 13, fill: COLORS.ink }} tickLine={false} />
            <Tooltip formatter={(v) => [`${v.toFixed(1)}x`, "Value / cost"]} cursor={{ fill: "#f2f4f8" }} />
            <Bar dataKey="value_to_cac" fill={COLORS.blue} radius={[0, 4, 4, 0]} barSize={20} isAnimationActive={false}>
              <ErrorBar dataKey="range" direction="x" stroke="#26344f" width={4} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Card>
      <Card title="Channel detail">
        <Table
          rows={rows}
          columns={[
            { title: "Channel", cell: (r) => r.name },
            { title: "Accounts", num: true, cell: (r) => count(r.accounts) },
            { title: "Activation", num: true, cell: (r) => pct(r.activation_rate) },
            { title: "6-month retention", num: true, cell: (r) => pct(r.retention_6m) },
            { title: "13-month margin", num: true, cell: (r) => money(r.value_13m) },
            { title: "Acquisition cost", num: true, cell: (r) => money(r.acquisition_cost) },
            { title: "Value / cost", num: true, cell: (r) => `${r.value_to_cac.toFixed(1)}x` },
          ]}
        />
      </Card>
    </div>
  );
}
