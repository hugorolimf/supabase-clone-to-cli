"""Carrega e valida as configurações do clone via variáveis de ambiente."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class CloneConfig(BaseSettings):
    """Configurações necessárias para clonar Supabase prod -> local."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Origem (VPS self-hosted)
    prod_supabase_db_url: str = Field(
        ...,
        alias="PROD_SUPABASE_DB_URL",
        description="Connection string Postgres da VPS self-hosted.",
    )
    prod_supabase_url: str = Field(
        ...,
        alias="PROD_SUPABASE_URL",
        description="URL pública do Supabase self-hosted (Storage/Auth).",
    )
    prod_supabase_service_role_key: str = Field(
        ...,
        alias="PROD_SUPABASE_SERVICE_ROLE_KEY",
        description="Service Role Key do Supabase self-hosted.",
    )
    prod_pgsslmode: str = Field(
        default="disable",
        alias="PROD_PGSSLMODE",
        description="Modo SSL para conexão Postgres com a VPS.",
    )

    # Destino (Supabase CLI local)
    local_supabase_url: str = Field(
        default="http://127.0.0.1:54321",
        alias="LOCAL_SUPABASE_URL",
        description="URL pública do Supabase local.",
    )
    local_supabase_service_role_key: str = Field(
        ...,
        alias="LOCAL_SUPABASE_SERVICE_ROLE_KEY",
        description="Service Role Key do Supabase local.",
    )

    # Comportamento
    dry_run: bool = Field(default=False, alias="DRY_RUN")
    skip_storage: bool = Field(default=False, alias="SKIP_STORAGE")
    skip_db: bool = Field(default=False, alias="SKIP_DB")
    force: bool = Field(default=False, alias="FORCE")
    temp_dir: Path = Field(default=Path("./tmp"), alias="TEMP_DIR")

    @field_validator("temp_dir", mode="before")
    @classmethod
    def _resolve_temp_dir(cls, value: str | Path) -> Path:
        path = Path(value)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def dump_path(self) -> Path:
        return self.temp_dir / "prod_dump.sql"

    @property
    def log_path(self) -> Path:
        return self.temp_dir / "clone.log"


def get_config() -> CloneConfig:
    """Factory para carregar configurações do ambiente."""
    return CloneConfig()
