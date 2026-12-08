"""API and dashboard tests. Skipped until the pipeline has produced artifacts."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from api.main import app
from growth import config, store

pytestmark = pytest.mark.skipif(not (config.ARTIFACTS_DIR / "metrics.json").exists(),
                                reason="run `python -m growth.pipeline` first")
client = TestClient(app)
DASHBOARD = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")


def test_account_endpoint_explains_a_prediction():
    top = client.get("/accounts", params={"limit": 1}).json()[0]
    body = client.get(f"/accounts/{top['account_id']}").json()
    assert 0 <= body["health"]["churn_probability"] <= 1
    assert body["churn_drivers"] and body["recommended_action"]


def test_new_signup_in_queue_gets_onboarding_block():
    account_id = store.table("intervention_queue").account_id.iloc[0]
    body = client.get(f"/accounts/{account_id}").json()
    assert "expected_value" in body["onboarding"]


def test_unknown_account_is_404():
    assert client.get("/accounts/nope").status_code == 404


def test_uplift_prediction_and_validation():
    payload = {"company_size": "smb", "channel": "organic", "initial_plan": "starter",
               "initial_seats": 4, "has_technical_admin": False}
    body = client.post("/predict/uplift", json=payload).json()
    assert body["uplift_low"] <= body["uplift_high"]
    assert client.post("/predict/uplift", json={**payload, "initial_seats": 0}).status_code == 422


def test_budget_is_respected():
    body = client.get("/interventions", params={"budget": 500}).json()
    assert body["spend"] <= 500


@pytest.mark.parametrize("page", ["Overview", "Acquisition", "Behaviours and features", "Value and survival",
                                  "Account health", "Interventions", "Model quality", "GA4 (real data)"])
def test_dashboard_page_renders(page):
    at = AppTest.from_file(DASHBOARD, default_timeout=120).run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, [e.message for e in at.exception]
    assert not at.error
