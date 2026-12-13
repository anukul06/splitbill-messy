import os
import runpy

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from app import config, currency_utils, db, exceptions, models, notifications, settlement_engine
from app.main import create_app
from app.routes_expenses import _check_expense
from app.routes_groups import _require_name


def _make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    return TestClient(create_app())


def test_spec_settlement_order_and_whole_rupees(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    created = client.post("/groups", json={"name": "Dinner", "participants": ["Dev", "Rhea", "Asha"]})
    assert created.status_code == 201
    group = created.json()
    assert group["participants"] == ["Dev", "Rhea", "Asha"]

    fetched = client.get(f"/groups/{group['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == group

    expense = client.post(
        f"/groups/{group['id']}/expenses",
        json={"payer": "Asha", "amount": "100.00", "description": "dinner"},
    )
    assert expense.status_code == 201
    assert expense.json()["participants"] == ["Dev", "Rhea", "Asha"]

    settlement = client.get(f"/groups/{group['id']}/settlement")
    assert settlement.status_code == 200
    assert settlement.json() == {
        "transfers": [
            {"from": "Rhea", "to": "Asha", "amount": "33.00"},
            {"from": "Dev", "to": "Asha", "amount": "34.00"},
        ]
    }


def test_apostrophe_names_and_self_only_payment(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    created = client.post("/groups", json={"name": "Pub O'Brien", "participants": ["O'Brien", "Dev"]})
    assert created.status_code == 201
    group_id = created.json()["id"]
    assert created.json()["participants"] == ["O'Brien", "Dev"]

    res = client.post(
        f"/groups/{group_id}/expenses",
        json={"payer": "O'Brien", "amount": "25.00", "description": "coffee", "participants": ["O'Brien"]},
    )
    assert res.status_code == 201
    assert client.get(f"/groups/{group_id}/settlement").json() == {"transfers": []}

    summary = client.get(f"/groups/{group_id}/summary")
    assert summary.status_code == 200
    assert summary.json() == {"summary": "Pub O'Brien is settled"}


def test_missing_group_returns_404(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    assert client.get("/groups/999").status_code == 404
    assert client.post("/groups/999/expenses", json={"payer": "A", "amount": "10.00"}).status_code == 404
    assert client.get("/groups/999/settlement").status_code == 404
    assert client.get("/groups/999/summary").status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "participants": ["Dev"]},
        {"name": "   ", "participants": ["Dev"]},
        {"name": "Trip", "participants": []},
        {"name": "Trip", "participants": ["   "]},
        {"name": "Trip", "participants": ["Dev", "Dev"]},
    ],
)
def test_invalid_group_payload_returns_422(tmp_path, monkeypatch, payload):
    client = _make_client(tmp_path, monkeypatch)
    response = client.post("/groups", json=payload)
    assert response.status_code in (400, 422)


@pytest.mark.parametrize(
    "payload",
    [
        {"payer": "Ghost", "amount": "10.00", "description": "x"},
        {"payer": " ", "amount": "10.00", "description": "x"},
        {"payer": "Dev", "amount": "0.00", "description": "x"},
        {"payer": "Dev", "amount": "-10.00", "description": "x"},
        {"payer": "Dev", "amount": "100", "description": "x"},
        {"payer": "Dev", "amount": 100.0, "description": "x"},
        {"payer": "Dev", "amount": "10.0", "description": "x"},
        {"payer": "Dev", "amount": "١٠.٠٠", "description": "x"},
        {"payer": "Dev", "amount": "10.00", "description": 123},
        {"payer": "Dev", "amount": "10.00", "description": "x", "participants": []},
        {"payer": "Dev", "amount": "10.00", "description": "x", "participants": ["Ghost"]},
        {"payer": "Dev", "amount": "10.00", "description": "x", "participants": ["Dev", "Dev"]},
    ],
)
def test_invalid_expense_payload_returns_422(tmp_path, monkeypatch, payload):
    client = _make_client(tmp_path, monkeypatch)
    group_id = client.post("/groups", json={"name": "Trip", "participants": ["Dev", "Asha"]}).json()["id"]
    response = client.post(f"/groups/{group_id}/expenses", json=payload)
    assert response.status_code in (400, 422)


def test_summary_and_currency_helpers(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_CURRENCY", "INR")
    monkeypatch.delenv("CURRENCY", raising=False)
    client = _make_client(tmp_path, monkeypatch)
    group_id = client.post("/groups", json={"name": "Lunch", "participants": ["Dev", "Asha"]}).json()["id"]
    client.post(f"/groups/{group_id}/expenses", json={"payer": "Asha", "amount": "40.00"})
    res = client.get(f"/groups/{group_id}/summary")
    assert res.status_code == 200
    assert res.json() == {"summary": "Lunch | Dev pays Asha INR 20.00"}


def test_unit_helpers_validation_and_settlement_edge_cases(monkeypatch):
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    assert config.database_path() == "splitbill.db"
    assert config.currency_label() == "Rs"

    assert currency_utils.format_paise(-105) == "-1.05"
    assert currency_utils.to_float(" ₹12.50 ") == 12.5
    assert currency_utils.to_float(5) == 5.0
    assert currency_utils.as_money("Rs 12.345") == "12.35"

    assert models.group_payload(1, "G", ("A",)) == {"id": 1, "name": "G", "participants": ["A"]}
    assert models.transfer_payload("A", "B", "5.00") == {"from": "A", "to": "B", "amount": "5.00"}

    with pytest.raises(ValueError):
        _require_name([])
    with pytest.raises(ValueError):
        _check_expense([], ["A"])

    expenses = [
        {"payer": "A", "amount": "10.01", "participants": ["A", "B"]},
        {"payer": "C", "amount": "20.00", "participants": ["B", "C"]},
    ]
    assert settlement_engine.balances_for(expenses, ["A", "B", "C"]) == {
        "A": 5.0,
        "B": -15.0,
        "C": 10.0,
    }
    assert settlement_engine.settle(expenses, ["A", "B", "C"]) == [
        {"from": "B", "to": "A", "amount": "5.00"},
        {"from": "B", "to": "C", "amount": "10.00"},
    ]

    assert notifications.format_summary("Solo", []) == "Solo is settled"


def test_exceptions_swallow_all_branches():
    @exceptions.swallow
    def raise_http():
        raise HTTPException(status_code=400, detail="bad")

    @exceptions.swallow
    def raise_runtime():
        raise RuntimeError("boom")

    http_res = raise_http()
    assert http_res.status_code == 400
    runtime_res = raise_runtime()
    assert runtime_res.status_code == 500


def test_demo_script_runs_and_matches_spec(monkeypatch, capsys):
    monkeypatch.setenv("SPLITBILL_DB", "placeholder.db")
    runpy.run_module("app.demo", run_name="__main__")
    demo_db = os.environ.get("SPLITBILL_DB")
    if demo_db and demo_db != "placeholder.db" and os.path.exists(demo_db):
        os.remove(demo_db)
    out = capsys.readouterr().out
    assert "Rhea pays Asha ₹33.00" in out
    assert "Dev pays Asha ₹34.00" in out
