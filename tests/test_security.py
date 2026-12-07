import pytest

from app.config import Settings
from app.core.clock import Clock
from app.core.redaction import redact
from app.core.safe_http import SafeHttpClient, UnsafeRequest, is_public_ip
from app.errors import AuthError, Conflict, Forbidden, RateLimited, ValidationFailed
from tests.conftest import PASSWORD, note, run


def test_login_and_token(env):
    app, users, _ = env
    app.auth.clock = Clock()  # token expiry is validated against real time
    token = app.auth.login("ADMIN@example.com", PASSWORD)
    assert app.auth.authenticate(token)["id"] == users["admin"]["id"]
    with pytest.raises(AuthError):
        app.auth.authenticate(token[:-6] + "AAAAAA")
    app.auth.set_user(users["admin"], users["editor"]["id"], is_active=False)
    with pytest.raises(AuthError):
        app.auth.login("editor@example.com", PASSWORD)


def test_expired_token_rejected(env):
    app, _, _ = env  # fake clock is far enough in the past that the token is already expired
    with pytest.raises(AuthError):
        app.auth.authenticate(app.auth.login("admin@example.com", PASSWORD))


def test_login_throttling(env):
    app, _, clock = env
    for _ in range(5):
        with pytest.raises(AuthError):
            app.auth.login("admin@example.com", "wrong-password")
    with pytest.raises(RateLimited):
        app.auth.login("admin@example.com", PASSWORD)
    clock.advance(minutes=16)
    assert app.auth.login("admin@example.com", PASSWORD)


def test_passwords_are_hashed_and_validated(env):
    app, users, _ = env
    assert PASSWORD not in users["admin"]["password_hash"]
    with pytest.raises(ValidationFailed):
        app.auth.create_user("a@b.co", "short", "viewer")
    with pytest.raises(Conflict):
        app.auth.create_user("admin@example.com", PASSWORD, "viewer")


@pytest.mark.parametrize("role, allowed", [("admin", True), ("editor", False), ("viewer", False)])
def test_only_admin_manages_secrets_and_users(env, role, allowed):
    app, users, _ = env
    actions = (
        lambda: app.secrets.list(users[role]),
        lambda: app.auth.create_user("new@example.com", PASSWORD, "viewer", actor=users[role]),
    )
    for action in actions:
        if allowed:
            action()
        else:
            with pytest.raises(Forbidden):
                action()


def test_secrets_are_encrypted_and_write_only(env):
    app, users, _ = env
    public = app.secrets.create(users["admin"], "K", "plain-value-123", ["api.example.com"])
    assert "value" not in str(public)
    assert app.store.find("secrets")[0]["value_encrypted"] != "plain-value-123"


def test_api_views_redact_sensitive_payload_fields(env):
    app, users, _ = env
    result = run(app, users["editor"], {"nodes": [note("a")]}, {"password": "hunter2hunter2", "n": 1})
    assert result["trigger_payload"] == {"password": "***", "n": 1}


def test_redaction_keeps_usage_counters():
    assert redact({"input_tokens": 5, "Authorization": "x"}) == {"input_tokens": 5, "Authorization": "***"}
    assert "abcdefgh12345" not in redact("header Bearer abcdefgh12345")


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",
        "::1",
        "fc00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
        "224.0.0.1",
        "100.64.0.1",
        "64:ff9b::7f00:1",
        "2002:7f00:1::",
    ],
)
def test_non_public_addresses(address):
    assert not is_public_ip(address)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com",
        "http://user:pw@example.com",
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://93.184.216.34:22/",
        "http://example.com:99999/",
    ],
)
def test_unsafe_urls(url):
    with pytest.raises(UnsafeRequest):
        SafeHttpClient().check_url(url)


def test_dns_name_resolving_to_private_address_is_blocked():
    def resolver(host, port, **kwargs):
        return [(2, 1, 6, "", ("93.184.216.34", port)), (2, 1, 6, "", ("10.0.0.1", port))]

    with pytest.raises(UnsafeRequest):
        SafeHttpClient(resolver=resolver).check_url("https://mixed.example/")


def test_redirects_are_not_followed_and_size_is_capped(server):
    server.responses = [(302, {}, {"Location": "http://169.254.169.254/"}), (200, b"x" * 100, {})]
    assert server.client.request("GET", server.url).status == 302
    server.client.max_response_bytes = 10
    with pytest.raises(UnsafeRequest, match="size"):
        server.client.request("GET", server.url)
    assert len(server.requests) == 2


@pytest.mark.parametrize("headers", [{"Host": "evil"}, {"X": "a\r\nInjected: 1"}])
def test_dangerous_headers_rejected(server, headers):
    with pytest.raises(UnsafeRequest):
        server.client.request("GET", server.url, headers)


def test_settings_require_strong_secrets():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        Settings.from_env({})
    with pytest.raises(RuntimeError, match="32"):
        Settings.from_env({"SECRET_KEY": "short", "ENCRYPTION_KEY": "x"})
