"""The API. The frontend container serves the UI and forwards /api and /auth to it."""
import logging

from fastapi import Depends, FastAPI
from starlette.middleware.sessions import SessionMiddleware

from . import auth
from .api import certifications, companies, deepdive, employers, history, jobs, overview, profile, review, skill_agent, status, settings as searches
from .api.common import guard_writes
from .config import get_settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')

app = FastAPI(title='SkillAtlas', docs_url=None, redoc_url=None, openapi_url=None)
settings = get_settings()
auth.check_settings(settings)
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret or 'login-disabled', max_age=14 * 86400,
                   same_site='lax', https_only=settings.oidc_redirect_uri.startswith('https://'))


@app.get('/api/health')
def health():
    return {'ok': True}


app.include_router(auth.router)
for module in (overview, deepdive, history, status, jobs, companies, employers, certifications, profile, review, skill_agent, searches):
    app.include_router(module.router, dependencies=[Depends(auth.require_user), Depends(guard_writes)])
