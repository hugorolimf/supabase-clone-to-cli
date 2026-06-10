"""Validação de dependências externas necessárias ao script."""
from __future__ import annotations

import shutil
import subprocess
import sys
from typing import List, Tuple

from rich.console import Console

console = Console()


REQUIRED_BINARIES = [
    ("supabase", "Supabase CLI (https://supabase.com/docs/guides/cli/getting-started)"),
    ("psql", "PostgreSQL client (libpq/psql)"),
    ("docker", "Docker Engine"),
]


def check_binary(name: str, install_hint: str) -> Tuple[bool, str]:
    """Verifica se um binário existe no PATH e retorna a versão, se possível."""
    path = shutil.which(name)
    if not path:
        return False, f"[red]✗ {name} não encontrado. Instale: {install_hint}[/red]"

    try:
        result = subprocess.run(
            [name, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        version_line = (result.stdout or result.stderr).strip().splitlines()[0]
        return True, f"[green]✓ {name}[/green] em {path} ({version_line})"
    except Exception as exc:  # noqa: BLE001
        return True, f"[yellow]✓ {name}[/yellow] em {path} (não foi possível obter versão: {exc})"


def check_docker_running() -> Tuple[bool, str]:
    """Verifica se o daemon Docker está acessível."""
    try:
        subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        return True, "[green]✓ Docker daemon[/green] está rodando"
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return False, f"[red]✗ Docker daemon não está acessível: {exc}[/red]"


def validate_all() -> List[str]:
    """Executa todas as validações e retorna lista de mensagens."""
    messages: List[str] = []
    all_ok = True

    for name, hint in REQUIRED_BINARIES:
        if name == "docker":
            ok, msg = check_docker_running()
        else:
            ok, msg = check_binary(name, hint)
        messages.append(msg)
        if not ok:
            all_ok = False

    try:
        import supabase  # noqa: F401
        messages.append(f"[green]✓ supabase-py[/green] ({supabase.__version__})")
    except ImportError:
        messages.append("[red]✗ pacote Python `supabase` não instalado. Rode: pip install -r requirements.txt[/red]")
        all_ok = False
    except AttributeError:
        messages.append("[green]✓ supabase-py[/green] instalado")

    if not all_ok:
        for msg in messages:
            console.print(msg)
        console.print("\n[red]Corrija as dependências acima antes de continuar.[/red]")
        sys.exit(1)

    return messages
