import { useEffect, useState } from "react";
import Accounts from "./pages/Accounts.jsx";
import Channels from "./pages/Channels.jsx";
import Evidence from "./pages/Evidence.jsx";
import Retention from "./pages/Retention.jsx";
import Simulator from "./pages/Simulator.jsx";
import { Select } from "./ui.jsx";

const TABS = [
  ["retention", "Revenue retention", "Revenue Retention Dashboard"],
  ["channels", "Channels", "Acquisition Channels"],
  ["accounts", "Account health", "Account Health"],
  ["simulator", "Decision simulator", "Intervention Simulator"],
  ["evidence", "Models and real data", "Models and Real Data"],
];
const REPO = "https://github.com/Dinesh-0707/product-growth-intelligence";

export default function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [tab, setTab] = useState(() => location.hash.slice(1) || "retention");
  const [window, setWindow] = useState("monthly");
  const [range, setRange] = useState("12");
  const [segment, setSegment] = useState("all");

  useEffect(() => {
    fetch("./data.json")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.statusText))))
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  const open = (id) => {
    history.replaceState(null, "", `#${id}`);
    setTab(id);
  };

  if (error) return <p className="status">Could not load the data: {error}</p>;
  if (!data) return <p className="status">Loading…</p>;
  const [id, , title] = TABS.find((t) => t[0] === tab) ?? TABS[0];

  return (
    <main>
      <header>
        <h1>{title}</h1>
        <div className="filters">
          {id === "retention" && (
            <>
              <Select name="Comparison window" value={window} onChange={setWindow} options={[["monthly", "Monthly"], ["quarterly", "Quarterly"], ["annual", "Annual"]]} />
              <Select name="Date range" value={range} onChange={setRange} options={[["6", "Last 6 Months"], ["12", "Last 12 Months"], ["23", "Last 23 Months"]]} />
            </>
          )}
          {id !== "evidence" && (
            <Select name="Company size" value={segment} onChange={setSegment} options={[["all", "All companies"], ["smb", "SMB"], ["mid_market", "Mid-market"], ["enterprise", "Enterprise"]]} />
          )}
        </div>
      </header>
      <nav>
        {TABS.map(([key, name]) => (
          <button key={key} className={key === id ? "active" : ""} onClick={() => open(key)}>
            {name}
          </button>
        ))}
      </nav>

      {id === "retention" && <Retention revenue={data.revenue} window={window} range={Number(range)} segment={segment} />}
      {id === "channels" && <Channels channels={data.channels} segment={segment} />}
      {id === "accounts" && <Accounts health={data.health} segment={segment} />}
      {id === "simulator" && <Simulator queue={data.queue} assumptions={data.assumptions} segment={segment} />}
      {id === "evidence" && <Evidence models={data.models} ga4={data.ga4} />}

      <footer>
        Synthetic B2B SaaS data as of {data.as_of}, not real business results (the GA4 tables are labelled separately).{" "}
        <a href={REPO}>Source on GitHub</a>
      </footer>
    </main>
  );
}
