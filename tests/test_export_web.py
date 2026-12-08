import pandas as pd

from growth.export_web import movement


def snapshot(rows):
    frame = pd.DataFrame(rows, columns=["account_id", "plan", "seats", "amount", "signup_date"])
    frame["signup_date"] = pd.to_datetime(frame.signup_date)
    return frame.set_index("account_id")


def test_movement_reconciles_start_to_end():
    before = snapshot([("a", "starter", 2, 30.0, "2026-01-01"), ("b", "growth", 1, 30.0, "2026-01-01")])
    # a upgrades and adds a seat, b cancels, c is new
    after = snapshot([("a", "growth", 3, 90.0, "2026-01-01"), ("c", "starter", 1, 15.0, "2026-02-10")])
    m = movement(before, after, pd.Timestamp("2026-01-31"))

    assert (m["churned_mrr"], m["churned_accounts"], m["new_mrr"]) == (30.0, 1, 15.0)
    assert (m["seat_mrr"], m["upgrade_mrr"]) == (15.0, 45.0)
    assert m["retained_mrr"] == m["start_mrr"] - m["churned_mrr"]
    assert m["retained_mrr"] + m["seat_mrr"] + m["upgrade_mrr"] + m["new_mrr"] == m["end_mrr"]
