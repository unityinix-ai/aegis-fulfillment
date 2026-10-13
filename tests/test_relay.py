"""Tests for the fulfillment relay. Aurora and mail are faked; the ping
contract, validation, dedup, and refund->revoke flows are exercised for real.
"""
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["FULFILLMENT_DB"] = ":memory:"
os.environ["PING_PATH_TOKEN"] = "test_token_abc"

import config  # noqa: E402  (reads env at import; set above first)
import relay  # noqa: E402
from store import Store  # noqa: E402

TOKEN = "test_token_abc"
PING = f"/gumroad/ping/{TOKEN}"


def _sale_form(**over):
    form = {
        "sale_id": "sale_1",
        "resource_name": "sale",
        "product_permalink": "ymydex",
        "product_name": "Aegis Swarm Core — Monthly License",
        "price": "2900",
        "email": "buyer@example.com",
        "subscription_id": "sub_1",
        "recurrence": "monthly",
    }
    form.update(over)
    return form


@pytest.fixture()
def client(monkeypatch):
    issued = []
    revoked = []
    sent = []

    def fake_issue(email, tier):
        issued.append((email, tier))
        return {"api_key": "aurora_live_testkey1", "token": "jwt.test.token",
                "license": "COMMERCIAL v1.0", "price_usd": 29, "term_days": 30}

    def fake_revoke(api_key):
        revoked.append(api_key)
        return {"status": "revoked"}

    class FakeMailer:
        def send_license(self, to, api_key, token, tier):
            sent.append((to, api_key, token, tier))
            return "sent"

    monkeypatch.setattr(relay.app.state, "issue_key", fake_issue, raising=False)
    monkeypatch.setattr(relay.app.state, "revoke_key", fake_revoke, raising=False)
    monkeypatch.setattr(relay.app.state, "mailer", FakeMailer(), raising=False)
    monkeypatch.setattr(relay.app.state, "store", Store(":memory:"), raising=False)
    monkeypatch.setattr(config, "PING_PATH_TOKEN", TOKEN)
    monkeypatch.setattr(config, "AUTO_REVOKE_ON_REFUND", True)
    return TestClient(relay.app), issued, revoked, sent


def test_sale_issues_key_and_emails(client):
    c, issued, revoked, sent = client
    r = c.post(PING, data=_sale_form())
    assert r.status_code == 200, r.text
    assert r.json()["queued"] == "sale"
    assert issued == [("buyer@example.com", "swarm-core")]
    assert sent == [("buyer@example.com", "aurora_live_testkey1",
                     "jwt.test.token", "swarm-core")]
    assert revoked == []


def test_tier_mapping_per_product(client):
    c, issued, _, _ = client
    c.post(PING, data=_sale_form(sale_id="s_b", product_permalink="bvwqc",
                                 email="b@example.com"))
    c.post(PING, data=_sale_form(sale_id="s_c", product_permalink="ynzapc",
                                 email="c@example.com"))
    assert ("b@example.com", "dashboard") in issued
    assert ("c@example.com", "complete") in issued


def test_duplicate_ping_deduped(client):
    c, issued, _, sent = client
    r1 = c.post(PING, data=_sale_form())
    r2 = c.post(PING, data=_sale_form())  # same sale_id + resource_name
    assert r1.status_code == 200 and r2.status_code == 200
    assert r2.json().get("dedup") is True
    assert len(issued) == 1 and len(sent) == 1


def test_unknown_product_rejected(client):
    c, issued, _, sent = client
    r = c.post(PING, data=_sale_form(product_permalink="nope"))
    assert r.status_code == 400
    assert issued == [] and sent == []


def test_price_mismatch_rejected(client):
    c, issued, _, sent = client
    r = c.post(PING, data=_sale_form(price="100"))
    assert r.status_code == 400
    assert issued == [] and sent == []


def test_test_mode_skipped(client):
    c, issued, _, sent = client
    r = c.post(PING, data=_sale_form(test="true"))
    assert r.status_code == 200
    assert r.json().get("skipped") == "test"
    assert issued == [] and sent == []


def test_bad_token_404(client):
    c, issued, _, _ = client
    r = c.post("/gumroad/ping/wrong_token", data=_sale_form())
    assert r.status_code == 404
    assert issued == []


def test_missing_sale_id_400(client):
    c, issued, _, _ = client
    form = _sale_form()
    del form["sale_id"]
    r = c.post(PING, data=form)
    assert r.status_code == 400
    assert issued == []


def test_refund_revokes_issued_key(client):
    c, issued, revoked, _ = client
    c.post(PING, data=_sale_form(sale_id="s9"))
    assert len(issued) == 1
    r = c.post(PING, data=_sale_form(sale_id="s9", resource_name="refund"))
    assert r.status_code == 200
    assert r.json()["queued"] == "refund"
    assert revoked == ["aurora_live_testkey1"]


def test_refund_unknown_sale_no_crash(client):
    c, issued, revoked, _ = client
    r = c.post(PING, data=_sale_form(sale_id="ghost", resource_name="refund"))
    assert r.status_code == 200
    assert revoked == []


def test_health(client):
    c, _, _, _ = client
    assert c.get("/health").json()["ok"] is True
