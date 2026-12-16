"""The API. The frontend container serves the UI and forwards /api and /auth to it."""
import logging

from fastapi import Depends, FastAPI
from starlette.middleware.sessions import SessionMiddleware

from . import auth
from .api import companies, deepdive, jobs, overview, pipeline, profile, review, settings as searches
from .api.common import guard_writes
from .config import get_settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')

app = FastAPI(title='SkillAtlas', docs_url=None, redoc_url=None, openapi_url=None)
settings = get_settings()
if settings.auth_enabled and len(settings.session_secret) < 32:
    raise RuntimeError('SESSION_SECRET (>= 32 chars) is required when OIDC_ISSUER is set')
if settings.auth_enabled and not settings.allowed_emails:
    raise RuntimeError('OIDC_ALLOWED_EMAILS is required when OIDC_ISSUER is set, else every user of the provider has access')
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret or 'login-disabled', max_age=14 * 86400,
                   same_site='lax', https_only=settings.oidc_redirect_uri.startswith('https://'))


@app.get('/api/health')
def health():
    return {'ok': True}


app.include_router(auth.router)
for module in (overview, deepdive, pipeline, jobs, companies, profile, review, searches):
    app.include_router(module.router, dependencies=[Depends(auth.require_user), Depends(guard_writes)])
