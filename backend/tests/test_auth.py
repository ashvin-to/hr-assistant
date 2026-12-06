"""Authentication, cookie session, inactive rejection, CSRF/Origin guard."""

from sqlalchemy import select

from seed import DEMO_PASSWORD
from app.models import Employee

PRIYA_EMAIL = "priya.sharma@acme.example"


def test_login_success_sets_httponly_cookie_and_me_works(client, login):
    response = login(client, PRIYA_EMAIL)
    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Priya Sharma"
    assert body["manager_name"] == "Aarav Mehta"
    assert "password_hash" not in body and "id" not in body
    set_cookie = response.headers.get("set-cookie", "")
    assert "access_token=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["employee_code"] == "ACM-002"


def test_login_wrong_password_and_unknown_email_are_indistinguishable(client, login):
    wrong_password = login(client, PRIYA_EMAIL, password="not-the-password")
    unknown_email = login(client, "nobody@acme.example")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_me_without_session_is_401(client):
    assert client.get("/auth/me").status_code == 401


def test_me_with_forged_cookie_is_401(client):
    client.cookies.set("access_token", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.forged")
    assert client.get("/auth/me").status_code == 401


def test_logout_clears_session(client, login):
    assert login(client, PRIYA_EMAIL).status_code == 200
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401


def test_inactive_employee_rejected_at_login_and_with_existing_token(client, login, session_factory):
    assert login(client, PRIYA_EMAIL).status_code == 200  # valid token issued
    with session_factory() as db:
        employee = db.scalar(select(Employee).where(Employee.email == PRIYA_EMAIL))
        employee.is_active = False
        db.commit()

    # Existing (unexpired) token no longer works: identity is reloaded from DB.
    assert client.get("/auth/me").status_code == 401
    # And fresh login is refused with the same generic error.
    assert login(client, PRIYA_EMAIL).status_code == 401


def test_login_rejects_forged_employee_id_field(client):
    response = client.post(
        "/auth/login",
        json={"email": PRIYA_EMAIL, "password": DEMO_PASSWORD, "employee_id": 1},
    )
    assert response.status_code == 422


def test_cross_origin_login_rejected(client):
    response = client.post(
        "/auth/login",
        json={"email": PRIYA_EMAIL, "password": DEMO_PASSWORD},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_cookie_bearing_mutation_without_origin_rejected(client, login):
    assert login(client, PRIYA_EMAIL).status_code == 200
    client.headers.pop("origin", None)
    assert client.post("/auth/logout").status_code == 403


def test_no_employee_data_endpoints_exist(client, login):
    # POST /chat is covered in test_chat.py; employee-id-based
    # data endpoints must still never exist.
    assert login(client, PRIYA_EMAIL).status_code == 200
    assert client.get("/employees/1").status_code == 404
    assert client.get("/employees").status_code == 404
    assert client.get("/leave-balances?employee_id=1").status_code == 404


def test_each_login_resolves_to_own_profile_only(client, login):
    assert login(client, "sneha.iyer@acme.example").status_code == 200
    me = client.get("/auth/me")
    assert me.json()["full_name"] == "Sneha Iyer"
    assert me.json()["employee_code"] == "ACM-004"
