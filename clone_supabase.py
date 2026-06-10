#!/usr/bin/env python3
"""
Script para clonar um Supabase self-hosted (VPS) para o ambiente local do Supabase CLI.

Uso:
    python clone_supabase.py

Pré-requisitos:
    - Supabase CLI instalada e no PATH
    - psql (PostgreSQL client) instalado
    - Docker rodando
    - Dependências Python: pip install -r requirements.txt
    - Arquivo .env configurado (veja .env.example)
"""
from __future__ import annotations

import argparse
import logging
import sys
import traceback
from datetime import datetime

from core.config import CloneConfig, get_config
from core.db import dump_prod_db, maybe_baseline_migrations, restore_local_db
from core.deps import validate_all
from core.reporting import (
    confirm,
    console,
    error,
    info,
    print_summary,
    section,
    success,
    warning,
)
from core.storage import sync_storage


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clona Supabase self-hosted (produção) para Supabase CLI local.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Apenas exibe comandos sem executar alterações.",
    )
    parser.add_argument(
        "--skip-storage",
        action="store_true",
        help="Pula a sincronização de Storage (apenas banco).",
    )
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Pula o dump/restore do banco (apenas Storage).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Não pede confirmações interativas.",
    )
    return parser.parse_args()


def merge_args_with_config(args: argparse.Namespace, config: CloneConfig) -> CloneConfig:
    """Sobrescreve configurações do .env com flags de CLI."""
    if args.dry_run:
        config.dry_run = True
    if args.skip_storage:
        config.skip_storage = True
    if args.skip_db:
        config.skip_db = True
    if args.force:
        config.force = True
    return config


def main() -> int:
    args = parse_args()
    config = merge_args_with_config(args, get_config())

    # Configura logging em arquivo para diagnóstico (sem expor senhas)
    config.log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(config.log_path),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logging.info("Iniciando clone com config: dry_run=%s skip_db=%s skip_storage=%s", config.dry_run, config.skip_db, config.skip_storage)

    console.print(
        "[bold cyan]Supabase Clone[/bold cyan] — "
        "self-hosted VPS → Supabase CLI local\n"
    )

    if config.dry_run:
        warning("Modo DRY-RUN ativado: nenhuma alteração será executada.")

    # ------------------------------------------------------------------
    # Validação de dependências
    # ------------------------------------------------------------------
    section("Validação de dependências")
    for msg in validate_all():
        console.print(msg)

    # ------------------------------------------------------------------
    # Confirmações de segurança
    # ------------------------------------------------------------------
    section("Confirmações de segurança")
    info(f"Origem (DB): [bold]{_mask_url(config.prod_supabase_db_url)}[/bold]")
    info(f"Origem (API): [bold]{config.prod_supabase_url}[/bold]")
    info(f"Destino (API): [bold]{config.local_supabase_url}[/bold]")

    if not config.skip_db and not confirm(
        "Isso irá PARAR e REINICIAR seu Supabase local e SOBRESCREVER o banco. Continuar?",
        default=False,
        force=config.force,
    ):
        info("Operação cancelada pelo usuário.")
        return 0

    if not config.skip_storage and not confirm(
        "Isso irá criar/sobrescrever buckets e arquivos no Storage local. Continuar?",
        default=False,
        force=config.force,
    ):
        info("Operação cancelada pelo usuário.")
        return 0

    report: dict = {
        "início": datetime.now().isoformat(),
        "status": "ok",
    }
    dump_file = None

    try:
        # ------------------------------------------------------------------
        # 1. Dump do banco de dados da VPS
        # ------------------------------------------------------------------
        if not config.skip_db:
            section("Dump do banco de dados (VPS)")
            if config.dry_run:
                info("DRY-RUN: executaria `supabase db dump --db-url ...`")
                dump_file = config.dump_path
            else:
                dump_file = dump_prod_db(config)
            report["dump_file"] = str(dump_file)

        # ------------------------------------------------------------------
        # 2. Restore no ambiente local
        # ------------------------------------------------------------------
        if not config.skip_db:
            section("Restore no ambiente local")
            if config.dry_run:
                info("DRY-RUN: executaria `supabase stop && supabase start && psql ...`")
            else:
                restore_local_db(config, dump_file)  # type: ignore[arg-type]
                maybe_baseline_migrations(config)
            report["restore"] = "ok"

        # ------------------------------------------------------------------
        # 3. Sincronização de Storage
        # ------------------------------------------------------------------
        if not config.skip_storage:
            section("Sincronização de Storage")
            if config.dry_run:
                info("DRY-RUN: apenas listaria buckets e arquivos no console.")
                storage_report = {
                    "buckets_created": 0,
                    "files_copied": 0,
                    "errors": 0,
                    "skipped": 0,
                    "nota": "dry-run",
                }
            else:
                storage_report = sync_storage(config)
            report.update({f"storage_{k}": v for k, v in storage_report.items()})

        # ------------------------------------------------------------------
        # 4. Próximos passos sugeridos
        # ------------------------------------------------------------------
        section("Próximos passos")
        info("Verifique se os dados e arquivos estão corretos no ambiente local.")
        info("Se desejar, regenere os tipos TypeScript com:")
        console.print("    [bold]supabase gen types typescript --local > types/database.ts[/bold]")

    except Exception as exc:  # noqa: BLE001
        report["status"] = "erro"
        report["erro"] = str(exc)
        report["traceback"] = traceback.format_exc()
        error(f"Falha no clone: {exc}")
        if not config.force:
            console.print_exception()
        return 1
    finally:
        report["término"] = datetime.now().isoformat()
        print_summary(report)

    return 0


def _mask_url(url: str) -> str:
    """Oculta senha em URL de log."""
    from urllib.parse import urlparse, urlunparse

    try:
        p = urlparse(url)
        if p.password:
            netloc = f"{p.username}:****@{p.hostname}"
            if p.port:
                netloc += f":{p.port}"
            return urlunparse(p._replace(netloc=netloc))
    except Exception:  # noqa: BLE001
        pass
    return url


if __name__ == "__main__":
    sys.exit(main())
