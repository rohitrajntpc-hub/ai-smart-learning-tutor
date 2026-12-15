from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"
    app_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173"
    api_port: int = 8000
    frontend_port: int = 5173
    database_url: SecretStr | None = None
    db_prepare_statements: bool = True
    postgres_db: str = "tutor"
    postgres_user: str = "tutor"
    postgres_password: SecretStr = SecretStr("")
    postgres_port: int = 5432
    jwt_secret: SecretStr = SecretStr("")
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_ttl_days: int = Field(default=14, ge=1, le=90)
    password_reset_ttl_minutes: int = Field(default=30, ge=1, le=120)
    cookie_secure: bool = False
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = False
    smtp_from: str = "tutor@example.test"
    storage_backend: Literal["local", "s3"] = "local"
    s3_endpoint_url: str = ""
    s3_region: str = "us-east-1"
    s3_bucket: str = ""
    s3_prefix: str = "study-sources"
    s3_access_key_id: SecretStr = SecretStr("")
    s3_secret_access_key: SecretStr = SecretStr("")
    storage_dir: Path = Path("backend/storage/uploads")
    log_dir: Path = Path("backend/logs")

    max_pdf_mb: int = Field(default=15, ge=1, le=50)
    max_pdf_pages: int = Field(default=300, ge=1, le=1000)
    max_pdf_text_chars: int = Field(default=2_000_000, ge=1000, le=3_000_000)
    pdf_chunk_chars: int = Field(default=1500, ge=300, le=4000)
    pdf_chunk_overlap: int = Field(default=180, ge=0, le=1000)
    ocr_tessdata_dir: Path = Path("data/tessdata")
    max_ocr_pages: int = Field(default=40, ge=0, le=100)
    pdf_timeout_seconds: int = Field(default=45, ge=5, le=90)

    llm_provider: Literal["disabled", "openai", "openai-compatible"] = "disabled"
    llm_model: str = Field(default="", max_length=120)
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_json_mode: bool = True
    llm_backup_provider: Literal["disabled", "openai", "openai-compatible"] = "disabled"
    llm_backup_model: str = Field(default="", max_length=120)
    llm_backup_base_url: str = ""
    llm_backup_api_key: SecretStr = SecretStr("")
    local_ai_models_dir: Path = Path("data/models")
    embedding_provider: Literal["disabled", "openai", "openai-compatible", "local", "local-onnx"] = "disabled"
    embedding_model: str = Field(default="", max_length=120)
    embedding_base_url: str = ""
    embedding_api_key: SecretStr = SecretStr("")
    embedding_dimensions: int = Field(default=384, ge=3, le=3072)
    stt_provider: Literal["disabled", "openai", "openai-compatible"] = "disabled"
    stt_model: str = Field(default="gpt-transcribe", max_length=120)
    stt_base_url: str = ""
    stt_api_key: SecretStr = SecretStr("")
    tts_provider: Literal["disabled", "openai", "openai-compatible", "local"] = "disabled"
    tts_model: str = Field(default="", max_length=120)
    tts_voice: str = "alloy"
    tts_base_url: str = ""
    tts_api_key: SecretStr = SecretStr("")
    vision_provider: Literal["disabled", "openai", "openai-compatible"] = "disabled"
    vision_model: str = Field(default="", max_length=120)
    vision_base_url: str = ""
    vision_api_key: SecretStr = SecretStr("")
    youtube_captions_token: SecretStr = SecretStr("")
    max_video_mb: int = Field(default=80, ge=5, le=150)
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    ai_timeout_seconds: int = Field(default=25, ge=3, le=75)
    rag_min_similarity: float = Field(default=0.35, ge=-1, le=1)
    rag_top_k: int = Field(default=6, ge=1, le=10)

    @model_validator(mode="after")
    def validate_chunk_overlap(self):
        if self.pdf_chunk_overlap >= self.pdf_chunk_chars:
            raise ValueError("PDF_CHUNK_OVERLAP must be smaller than PDF_CHUNK_CHARS.")
        return self

    @property
    def max_pdf_bytes(self) -> int:
        return self.max_pdf_mb * 1024 * 1024

    @property
    def db_url(self) -> str:
        if self.database_url and self.database_url.get_secret_value():
            return self.database_url.get_secret_value()
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password.get_secret_value())
        name = quote_plus(self.postgres_db)
        return f"postgresql+psycopg://{user}:{password}@127.0.0.1:{self.postgres_port}/{name}"

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def signing_key(self) -> str:
        key = self.jwt_secret.get_secret_value()
        if len(key) < 32:
            raise RuntimeError("JWT_SECRET must contain at least 32 characters. Run Windows setup.")
        if self.app_env == "production" and (not self.cookie_secure or not self.app_url.startswith("https://")):
            raise RuntimeError("Production requires secure cookies and an HTTPS app URL.")
        return key


settings = Settings()
