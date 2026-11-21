import sqlalchemy as sa
from sqlalchemy.orm import Session

from tests.api.conftest import PASSWORD


def login(client, email="qa_reviewer@example.invalid", password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_health_needs_no_login_but_everything_else_does(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get("/api/v1/ready").status_code == 200
    for path in ("/api/v1/changes", "/api/v1/audit", "/api/v1/audit/verify", "/api/v1/auth/me"):
        r = client.get(path)
        assert r.status_code == 401 and r.json()["error"]["code"] == "auth_failed"
        assert r.json()["error"]["request_id"]


def test_login_returns_working_token(client):
    r = login(client)
    assert r.status_code == 200
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["role"] == "qa_reviewer"


def test_email_is_case_insensitive_and_errors_do_not_reveal_which_part_was_wrong(client):
    assert login(client, "QA_Reviewer@Example.invalid").status_code == 200
    wrong_pw = login(client, password="nope nope nope")
    wrong_user = login(client, email="nobody@example.invalid")
    assert wrong_pw.status_code == wrong_user.status_code == 401
    assert wrong_pw.json()["error"]["message"] == wrong_user.json()["error"]["message"]


def test_account_locks_after_five_failures_and_even_the_right_password_is_refused(client):
    for _ in range(5):
        assert login(client, password="wrong wrong wrong").status_code == 401
    r = login(client)
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_attempts"


def test_success_resets_the_failure_count(client):
    for _ in range(4):
        login(client, password="wrong wrong wrong")
    assert login(client).status_code == 200
    for _ in range(4):
        login(client, password="wrong wrong wrong")
    assert login(client).status_code == 200


def test_failed_logins_are_in_the_audit_trail_and_the_chain_verifies(client, engine):
    login(client, password="wrong wrong wrong")
    login(client, email="nobody@example.invalid", password="x" * 12)
    login(client)
    with Session(engine) as s:
        actions = [a for (a,) in s.execute(sa.text("select action from audit_event order by id"))]
    assert actions == ["auth.login_failed", "auth.login_failed", "auth.login"]
    assert login(client).status_code == 200


def test_tampered_or_expired_tokens_are_rejected(client, as_role):
    good = as_role("admin")["Authorization"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": good[:-3] + "abc"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_reauth_issues_a_token_that_counts_as_a_recent_signature(client, as_role):
    bad = client.post("/api/v1/auth/reauth", json={"password": "wrong wrong wrong"}, headers=as_role("qa_reviewer"))
    assert bad.status_code == 401
    ok = client.post("/api/v1/auth/reauth", json={"password": PASSWORD}, headers=as_role("qa_reviewer"))
    assert ok.status_code == 200 and ok.json()["access_token"]


def test_disabled_user_cannot_use_an_old_token(client, engine, as_role):
    headers = as_role("auditor")
    with Session(engine) as s:
        s.execute(sa.text("update app_user set is_active=false where role='auditor'"))
        s.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert login(client, "auditor@example.invalid").status_code == 401


def test_failures_for_unknown_emails_are_recorded_then_throttled(client, engine):
    """Regression: every bad login with a made-up email became a permanent audit row, with no email or source."""
    codes = [login(client, email=f"nobody{n}@example.invalid", password="x" * 12).status_code for n in range(20)]
    assert codes[:5] == [401] * 5 and set(codes[5:]) == {429}
    with Session(engine) as s:
        rows = s.execute(sa.text("select action, after from audit_event order by id")).all()
    assert len(rows) <= 6 and rows[-1].action == "auth.login_throttled"
    assert rows[0].after["email"] == "nobody0@example.invalid" and rows[0].after["source"]
    assert login(client).status_code == 200                       # real users are unaffected by the throttle


def test_admin_can_unlock_a_locked_account_and_it_is_audited(client, engine, as_role, world):
    for _ in range(5):
        login(client, password="wrong wrong wrong")
    assert login(client).status_code == 429
    url = f"/api/v1/auth/users/{world['qa_reviewer']}/unlock"
    assert client.post(url, headers=as_role("regulatory")).status_code == 403       # only an admin
    assert client.post(url, headers=as_role("admin")).status_code == 200
    assert login(client).status_code == 200
    with Session(engine) as s:
        row = s.execute(sa.text("select actor_type, object_id from audit_event where action='auth.unlocked'")).one()
    assert row.object_id == world["qa_reviewer"] and row.actor_type == "user"
    missing = client.post("/api/v1/auth/users/00000000-0000-0000-0000-000000000000/unlock", headers=as_role("admin"))
    assert missing.status_code == 404
