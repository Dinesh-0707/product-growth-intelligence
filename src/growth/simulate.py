"""Reproducible synthetic B2B SaaS subscription data.

EVERY OUTCOME PRODUCED HERE IS SIMULATED. Nothing is evidence about a real business.

The generator has a deliberately known causal structure so that the analysis can
be checked against the truth (see docs/synthetic_data.md):

* `intent` is an unobserved account trait. It raises feature adoption AND lowers
  churn, so it confounds naive "adopters retain better" comparisons.
* `reports` is strongly driven by intent and has NO causal effect on churn.
* `integrations`, `collaboration` and `automation` DO reduce churn.
* A randomised "guided integration setup" raises integration adoption, mostly for
  non-technical SMB and mid-market accounts, and adds friction for enterprise.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

import numpy as np
import pandas as pd

from . import config

CHANNELS = {
    # name: (share, intent shift, acquisition cost in USD)
    "organic": (0.28, 0.15, 120),
    "paid_search": (0.24, 0.00, 420),
    "paid_social": (0.18, -0.45, 300),
    "referral": (0.12, 0.45, 150),
    "partner": (0.08, 0.30, 600),
    "outbound": (0.10, 0.05, 1100),
}
SIZES = ["smb", "mid_market", "enterprise"]
SIZE_MIX = {
    "organic": [0.72, 0.23, 0.05],
    "paid_search": [0.68, 0.27, 0.05],
    "paid_social": [0.82, 0.16, 0.02],
    "referral": [0.62, 0.30, 0.08],
    "partner": [0.45, 0.38, 0.17],
    "outbound": [0.30, 0.45, 0.25],
}
INDUSTRIES = ["software", "retail", "finance", "health", "education", "other"]
PLAN_PRICE = {"starter": 15.0, "growth": 30.0, "scale": 55.0}
PLAN_MIX = {"smb": [0.70, 0.27, 0.03], "mid_market": [0.20, 0.60, 0.20], "enterprise": [0.02, 0.28, 0.70]}
PERIOD = 30  # billing period in days; no cancellation can occur before day 30

CHURN = {
    "base": -2.95,
    "intent": -0.55,
    "integrations": -0.80,
    "collaboration": -0.40,
    "automation": -0.30,
    "reports": 0.0,
    "dashboards": 0.0,
    "api_access": 0.0,
    "smb": 0.25,
    "enterprise": -0.50,
    "early_months": 0.35,
    "engagement": -0.85,
    "unresolved_ticket": 0.35,
    "enterprise_setup_friction": 0.30,
}


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def treatment_adoption_boost(size: np.ndarray, technical: np.ndarray) -> np.ndarray:
    """Log-odds lift of the guided setup on adopting integrations."""
    boost = np.where(technical, 0.35, 1.6)
    return np.where(size == "enterprise", 0.10, boost)


def adoption_probability(feature, intent, tech, seats, integrations=None, boost=0.0):
    logit = {
        "dashboards": 0.8 + 0.6 * intent,
        "reports": -0.2 + 1.3 * intent,
        "integrations": -0.9 + 0.6 * intent + 0.5 * tech + boost,
        "automation": -1.5 + 0.5 * intent + 0.6 * tech + 0.9 * (0 if integrations is None else integrations),
        "api_access": -2.0 + 1.0 * tech,
        "collaboration": -0.9 + 0.4 * intent + 0.35 * np.log(seats),
    }[feature]
    return sigmoid(logit)


def churn_logit(intent, size, adopted, month, engagement, unresolved, friction):
    logit = CHURN["base"] + CHURN["intent"] * intent + CHURN["engagement"] * engagement
    for feature, flag in adopted.items():
        logit = logit + CHURN[feature] * flag
    logit = logit + CHURN["smb"] * (size == "smb") + CHURN["enterprise"] * (size == "enterprise")
    logit = logit + CHURN["early_months"] * (month <= 3)
    logit = logit + CHURN["unresolved_ticket"] * np.minimum(unresolved, 2)
    return logit + CHURN["enterprise_setup_friction"] * friction


@dataclass
class SimulationResult:
    tables: dict[str, pd.DataFrame]
    truth_accounts: pd.DataFrame
    truth_feature_effects: pd.DataFrame


def _account_profiles(n: int, rng: np.random.Generator) -> pd.DataFrame:
    start = pd.Timestamp(config.SIM_START)
    days = (pd.Timestamp(config.OBSERVATION_CUTOFF) - start).days
    # Acquisition volume grows over time.
    weights = np.linspace(1.0, 1.8, days + 1)
    offsets = np.sort(rng.choice(days + 1, size=n, p=weights / weights.sum()))
    names = list(CHANNELS)
    channel = rng.choice(names, size=n, p=[CHANNELS[c][0] for c in names])
    size = np.array([rng.choice(SIZES, p=SIZE_MIX[c]) for c in channel])
    seats = np.where(
        size == "smb",
        1 + rng.poisson(3, n),
        np.where(size == "mid_market", 8 + rng.poisson(14, n), 40 + rng.poisson(60, n)),
    )
    plan = np.array([rng.choice(list(PLAN_PRICE), p=PLAN_MIX[s]) for s in size])
    intent = rng.normal([CHANNELS[c][1] for c in channel], 1.0)
    tech = rng.normal(0, 1, n)
    signup = start + pd.to_timedelta(offsets, unit="D")
    in_experiment = (signup >= config.EXPERIMENT_START) & (signup <= config.EXPERIMENT_END)
    arm = np.where(in_experiment, rng.choice(["control", "guided_setup"], size=n), "")
    return pd.DataFrame(
        {
            "account_id": [f"A{i:06d}" for i in range(1, n + 1)],
            "signup_date": signup,
            "channel": channel,
            "company_size": size,
            "industry": rng.choice(INDUSTRIES, size=n, p=[0.28, 0.18, 0.15, 0.13, 0.10, 0.16]),
            "initial_plan": plan,
            "initial_seats": seats,
            "has_technical_admin": (tech + rng.normal(0, 0.5, n)) > 0.3,
            "acquisition_cost": np.round(
                [CHANNELS[c][2] for c in channel] * rng.lognormal(0, 0.25, n), 2
            ),
            "intent": intent,
            "tech": tech,
            "arm": arm,
        }
    )


def _expected_retention(p: pd.DataFrame, rng, force: dict | None = None, treated=None, draws=60):
    """Monte Carlo P(no cancellation in billing months 1-6) under an intervention.

    `force` sets features by do-operator; `treated` sets the experiment arm.
    Used only to build ground truth for evaluating the causal methods.
    """
    force = force or {}
    n = len(p)
    size = np.repeat(p.company_size.to_numpy()[None, :], draws, axis=0)
    intent = np.repeat(p.intent.to_numpy()[None, :], draws, axis=0)
    tech = p.tech.to_numpy()[None, :]
    seats = p.initial_seats.to_numpy()[None, :]
    technical = p.has_technical_admin.to_numpy()[None, :]
    is_treated = np.zeros(n, bool) if treated is None else np.full(n, treated)
    boost = treatment_adoption_boost(p.company_size.to_numpy(), technical[0]) * is_treated

    adopted = {}
    for f in config.FEATURES:
        u = rng.random((draws, n))
        if f in force:
            adopted[f] = np.full((draws, n), force[f])
            continue
        prob = adoption_probability(
            f, intent, tech, seats, adopted.get("integrations"), boost if f == "integrations" else 0.0
        )
        adopted[f] = u < prob

    friction = (size == "enterprise") & is_treated[None, :]
    engagement = 0.4 * intent + rng.normal(0, 0.6, (draws, n))
    alive = np.ones((draws, n))
    for month in range(1, 7):
        engagement = 0.75 * engagement + 0.1 * intent + rng.normal(0, 0.4, (draws, n))
        unresolved = rng.binomial(rng.poisson(0.35, (draws, n)), 0.15)
        h = sigmoid(churn_logit(intent, size, adopted, month, engagement, unresolved, friction))
        alive *= 1 - h
    return alive.mean(axis=0)


def simulate(n_accounts: int = config.N_ACCOUNTS, seed: int = config.SEED) -> SimulationResult:
    rng = np.random.default_rng(seed)
    cutoff = pd.Timestamp(config.OBSERVATION_CUTOFF).to_pydatetime()
    profiles = _account_profiles(n_accounts, rng)

    users, events, invoices, tickets, cancels, changes, assignments = [], [], [], [], [], [], []
    user_seq = ticket_seq = invoice_seq = 0

    for row in profiles.itertuples(index=False):
        signup = row.signup_date.to_pydatetime()
        size, intent, tech = row.company_size, row.intent, row.tech
        treated = row.arm == "guided_setup"
        if row.arm:
            assignments.append((row.account_id, "guided_integration_setup", row.arm, signup))

        boost = float(treatment_adoption_boost(np.array(size), np.array(row.has_technical_admin))) * treated
        adopted = {}
        for f in config.FEATURES:
            prob = adoption_probability(f, intent, tech, row.initial_seats, adopted.get("integrations"), boost)
            adopted[f] = bool(rng.random() < prob)
        friction = treated and size == "enterprise"
        engagement = 0.4 * intent + rng.normal(0, 0.6)

        # Users. Collaboration and intent bring more teammates in early.
        n_users = int(min(row.initial_seats, 15, 1 + rng.poisson(max(0.4, 1.2 + 0.6 * intent + adopted["collaboration"]))))
        account_users = []
        for k in range(n_users):
            user_seq += 1
            created = signup + timedelta(days=0 if k == 0 else int(min(rng.geometric(0.18) - 1, 45)))
            if created <= cutoff:
                account_users.append((f"U{user_seq:07d}", created))
                users.append((f"U{user_seq:07d}", row.account_id, created, "admin" if k == 0 else "member"))

        def log_event(day: int, feature: str, intensity: float):
            date = signup + timedelta(days=int(day))
            if date > cutoff:
                return
            eligible = [u for u, created in account_users if created <= date]
            user = eligible[rng.integers(len(eligible))]
            events.append((row.account_id, user, date, feature, 1 + int(rng.poisson(intensity))))

        # First 30 days: daily activity, plus the first use of every adopted feature.
        used = [f for f in config.FEATURES if adopted[f]]
        p_active = sigmoid(-1.35 + 0.75 * engagement + 0.35 * intent)
        for f in used:
            first = 0 if rng.random() < 0.35 else int(min(rng.geometric(0.2), 29))
            log_event(first, f, 3)
        for day in range(PERIOD):
            if day == 0 or rng.random() < p_active * (1.0 if day < 14 else 0.75):
                for _ in range(1 + rng.poisson(0.7)):
                    log_event(day, used[rng.integers(len(used))] if used else "dashboards", 2)

        # Billing months.
        seats, plan = int(row.initial_seats), row.initial_plan
        month = 0
        while True:
            start = signup + timedelta(days=PERIOD * month)
            if start > cutoff:
                break
            invoice_seq += 1
            status = "failed" if rng.random() < 0.02 else "paid"
            invoices.append((f"I{invoice_seq:08d}", row.account_id, start, plan, seats,
                             round(seats * PLAN_PRICE[plan], 2), status))

            if month > 0:
                engagement = 0.75 * engagement + 0.1 * intent + rng.normal(0, 0.4)

            n_tickets = rng.poisson(0.45 if month == 0 else 0.30)
            unresolved = 0
            for _ in range(n_tickets):
                ticket_seq += 1
                day = start + timedelta(days=int(rng.integers(PERIOD)))
                resolved = bool(rng.random() < 0.85)
                unresolved += not resolved
                if day <= cutoff:
                    category = rng.choice(["bug", "how_to", "billing", "integration"], p=[0.3, 0.4, 0.15, 0.15])
                    tickets.append((f"T{ticket_seq:07d}", row.account_id, day, category, resolved,
                                    round(float(rng.lognormal(2.2, 0.8)), 1)))

            cancels_now = month > 0 and rng.random() < sigmoid(
                churn_logit(intent, size, adopted, month, engagement, unresolved, friction)
            )
            cancel_day = int(rng.integers(PERIOD)) if cancels_now else None

            if month > 0:
                n_rows = rng.poisson(min(25.0, 5.0 * np.exp(0.6 * engagement)))
                last_day = cancel_day if cancels_now else PERIOD - 1
                for _ in range(n_rows):
                    feature = used[rng.integers(len(used))] if used else "dashboards"
                    log_event(PERIOD * month + rng.integers(last_day + 1), feature, 2)

            if cancels_now:
                date = start + timedelta(days=cancel_day)
                if date <= cutoff:
                    reason = rng.choice(["price", "missing_feature", "low_usage", "competitor", "support"],
                                        p=[0.22, 0.18, 0.35, 0.15, 0.10])
                    cancels.append((row.account_id, date, reason))
                break

            # Expansion takes effect from the next invoice.
            p_expand = sigmoid(-4.1 + 0.45 * intent + 0.9 * adopted["automation"]
                               + 0.45 * adopted["collaboration"] + 0.3 * adopted["api_access"] + 0.4 * engagement)
            change_date = start + timedelta(days=PERIOD)
            if month > 0 and change_date <= cutoff and rng.random() < p_expand:
                old_plan, old_seats = plan, seats
                if plan != "scale" and rng.random() < 0.25:
                    plan = "growth" if plan == "starter" else "scale"
                else:
                    seats += max(1, int(np.ceil(seats * rng.uniform(0.1, 0.35))))
                changes.append((row.account_id, change_date, old_plan, plan, old_seats, seats))
            month += 1

    accounts = profiles.drop(columns=["intent", "tech", "arm"]).copy()
    # Inject realistic messiness for the staging models to clean.
    messy = rng.random(len(accounts))
    accounts.loc[messy < 0.02, "channel"] = accounts.loc[messy < 0.02, "channel"].str.title()
    accounts.loc[messy > 0.97, "industry"] = None

    events_df = pd.DataFrame(events, columns=["account_id", "user_id", "event_date", "feature", "event_count"])
    events_df.insert(0, "event_id", [f"E{i:09d}" for i in range(1, len(events_df) + 1)])
    duplicates = events_df.sample(frac=0.005, random_state=seed)
    events_df = pd.concat([events_df, duplicates], ignore_index=True)

    tables = {
        "accounts": accounts,
        "users": pd.DataFrame(users, columns=["user_id", "account_id", "created_date", "role"]),
        "feature_events": events_df,
        "plans": pd.DataFrame({"plan": list(PLAN_PRICE), "price_per_seat": list(PLAN_PRICE.values())}),
        "plan_changes": pd.DataFrame(changes, columns=["account_id", "change_date", "old_plan", "new_plan", "old_seats", "new_seats"]),
        "invoices": pd.DataFrame(invoices, columns=["invoice_id", "account_id", "invoice_date", "plan", "seats", "amount", "status"]),
        "support_tickets": pd.DataFrame(tickets, columns=["ticket_id", "account_id", "opened_date", "category", "resolved", "hours_to_response"]),
        "cancellations": pd.DataFrame(cancels, columns=["account_id", "cancelled_date", "reason"]),
        "experiment_assignments": pd.DataFrame(assignments, columns=["account_id", "experiment", "arm", "assigned_date"]),
    }

    truth_rng = np.random.default_rng(seed + 1)
    control = _expected_retention(profiles, np.random.default_rng(seed + 2), treated=False)
    guided = _expected_retention(profiles, np.random.default_rng(seed + 2), treated=True)
    truth_accounts = pd.DataFrame(
        {
            "account_id": profiles.account_id,
            "latent_intent": profiles.intent,
            "retention_6m_control": control,
            "retention_6m_guided": guided,
            "true_uplift": guided - control,
        }
    )
    effects = []
    for f in config.FEATURES:
        state = truth_rng.integers(1 << 30)
        on = _expected_retention(profiles, np.random.default_rng(state), force={f: True})
        off = _expected_retention(profiles, np.random.default_rng(state), force={f: False})
        effects.append((f, float((on - off).mean())))
    truth_effects = pd.DataFrame(effects, columns=["feature", "true_effect_retention_6m"])
    return SimulationResult(tables, truth_accounts, truth_effects)


def write(result: SimulationResult) -> None:
    raw = config.DATA_DIR / "raw"
    truth = config.DATA_DIR / "ground_truth"
    raw.mkdir(parents=True, exist_ok=True)
    truth.mkdir(parents=True, exist_ok=True)
    for name, frame in result.tables.items():
        frame.to_parquet(raw / f"{name}.parquet", index=False)
    result.truth_accounts.to_parquet(truth / "accounts.parquet", index=False)
    result.truth_feature_effects.to_csv(truth / "feature_effects.csv", index=False)


if __name__ == "__main__":
    out = simulate()
    write(out)
    for name, frame in out.tables.items():
        print(f"{name:24s}{len(frame):>10,}")
    print(out.truth_feature_effects.to_string(index=False))
