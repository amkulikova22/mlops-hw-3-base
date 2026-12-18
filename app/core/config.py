from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr
    postgres_host: str
    postgres_port: int

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    openrouter_api_key: SecretStr | None = None
    openrouter_base_url: str = (
        "https://openrouter.ai/api/v1"
    )
    openrouter_model: str = (
        "deepseek/deepseek-v4.1-flash-1214"
    )
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_collection: str = "nimbusdesk_knowledge"
    openrouter_embedding_model: str = (
        "openai/text-embedding-3-small"
    )
    embedding_dimension: int = 1536
    qdrant_memory_collection: str = "nimbusdesk_memory"

settings = Settings()