"""Customer health, growth and intervention dashboard.

    streamlit run dashboard/app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from dashboard import charts  # noqa: E402
from growth import config, decisions, store  # noqa: E402

st.set_page_config(page_title="Product Growth Intelligence", layout="wide")

PRETTY = {f: f.replace("_", " ").replace("api", "API").capitalize() for f in
          config.FEATURES + ["organic", "paid_search", "paid_social", "referral", "partner", "outbound"]}
PRETTY["api_access"] = "API access"


def money(value: float) -> str:
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= 1e6:
        return f"{sign}${value / 1e6:.2f}M"
    if value >= 1e4:
        return f"{sign}${value / 1e3:.0f}K"
    return f"{sign}${value:,.0f}"


def kpis(items: list[tuple[str, str]]) -> None:
    for column, (label, value) in zip(st.columns(len(items)), items):
        column.metric(label, value, border=True)


def panel(title: str, note: str | None = None):
    box = st.container(border=True)
    box.subheader(title)
    if note:
        box.caption(note)
    return box


def overview() -> None:
    k = store.metrics()["kpis"]
    kpis([("Active accounts", f"{k['accounts_active']:,}"), ("MRR", money(k["mrr"])),
          ("Activation rate", f"{k['activation_rate']:.1%}"), ("6-month retention", f"{k['retention_6m']:.1%}"),
          ("Accounts at risk", f"{k['at_risk_accounts']:,}")])
    growth = store.table("monthly_growth")
    left, right = st.columns(2)
    with left, panel("Monthly recurring revenue", "At each month end, USD"):
        figure = charts.line(growth.month, [("MRR", growth.mrr.astype(float), charts.BLUE)])
        figure.update_yaxes(tickprefix="$")
        charts.show(figure, 300)
    with right, panel("New signups and cancellations", "Accounts per month"):
        # The final month is included: the observation cutoff is its last day.
        charts.show(charts.line(growth.month, [("New", growth.new_accounts, charts.BLUE),
                                               ("Cancelled", growth.cancellations, charts.ORANGE)]), 300, legend=True)

    with panel("Cohort retention", "Share of each signup month still subscribed. Blank cells have not happened yet."):
        cohort = store.table("cohort_retention").copy()
        cohort["cohort"] = pd.to_datetime(cohort.cohort_month).dt.strftime("%b %Y")
        order = cohort.sort_values("cohort_month").cohort.unique()[-18:]
        grid = cohort.pivot(index="cohort", columns="month_number", values="retention").reindex(order).astype(float)
        figure = go.Figure(go.Heatmap(
            z=grid.values, x=[f"M{m}" for m in grid.columns], y=grid.index, colorscale=charts.SEQUENTIAL,
            texttemplate="%{z:.0%}", xgap=2, ygap=2, showscale=False, hoverongaps=False,
            hovertemplate="%{y}, %{x}: %{z:.1%}<extra></extra>"))
        figure.update_yaxes(autorange="reversed", showgrid=False)
        figure.update_xaxes(side="top", showgrid=False)
        charts.show(figure, 520)


def acquisition() -> None:
    st.markdown("**Which channels bring valuable customers?** Observed gross margin over the first 13 months "
                "divided by acquisition cost, for cohorts old enough to measure.")
    data = store.table("channel_value")
    size = st.segmented_control("Company size", ["all", "smb", "mid_market", "enterprise"], default="all",
                                format_func=lambda s: charts.LABELS.get(s, "All")) or "all"
    view = data[data.company_size == size].sort_values("value_to_cac", ascending=False)
    names = [PRETTY[c] for c in view.channel]
    left, right = st.columns(2)
    with left, panel("Value to acquisition cost", "Bars show the ratio; whiskers are 95% bootstrap intervals."):
        figure = charts.bars(names, view.value_to_cac)
        figure.update_traces(error_x=dict(type="data", symmetric=False, color=charts.INK,
                                          array=view.value_to_cac_high - view.value_to_cac,
                                          arrayminus=view.value_to_cac - view.value_to_cac_low))
        charts.show(figure)
    with right, panel("Value per account", "13-month gross margin, USD"):
        ordered = view.sort_values("value_13m", ascending=False)
        charts.show(charts.bars([PRETTY[c] for c in ordered.channel], ordered.value_13m,
                                [money(v) for v in ordered.value_13m]))
    st.dataframe(view.drop(columns="company_size"), hide_index=True, column_config={
        "activation_rate": st.column_config.NumberColumn(format="percent"),
        "retention_6m": st.column_config.NumberColumn(format="percent"),
    })
    st.info("A high ratio does not mean a channel will scale: the next dollar usually buys less than the average "
            "one, and channels attract different company sizes. Shift budget as a controlled test.")


def features() -> None:
    st.markdown("**Which behaviours and features matter, and which only look as if they do?**")
    effects = store.table("feature_effects")
    retention = effects[effects.outcome == "retained_6m"].sort_values("naive", ascending=False)
    with panel("Feature adoption and 6-month retention",
               "Difference in retention between adopters and non-adopters, in percentage points. "
               "'True effect' is known only because the data is simulated."):
        figure = go.Figure()
        names = [PRETTY[f] for f in retention.feature]
        for column, label, colour, symbol in [("naive", "Naive correlation", charts.ORANGE, "circle"),
                                              ("adjusted", "Statistically adjusted", charts.BLUE, "diamond"),
                                              ("truth", "True effect", charts.AQUA, "square")]:
            figure.add_scatter(x=retention[column], y=names, mode="markers", name=label,
                               marker=dict(size=13, color=colour, symbol=symbol, line=dict(color="white", width=2)),
                               hovertemplate="%{y}: %{x:.1%}<extra>" + label + "</extra>")
        figure.update_xaxes(tickformat="+.0%")
        figure.update_yaxes(autorange="reversed")
        charts.show(figure, 380, legend=True)
        st.warning("**Reports** is the trap: adopters retain far better, adjustment does not remove the gap, "
                   "and the true effect is zero. Engaged customers simply do both. Only a randomised test can "
                   "separate them.")
    with st.expander("All estimates (retention and expansion)"):
        st.dataframe(effects, hide_index=True)

    drivers = store.table("behaviour_drivers")
    left, right = st.columns(2)
    for column, outcome, title, note in [
        (left, "activation", "Early behaviour and activation", "First 3 days"),
        (right, "retention_6m", "Early behaviour and retention", "First 30 days"),
    ]:
        top = drivers[drivers.outcome == outcome].copy()
        top["strength"] = top.odds_ratio_per_sd - 1
        top = top.reindex(top.strength.abs().sort_values(ascending=False).index).head(8)
        with column, panel(title, f"{note}. Change in odds per standard deviation. Association, not cause."):
            figure = charts.bars([b.replace("_", " ") for b in top.behaviour], top.strength,
                                 colour=[charts.BLUE if v > 0 else charts.CRITICAL for v in top.strength])
            figure.update_xaxes(tickformat="+.0%")
            charts.show(figure)


def value_page() -> None:
    st.markdown("**Which segments are worth the most?** Predicted gross margin in months 1-12 after signup.")
    segments = store.table("clv_segments")
    with panel("Segment value against acquisition cost", "Bubble area is the number of accounts."):
        figure = go.Figure()
        for size, group in segments.groupby("company_size", sort=False):
            figure.add_scatter(
                x=group.mean_acquisition_cost, y=group.mean_clv, mode="markers", name=charts.LABELS[size],
                text=[PRETTY[c] for c in group.channel], customdata=group.accounts,
                marker=dict(size=group.accounts, sizemode="area", sizeref=segments.accounts.max() / 45 ** 2,
                            sizemin=6, color=charts.SIZE_COLOURS[size], line=dict(color="white", width=2)),
                hovertemplate="%{text}<br>Value $%{y:,.0f}<br>Cost $%{x:,.0f}<br>%{customdata:,} accounts")
        figure.update_xaxes(title="Mean acquisition cost", tickprefix="$")
        figure.update_yaxes(title="Mean predicted value (log scale)", type="log", tickprefix="$")
        charts.show(figure, 440, legend=True)
    st.dataframe(segments, hide_index=True, column_config={
        c: st.column_config.NumberColumn(format="dollar") for c in segments.columns[3:]})
    st.caption("The CI columns describe uncertainty in the segment average. The 'typical account' columns are the "
               "much wider 80% interval for a single account.")

    curves = store.table("survival_curves")
    with panel("Time to cancellation", "Share still subscribed by month after day 30. "
               "Solid: Cox model. Dotted: observed (Kaplan-Meier)."):
        figure = go.Figure()
        for size, group in curves.groupby("company_size", sort=False):
            figure.add_scatter(x=group.month, y=group.cox, name=charts.LABELS[size], mode="lines",
                               line=dict(color=charts.SIZE_COLOURS[size], width=2))
            figure.add_scatter(x=group.month, y=group.kaplan_meier, showlegend=False, mode="lines",
                               name=f"{charts.LABELS[size]} observed",
                               line=dict(color=charts.SIZE_COLOURS[size], width=2, dash="dot"))
        figure.update_yaxes(tickformat=".0%")
        figure.update_xaxes(title="Months after day 30")
        figure.update_layout(hovermode="x unified")
        charts.show(figure, 360, legend=True)


def health_page() -> None:
    health = store.table("account_health")
    kpis([("At risk", f"{(health.health == 'at_risk').sum():,}"), ("Watch", f"{(health.health == 'watch').sum():,}"),
          ("Healthy", f"{(health.health == 'healthy').sum():,}"),
          ("Expected 12-month margin at risk", money(health.margin_at_risk.sum()))])
    one, two = st.columns(2)
    bands = one.multiselect("Health", ["at_risk", "watch", "healthy"], default=["at_risk"])
    sizes = two.multiselect("Company size", list(charts.LABELS), default=list(charts.LABELS),
                            format_func=charts.LABELS.get)
    view = health[health.health.isin(bands) & health.company_size.isin(sizes)]
    view = view.sort_values("margin_at_risk", ascending=False)
    if view.empty:
        st.info("No accounts match these filters.")
        return
    st.caption("Select a row to explain it. Ordered by margin at risk.")
    shown = view[["account_id", "health", "company_size", "plan", "mrr", "churn_probability",
                  "margin_at_risk", "clv_12m", "usage_trend", "unresolved_3m"]]
    event = st.dataframe(shown, hide_index=True, height=300, on_select="rerun", selection_mode="single-row",
                         column_config={"churn_probability": st.column_config.NumberColumn("90-day churn", format="percent"),
                                        "mrr": st.column_config.NumberColumn(format="dollar"),
                                        "margin_at_risk": st.column_config.NumberColumn(format="dollar"),
                                        "clv_12m": st.column_config.NumberColumn(format="dollar")})
    row = view.iloc[event.selection.rows[0] if event.selection.rows else 0]
    drivers = pd.DataFrame(json.loads(row.drivers))
    left, right = st.columns(2)
    with left, panel(f"Why {row.account_id} scores {row.churn_probability:.0%}",
                     "SHAP values (log-odds). Red raises risk, blue lowers it. Explains the model, not the cause."):
        labels = [f"{d.feature.replace('_', ' ')} = {d.value}" for d in drivers.itertuples()]
        charts.show(charts.bars(labels, drivers.shap,
                                colour=[charts.CRITICAL if v > 0 else charts.BLUE for v in drivers.shap]), 260)
    with right, panel("Outlook"):
        st.metric("Predicted value, months 1-12 after signup", money(row.clv_12m),
                  help="Prediction made from the first 30 days.")
        st.caption(f"80% interval: {money(row.clv_low)} to {money(row.clv_high)}")
        st.caption(f"Survival from day 30: {row.survival_3m:.0%} at 3 months, {row.survival_6m:.0%} at 6, "
                   f"{row.survival_12m:.0%} at 12")
        st.write(decisions.action({"churn_probability": row.churn_probability,
                                   "risk_threshold": store.models()["churn"]["threshold"]}))


def intervention_page() -> None:
    metrics = store.metrics()
    experiment = metrics["experiment"]
    queue = store.table("intervention_queue")
    estimate, low, high = experiment["itt_retention"]
    st.markdown(f"**Guided integration setup.** In a randomised test it changed 6-month retention by "
                f"**{estimate:+.1%}** (95% CI {low:+.1%} to {high:+.1%}). Below, new signups from the last 45 days "
                "are ranked by expected value.")
    with st.container(border=True):
        st.caption("Assumptions. These are business inputs, not findings: change them.")
        a, b, c, d = st.columns(4)
        budget = a.number_input("Budget (USD)", 0, 10_000_000, 25_000, 1000)
        cost = b.slider("Cost multiplier", 0.1, 2.0, 1.0, 0.05,
                        help=f"Base cost per account: {config.INTERVENTION_COST}")
        effect = c.slider("Uplift multiplier", 0.25, 2.0, 1.0, 0.05, help="1.0 = as estimated from the experiment")
        factor = d.slider("Value of a saved account", 0.25, 2.0, config.SAVE_VALUE_FACTOR, 0.05,
                          help="Multiple of first-year gross margin run-rate")

    money_table = decisions.economics(queue, queue.uplift, cost, effect, factor)
    scored = queue.drop(columns=money_table.columns).join(money_table)
    chosen = decisions.prioritise(scored, budget)
    kpis([("Eligible signups", f"{len(scored):,}"), ("Worth targeting", f"{len(chosen):,}"),
          ("Spend", money(chosen.cost.sum())), ("Expected net value", money(chosen.expected_value.sum()))])
    if chosen.empty:
        st.warning("No account clears break-even under these assumptions. The effect may be real while the "
                   "programme is still too expensive: try a lower cost multiplier (a self-serve version).")
    else:
        columns = ["account_id", "company_size", "has_technical_admin", "initial_mrr", "uplift", "uplift_low",
                   "uplift_high", "cost", "expected_value", "return_per_dollar"]
        st.dataframe(chosen[columns], hide_index=True, column_config={
            k: st.column_config.NumberColumn(format="percent") for k in ["uplift", "uplift_low", "uplift_high"]})
        st.download_button("Download target list (CSV)", chosen[columns].to_csv(index=False), "targets.csv")

    left, right = st.columns(2)
    with left, panel("Sensitivity", "Total expected net value by cost and uplift, at the chosen account value."):
        multipliers_cost, multipliers_effect = [0.25, 0.5, 0.75, 1.0, 1.5], [0.5, 0.75, 1.0, 1.25, 1.5]
        z = []
        for m_effect in multipliers_effect:
            row = []
            for m_cost in multipliers_cost:
                t = decisions.economics(queue, queue.uplift, m_cost, m_effect, factor)
                row.append(float(t.expected_value.clip(lower=0).sum()))
            z.append(row)
        figure = go.Figure(go.Heatmap(z=z, x=[f"{m}x" for m in multipliers_cost],
                                      y=[f"{m}x" for m in multipliers_effect], colorscale=charts.SEQUENTIAL,
                                      text=[[money(v) for v in r] for r in z], texttemplate="%{text}",
                                      xgap=2, ygap=2, showscale=False))
        figure.update_xaxes(title="Cost")
        figure.update_yaxes(title="Uplift")
        charts.show(figure, 320)
    with right, panel("Experiment results by segment",
                      "Retention effect with 95% interval. Small segments are very uncertain."):
        seg = store.table("experiment_segments")
        labels = [f"{charts.LABELS[r.company_size]}, {'technical' if r.technical_admin else 'non-technical'}"
                  for r in seg.itertuples()]
        figure = go.Figure()
        figure.add_scatter(x=seg.effect, y=labels, mode="markers", name="Experiment",
                           marker=dict(size=11, color=charts.BLUE),
                           error_x=dict(type="data", symmetric=False, array=seg.high - seg.effect,
                                        arrayminus=seg.effect - seg.low, color=charts.BLUE))
        figure.add_scatter(x=seg.true_effect, y=labels, mode="markers", name="True effect (simulation only)",
                           marker=dict(size=11, color=charts.ORANGE, symbol="square"))
        figure.update_xaxes(tickformat="+.0%")
        charts.show(figure, 320, legend=True)

    n = metrics["next_experiment"]
    with panel("What to test next"):
        st.markdown(
            "1. **A low-cost, self-serve integration setup for non-technical SMB accounts.** That is where the "
            "measured effect is clearest, but the assisted version costs more than it returns.\n"
            "2. **The assisted version for non-technical mid-market accounts only**, powered for this segment.\n"
            "3. **Do not roll out to enterprise.** No evidence of benefit, and a possible harm.\n\n"
            f"Accounts needed per arm at {n['baseline_retention_6m']:.0%} baseline retention (80% power, 5% "
            f"two-sided): " + ", ".join(f"**{v:,}** to detect {k}" for k, v in n["accounts_per_arm"].items())
            + f". Recent volume is about {n['monthly_signups_recent']:.0f} signups a month across all segments, "
              "and each test needs a further 7 months to observe retention.")


def models_page() -> None:
    metrics = store.metrics()
    st.markdown("Every score below is from data the model did not train on. Full write-up: `docs/model_report.md`.")
    tabs = st.tabs(["Activation", "Churn", "Survival", "Customer value", "Uplift"])
    for tab, name in zip(tabs[:2], ["activation", "churn"]):
        with tab:
            st.dataframe(pd.DataFrame(metrics[name]["models"]).T)
            st.caption(f"Champion: {metrics[name]['champion']}")
            left, right = st.columns(2)
            with left, panel("Calibration", "Test period, by score decile"):
                charts.show(charts.calibration(store.table(f"{name}_calibration")), key=f"{name}_cal")
            with right, panel("What the model uses", "Mean absolute SHAP value"):
                top = store.table(f"{name}_importance").head(10)
                charts.show(charts.bars([f.replace("_", " ") for f in top.feature], top.mean_abs_shap),
                            key=f"{name}_imp")
    with tabs[2]:
        st.metric("Concordance index", f"{metrics['survival']['c_index']:.3f}")
        st.caption("Proportional hazards violations: "
                   + (", ".join(metrics["survival"]["proportional_hazard_violations"]) or "none"))
        charts.show(charts.calibration(store.table("survival_calibration"), "6-month survival"), key="surv")
        st.dataframe(store.table("survival_hazard_ratios"), hide_index=True)
    with tabs[3]:
        st.dataframe(pd.DataFrame(metrics["clv"]["models"]).T)
        st.caption(f"80% interval coverage on test: {metrics['clv']['interval_coverage']:.1%}")
        charts.show(charts.calibration(store.table("clv_calibration"), money=True), key="clv")
    with tabs[4]:
        st.dataframe(pd.DataFrame(metrics["uplift"]["models"]).T)
        qini = store.table("uplift_qini")
        left, right = st.columns(2)
        with left, panel("Qini curve (randomised holdout)", f"Model: {metrics['uplift']['champion']}"):
            figure = charts.line(qini.share_targeted, [("Model", qini.model, charts.BLUE),
                                                       ("Random", qini.random, charts.ORANGE)])
            figure.update_xaxes(title="Share targeted", tickformat=".0%")
            figure.update_yaxes(title="Incremental retained accounts")
            charts.show(figure, legend=True)
        with right, panel("Observed uplift by predicted quintile", "1 = highest predicted"):
            q = store.table("uplift_quintiles")
            figure = go.Figure(go.Bar(x=q.quintile, y=q.observed_uplift, marker_color=charts.BLUE,
                                      error_y=dict(type="data", symmetric=False, array=q.high - q.observed_uplift,
                                                   arrayminus=q.observed_uplift - q.low, color=charts.INK)))
            figure.update_yaxes(tickformat="+.0%")
            charts.show(figure)
        st.dataframe(store.table("policy_value"), hide_index=True)
        st.caption("Dollar value per account of each targeting policy. The intervals are wide: a few large accounts "
                   "dominate revenue, so this experiment cannot yet rank the policies on money.")


def ga4_page() -> None:
    st.markdown("**Real behavioural data**: Google Merchandise Store GA4 sample. E-commerce, not SaaS, "
                "and never mixed with the synthetic data on other pages.")
    path = config.ARTIFACTS_DIR / "ga4_metrics.json"
    if not path.exists():
        st.info("GA4 data has not been loaded. It needs your Google Cloud access:")
        st.code("gcloud auth application-default login\npython -m growth.ga4 --project YOUR_PROJECT_ID", "powershell")
        return
    metrics = json.loads(path.read_text())
    left, right = st.columns(2)
    funnel = store.table("ga4_funnel")
    with left, panel("First-session funnel", f"{metrics['users']:,} users"):
        charts.show(charts.bars(funnel.step, funnel.users, [f"{v:,}" for v in funnel.users]))
    channels = store.table("ga4_channels")
    with right, panel("14-day revenue per user by first channel", "USD"):
        figure = charts.bars(channels.channel.str.replace("_", " "), channels.revenue_per_user)
        figure.update_traces(error_x=dict(type="data", symmetric=False, color=charts.INK,
                                          array=channels.revenue_high - channels.revenue_per_user,
                                          arrayminus=channels.revenue_per_user - channels.revenue_low))
        charts.show(figure)
    st.dataframe(channels, hide_index=True)
    for target in ["returned_14d", "purchased_later_14d"]:
        st.markdown(f"**Predicting `{target}` from the first session**")
        st.dataframe(pd.DataFrame(metrics[target]).T)


PAGES = {
    "Overview": overview, "Acquisition": acquisition, "Behaviours and features": features,
    "Value and survival": value_page, "Account health": health_page, "Interventions": intervention_page,
    "Model quality": models_page, "GA4 (real data)": ga4_page,
}

st.sidebar.title("Product Growth Intelligence")
choice = st.sidebar.radio("Page", list(PAGES), label_visibility="collapsed")
st.title(choice)
if choice != "GA4 (real data)":
    st.caption(f"Synthetic B2B SaaS data, as of {config.OBSERVATION_CUTOFF}. Not real business evidence.")
try:
    PAGES[choice]()
except store.ArtifactsMissing as error:
    st.error(str(error))
