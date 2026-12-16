from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.testclient import TestClient

from app import auth
from app.config import Settings, get_settings


@pytest.mark.parametrize(('email', 'allowed'), [('Me@Example.org', True), ('other@example.org', False), (None, False)])
def test_only_listed_emails_have_access(monkeypatch, email, allowed):
    monkeypatch.setattr(get_settings(), 'oidc_issuer', 'https://sso.invalid/')
    monkeypatch.setattr(get_settings(), 'oidc_allowed_emails', 'me@example.org, second@example.org')
    request = SimpleNamespace(session={'user': {'email': email}})
    if allowed:
        assert auth.require_user(request)['email'] == email
    else:
        with pytest.raises(HTTPException):
            auth.require_user(request)


@pytest.mark.parametrize(('claims', 'target'), [
    ({'email': 'me@example.org', 'email_verified': True}, '/'),
    ({'email': 'me@example.org', 'email_verified': False}, '/?error=not_allowed'),
    ({'email': 'me@example.org'}, '/?error=not_allowed'),
    ({'email': 'other@example.org', 'email_verified': True}, '/?error=not_allowed')])
def test_login_needs_a_confirmed_and_listed_email(monkeypatch, claims, target):
    monkeypatch.setattr(get_settings(), 'oidc_issuer', 'https://sso.invalid/')
    monkeypatch.setattr(get_settings(), 'oidc_allowed_emails', 'me@example.org')
    provider = SimpleNamespace(authorize_access_token=AsyncMock(return_value={'userinfo': claims}))
    monkeypatch.setattr(auth, 'client', lambda: provider)
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key='x' * 32)
    app.include_router(auth.router)
    assert TestClient(app).get('/auth/callback', follow_redirects=False).headers['location'] == target


@pytest.mark.parametrize('values', [
    {'oidc_client_id': 'x'}, {'oidc_allowed_emails': 'me@example.org'},
    {'oidc_issuer': 'https://sso.invalid/', 'session_secret': 'x' * 32},
    {'oidc_issuer': 'https://sso.invalid/', 'oidc_allowed_emails': 'me@example.org', 'session_secret': 'short'}])
def test_half_configured_login_does_not_start(values):
    empty = dict.fromkeys(('oidc_issuer', 'oidc_client_id', 'oidc_client_secret', 'oidc_redirect_uri', 'oidc_allowed_emails', 'session_secret'), '')
    auth.check_settings(Settings(**empty))
    with pytest.raises(RuntimeError):
        auth.check_settings(Settings(**{**empty, **values}))
