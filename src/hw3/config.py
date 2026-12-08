from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str

    token_alice: str
    token_anton: str
    token_olga: str
    token_boris: str

    qdrant_url: str = "http://localhost:6333"
    service_url: str = "http://localhost:8001"
    service_internal_key: SecretStr

    deepseek_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-flash"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1024
    llm_timeout: float = 30.0

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()