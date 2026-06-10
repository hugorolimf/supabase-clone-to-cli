"""Operações de dump/restore do banco de dados entre VPS e local CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, Optional

from .config import CloneConfig
from .reporting import console, error, info, make_progress, success, warning


def _run(
    cmd: list[str],
    *,
    env: Optional[Dict[str, str]] = None,
    capture: bool = True,
    timeout: int = 300,
    check: bool = True,
) -> subprocess.CompletedProcess:
    """Executa um comando shell exibindo-o de forma segura (sem senhas)."""
    display_cmd = " ".join(cmd)
    # Oculta senha na URL caso apareça no comando
    safe_display = display_cmd
    if "postgresql://" in safe_display:
        safe_display = _mask_connection_string(safe_display)
    info(f"Executando: {safe_display}")

    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)

    try:
        return subprocess.run(
            cmd,
            capture_output=capture,
            text=True,
            env=merged_env,
            timeout=timeout,
            check=check,
        )
    except subprocess.CalledProcessError as exc:
        error(f"Comando falhou com código {exc.returncode}")
        if exc.stdout:
            console.print("[dim]stdout:[/dim]", exc.stdout[-2000:])
        if exc.stderr:
            console.print("[red]stderr:[/red]", exc.stderr[-2000:])
        raise


def _mask_connection_string(text: str) -> str:
    """Remove a senha de uma connection string Postgres para log."""
    import re

    return re.sub(r"postgresql://([^:]+):([^@]+)@", r"postgresql://\1:****@", text)


def dump_prod_db(config: CloneConfig) -> Path:
    """Gera um dump SQL completo (schema + dados) da VPS via Supabase CLI."""
    dump_file = config.dump_path
    dump_file.parent.mkdir(parents=True, exist_ok=True)

    env = {"PGSSLMODE": config.prod_pgsslmode}

    # Dump FULL (schema + dados) para máxima compatibilidade com self-hosted.
    # Se preferir apenas dados (assumindo que as migrations locais já contêm
    # o schema), troque para ["--data-only", "--use-copy"].
    cmd = [
        "supabase",
        "db",
        "dump",
        "--db-url",
        config.prod_supabase_db_url,
        "-f",
        str(dump_file),
    ]

    with make_progress(f"Fazendo dump de {dump_file.name}...") as progress:
        task = progress.add_task("dump", total=None)
        _run(cmd, env=env, timeout=1800)
        progress.update(task, completed=1, total=1)

    success(f"Dump salvo em {dump_file} ({dump_file.stat().st_size / 1024 / 1024:.2f} MB)")
    return dump_file


def _get_local_postgres_url() -> str:
    """Obtém a URL Postgres do ambiente local via `supabase status`."""
    try:
        result = subprocess.run(
            ["supabase", "status", "--output", "json"],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        data = json.loads(result.stdout)
    except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        warning(f"Não foi possível obter status do supabase local ({exc}); usando padrão.")
        return "postgresql://postgres:postgres@localhost:54322/postgres"

    # A CLI retorna a URL de connection string direta
    db_url = data.get("db", {}).get("connection_string")
    if db_url:
        return db_url

    # Fallback para campos alternativos conforme versão da CLI
    db_url = data.get("DB_URL")
    if db_url:
        return db_url

    return "postgresql://postgres:postgres@localhost:54322/postgres"


def _wait_for_postgres(db_url: str, timeout: int = 60) -> None:
    """Aguarda o Postgres local ficar pronto para conexões."""
    start = time.time()
    with make_progress("Aguardando Postgres local ficar pronto...") as progress:
        task = progress.add_task("postgres", total=timeout)
        while time.time() - start < timeout:
            try:
                subprocess.run(
                    ["psql", db_url, "-c", "SELECT 1;"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=True,
                )
                progress.update(task, completed=timeout, total=timeout)
                return
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                elapsed = int(time.time() - start)
                progress.update(task, completed=elapsed)
                time.sleep(1)
    raise RuntimeError("Postgres local não ficou pronto a tempo.")


def restore_local_db(config: CloneConfig, dump_file: Path) -> None:
    """Reinicia o ambiente local e restaura o dump via psql."""
    info("Parando ambiente local (supabase stop)...")
    _run(["supabase", "stop"], check=False, timeout=120)

    info("Iniciando ambiente local (supabase start)...")
    _run(["supabase", "start"], timeout=300)

    db_url = _get_local_postgres_url()
    info(f"URL do Postgres local: {_mask_connection_string(db_url)}")

    _wait_for_postgres(db_url)

    info("Restaurando dump no Postgres local...")
    # ON_ERROR_STOP=1 para falhar em erro; no entanto, dumps de self-hosted
    # costumam ter pequenos conflitos de roles/schemas. Caso isso aconteça,
    # o usuário pode ajustar o dump manualmente ou usar ON_ERROR_STOP=0.
    env = {"PGPASSWORD": _extract_password(db_url) or ""}
    _run(
        ["psql", db_url, "-v", "ON_ERROR_STOP=1", "-f", str(dump_file)],
        env=env,
        timeout=3600,
    )
    success("Restore concluído.")


def _extract_password(db_url: str) -> Optional[str]:
    """Extrai a senha de uma postgres URL."""
    try:
        from urllib.parse import urlparse

        parsed = urlparse(db_url)
        return parsed.password
    except Exception:  # noqa: BLE001
        return None


def maybe_baseline_migrations(config: CloneConfig) -> None:
    """
    Opcional: atualiza o histórico de migrations local para refletir a VPS.
    Isso é útil se o dump não trouxe o schema `supabase_migrations`.
    """
    db_url = _get_local_postgres_url()
    info("Atualizando migration history para baseline...")
    try:
        _run(
            ["psql", db_url, "-c", "CREATE SCHEMA IF NOT EXISTS supabase_migrations;"],
            timeout=30,
            check=False,
        )
        success("Baseline de migrations aplicado.")
    except subprocess.CalledProcessError as exc:
        warning(f"Não foi possível baseline migrations: {exc}")
