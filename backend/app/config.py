"""App settings from the project .env (repo root) and real environment variables (env wins)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / '.env', extra='ignore')

    database_url: str
    model_endpoint: str = ''        # Foundry resource, e.g. https://<resource>.services.ai.azure.com, or the LiteLLM gateway
    model_api_key: str = ''
    model_api_path: str = '/openai/v1'   # Foundry; '/v1' behind the LiteLLM gateway
    model_name: str = 'gpt-6-luna'
    model_embeddings_deployment: str = 'text-embedding-3-small'
    results_per_search: int = 50
    search_pause_seconds: float = 20
    linkedin_detail_pause_seconds: float = 8
    processing_interval_seconds: float = 60   # the least time between two processing passes while the lanes still scrape
    linkedin_block_wait_seconds: float = 60   # wait after the first 429, then twice as long each time, at most five times as long
    raw_retention_days: int = 30    # original posting payload
    text_retention_days: int = 0    # cleaned posting text, 0 = keep forever
    taxonomy_dir: Path = REPO_ROOT / 'taxonomy'
    mlflow_tracking_uri: str = ''   # empty = the evaluation only prints
    oidc_issuer: str = ''           # empty = login disabled
    oidc_client_id: str = ''
    oidc_client_secret: str = ''
    oidc_redirect_uri: str = ''
    session_secret: str = ''
    oidc_allowed_emails: str = ''   # comma separated, required with login

    @property
    def auth_enabled(self) -> bool:
        return bool(self.oidc_issuer)

    @property
    def allowed_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.oidc_allowed_emails.split(',') if e.strip()}

    @property
    def models_enabled(self) -> bool:
        return bool(self.model_endpoint and self.model_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
