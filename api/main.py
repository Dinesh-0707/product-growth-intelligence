"""Customer-level prediction API.

    uvicorn api.main:app --reload      (docs at http://127.0.0.1:8000/docs)

Serves predictions from SYNTHETIC data. There is no authentication; keep it local.
"""
from __future__ import annotations

import json
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from growth import config, decisions, store
from growth.modeling import uplift

app = FastAPI(title="Product Growth Intelligence", version="1.0.0",
              description="Account health, value and intervention recommendations (synthetic data).")


@app.exception_handler(store.ArtifactsMissing)
def artifacts_missing(_, error):
    return JSONResponse(status_code=503, content={"detail": str(error)})


def _records(frame: pd.DataFrame) -> list[dict]:
    return json.loads(frame.to_json(orient="records", date_format="iso"))


class Signup(BaseModel):
    company_size: Literal["smb", "mid_market", "enterprise"]
    channel: Literal["organic", "paid_search", "paid_social", "referral", "partner", "outbound"]
    industry: Literal["software", "retail", "finance", "health", "education", "other", "unknown"] = "unknown"
    initial_plan: Literal["starter", "growth", "scale"]
    initial_seats: int = Field(ge=1, le=5000)
    has_technical_admin: bool


PRICES = {"starter": 15.0, "growth": 30.0, "scale": 55.0}


@app.get("/health")
def health():
    return {"status": "ok", "data": "synthetic", "observation_cutoff": store.metrics()["observation_cutoff"]}


@app.get("/accounts")
def accounts(health_band: Literal["at_risk", "watch", "healthy"] | None = None,
             limit: int = Query(20, ge=1, le=500)):
    """Active accounts ordered by margin at risk."""
    frame = store.table("account_health")
    if health_band:
        frame = frame[frame.health == health_band]
    frame = frame.sort_values("margin_at_risk", ascending=False).head(limit)
    return _records(frame.drop(columns="drivers"))


@app.get("/accounts/{account_id}")
def account(account_id: str):
    """Churn risk, SHAP drivers, value, survival and recommended action for one account."""
    current = store.table("account_health")
    queue = store.table("intervention_queue")
    health_row = current[current.account_id == account_id]
    queue_row = queue[queue.account_id == account_id]
    if health_row.empty and queue_row.empty:
        raise HTTPException(404, "Account is not active or does not exist.")

    response: dict = {"account_id": account_id}
    facts: dict = {}
    if not health_row.empty:
        record = _records(health_row)[0]
        drivers = json.loads(record.pop("drivers"))
        record.pop("account_id")
        response["health"] = record
        response["churn_drivers"] = drivers
        facts.update(churn_probability=record["churn_probability"],
                     risk_threshold=store.models()["churn"]["threshold"])
    if not queue_row.empty:
        record = _records(queue_row)[0]
        response["onboarding"] = {k: record[k] for k in
                                  ["activation_probability", "uplift", "uplift_low", "uplift_high",
                                   "value_if_saved", "cost", "expected_value"]}
        facts["expected_value"] = record["expected_value"]
    response["recommended_action"] = decisions.action(facts)
    return response


@app.post("/predict/uplift")
def predict_uplift(signup: Signup):
    """Score a new signup for the guided integration setup."""
    frame = pd.DataFrame([signup.model_dump()])
    frame["initial_mrr"] = PRICES[signup.initial_plan] * signup.initial_seats
    scored = uplift.predict(store.models()["uplift"], frame)
    money = decisions.economics(frame, scored.uplift)
    result = {**scored.iloc[0].to_dict(), **money.iloc[0].to_dict()}
    result["recommended_action"] = decisions.action(result)
    return {k: (round(float(v), 4) if k != "recommended_action" else v) for k, v in result.items()}


@app.get("/interventions")
def interventions(budget: float | None = Query(None, ge=0), limit: int = Query(50, ge=1, le=1000)):
    """New signups worth offering guided setup, best return per dollar first."""
    chosen = decisions.prioritise(store.table("intervention_queue"), budget)
    return {
        "accounts_selected": int(len(chosen)),
        "spend": round(float(chosen.cost.sum()), 2),
        "expected_value": round(float(chosen.expected_value.sum()), 2),
        "assumptions": {"gross_margin": config.GROSS_MARGIN, "save_value_factor": config.SAVE_VALUE_FACTOR,
                        "cost_per_account": config.INTERVENTION_COST},
        "accounts": _records(chosen.head(limit)),
    }
