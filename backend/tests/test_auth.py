from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import auth
from app.config import get_settings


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
