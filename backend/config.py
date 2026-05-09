from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str = "dews_db"
    db_user: str = "dews_user"
    db_password: str = "dews_pass"
    db_ssl: bool = False          # ← thêm dòng này

    # Auth
    jwt_secret: str = "your-secret-key-change-this"
    jwt_expire_hours: int = 24

    # App
    api_prefix: str = "/api/v1"
    cors_origin: str = "http://localhost:3000"

    @property
    def sqlalchemy_database_uri(self) -> str:
        if self.db_ssl:
            # TiDB Cloud yêu cầu SSL
            return (
                f"mysql+pymysql://{self.db_user}:{self.db_password}"
                f"@{self.db_host}:{self.db_port}/{self.db_name}"
                f"?charset=utf8mb4&ssl_verify_cert=true&ssl_verify_identity=true"
            )
        # Local MySQL không cần SSL
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


settings = Settings()