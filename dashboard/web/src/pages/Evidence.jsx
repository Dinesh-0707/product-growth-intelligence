import { count, label, pct } from "../format.js";
import { Card, Table } from "../ui.jsx";

export default function Evidence({ models, ga4 }) {
  const rows = Object.entries(models).flatMap(([task, m]) =>
    Object.entries(m.models).map(([model, s]) => ({ task, model, ...s })),
  );
  return (
    <div className="stack">
      <Card title="Baseline against advanced model" note="Scored on later accounts the models never saw (synthetic data).">
        <Table
          rows={rows}
          columns={[
            { title: "Prediction", cell: (r) => label(r.task) },
            { title: "Model", cell: (r) => label(r.model) },
            { title: "ROC AUC", num: true, cell: (r) => r.roc_auc.toFixed(3) },
            { title: "PR AUC", num: true, cell: (r) => r.pr_auc.toFixed(3) },
            { title: "Brier (lower is better)", num: true, cell: (r) => r.brier.toFixed(3) },
          ]}
        />
      </Card>
      {ga4 && (
        <>
          <Card
            title="Real data: Google's GA4 e-commerce sample"
            note={`Obfuscated web-shop data, not SaaS, and never mixed with the figures on other tabs. ${count(ga4.metrics.users)} users.`}
          >
            <Table
              rows={ga4.funnel}
              columns={[
                { title: "First-session step", cell: (r) => label(r.step) },
                { title: "Users", num: true, cell: (r) => count(r.users) },
                { title: "Share", num: true, cell: (r) => pct(r.users / ga4.funnel[0].users) },
              ]}
            />
          </Card>
          <Card title="GA4 channels" note="The revenue intervals overlap: there is no clear winner.">
            <Table
              rows={ga4.channels}
              columns={[
                { title: "Channel", cell: (r) => label(r.channel) },
                { title: "Users", num: true, cell: (r) => count(r.users) },
                { title: "Returned in 14 days", num: true, cell: (r) => pct(r.return_rate) },
                { title: "Revenue per user (95% interval)", num: true, cell: (r) => `$${r.revenue_per_user.toFixed(2)} ($${r.revenue_low.toFixed(2)} to $${r.revenue_high.toFixed(2)})` },
              ]}
            />
          </Card>
        </>
      )}
    </div>
  );
}
