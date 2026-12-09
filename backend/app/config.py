from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.cors import DEFAULT_ORIGIN, parse_cors_origins


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    # Comma-separated browser origins allowed to call the API (see app/cors.py).
    # The default is the local Vite dev server; production must set it explicitly.
    cors_origins: str = DEFAULT_ORIGIN

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("cors_origins")
    @classmethod
    def cors_origins_must_be_valid(cls, value: str) -> str:
        # Fail at startup with a clear message instead of failing in browsers later.
        parse_cors_origins(value)
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return parse_cors_origins(self.cors_origins)


settings = Settings()
