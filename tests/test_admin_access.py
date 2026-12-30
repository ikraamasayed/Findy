"""The admin key is typed once and kept in a cookie, never carried in a URL."""

from app.main import ADMIN_COOKIE

from tests.test_deletion import _reported_thread


def test_the_admin_page_is_closed_without_a_key(client):
    _reported_thread(client)
    assert client.get("/admin").status_code == 404


def test_the_key_in_the_url_no_longer_opens_the_page(client):
    """The old address, /admin?key=..., must stop working, not keep working."""
    _reported_thread(client)
    assert client.get("/admin?key=test-admin-key").status_code == 404


def test_the_login_page_is_a_form(client):
    page = client.get("/admin/login")
    assert page.status_code == 200
    assert 'type="password"' in page.text


def test_signing_in_sets_an_httponly_cookie_scoped_to_admin(client):
    response = client.post(
        "/admin/login", data={"key": "test-admin-key"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"
    cookie = response.headers["set-cookie"]
    assert ADMIN_COOKIE in cookie
    assert "HttpOnly" in cookie
    assert "Path=/admin" in cookie
    assert "SameSite=lax" in cookie


def test_the_page_never_renders_the_key(client):
    _reported_thread(client)
    client.post("/admin/login", data={"key": "test-admin-key"})
    page = client.get("/admin")
    assert page.status_code == 200
    assert "test-admin-key" not in page.text


def test_a_wrong_key_is_refused(client):
    assert client.post("/admin/login", data={"key": "nope"}).status_code == 404
    assert client.get("/admin").status_code == 404


def test_deleting_needs_the_cookie_not_a_form_field(client):
    _reported_thread(client)
    refused = client.post(
        "/admin/delete/BAN-001",
        data={"key": "test-admin-key"},
        follow_redirects=False,
    )
    assert refused.status_code == 404
    assert client.get("/cases/BAN-001").status_code == 200
