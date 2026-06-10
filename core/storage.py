"""Sincronização de Storage (buckets + objetos) entre Supabase prod e local."""
from __future__ import annotations

from typing import List, Optional

from supabase import Client, create_client

from .config import CloneConfig
from .reporting import console, error, info, make_progress, success, warning


def _create_client(url: str, key: str) -> Client:
    """Cria um cliente Supabase Python."""
    return create_client(url, key)


def _get_prod_client(config: CloneConfig) -> Client:
    return _create_client(config.prod_supabase_url, config.prod_supabase_service_role_key)


def _get_local_client(config: CloneConfig) -> Client:
    return _create_client(config.local_supabase_url, config.local_supabase_service_role_key)


def _list_buckets(client: Client) -> List[dict]:
    """Lista todos os buckets de uma instância Supabase."""
    resp = client.storage.list_buckets()
    return resp if resp else []


def _list_files(client: Client, bucket: str, prefix: str = "") -> List[str]:
    """Lista todos os arquivos de um bucket recursivamente."""
    files: List[str] = []
    try:
        resp = client.storage.from_(bucket).list(prefix)
    except Exception as exc:  # noqa: BLE001
        warning(f"Não foi possível listar {bucket}/{prefix}: {exc}")
        return files

    for item in resp or []:
        name = item.get("name")
        if not name:
            continue
        # Se for "pasta", desce recursivamente
        if item.get("id") is None:
            files.extend(_list_files(client, bucket, f"{prefix}{name}/"))
        else:
            files.append(f"{prefix}{name}")
    return files


def sync_storage(config: CloneConfig) -> dict:
    """Sincroniza buckets e objetos do prod para o local."""
    report = {"buckets_created": 0, "files_copied": 0, "errors": 0, "skipped": 0}

    prod = _get_prod_client(config)
    local = _get_local_client(config)

    info("Listando buckets na origem...")
    prod_buckets = _list_buckets(prod)
    info(f"{len(prod_buckets)} bucket(s) encontrado(s).")

    for bucket in prod_buckets:
        bucket_id = bucket.get("id") or bucket.get("name")
        bucket_name = bucket.get("name", bucket_id)
        public = bool(bucket.get("public", False))
        file_size_limit = bucket.get("file_size_limit")
        allowed_mime_types = bucket.get("allowed_mime_types")

        info(f"Processando bucket: [bold]{bucket_name}[/bold]")

        # Cria bucket no local se não existir
        try:
            existing = {b.get("name") for b in _list_buckets(local)}
            if bucket_name not in existing:
                options = {"public": public}
                if file_size_limit is not None:
                    options["file_size_limit"] = file_size_limit
                if allowed_mime_types:
                    options["allowed_mime_types"] = allowed_mime_types
                local.storage.create_bucket(bucket_name, options=options)
                report["buckets_created"] += 1
                success(f"Bucket '{bucket_name}' criado no local.")
            else:
                info(f"Bucket '{bucket_name}' já existe no local.")
        except Exception as exc:  # noqa: BLE001
            error(f"Falha ao criar bucket '{bucket_name}': {exc}")
            report["errors"] += 1
            continue

        # Lista arquivos
        files = _list_files(prod, bucket_name)
        if not files:
            info(f"Bucket '{bucket_name}' está vazio.")
            continue

        info(f"{len(files)} arquivo(s) em '{bucket_name}'.")

        with make_progress(f"Copiando arquivos para {bucket_name}...", total=len(files)) as progress:
            task = progress.add_task(bucket_name, total=len(files))
            for path in files:
                try:
                    data = prod.storage.from_(bucket_name).download(path)
                    if data is None:
                        report["skipped"] += 1
                        continue

                    # Detecta content_type se disponível
                    content_type: Optional[str] = None
                    try:
                        stat = prod.storage.from_(bucket_name).list(path.rsplit("/", 1)[0] if "/" in path else "")
                        for item in stat or []:
                            if item.get("name") == path.split("/")[-1]:
                                metadata = item.get("metadata", {})
                                content_type = metadata.get("mimetype") or metadata.get("contentType")
                                break
                    except Exception:  # noqa: S110, BLE001
                        pass

                    upload_options = {}
                    if content_type:
                        upload_options["content_type"] = content_type

                    local.storage.from_(bucket_name).upload(
                        path,
                        data,
                        upload_options,
                    )
                    report["files_copied"] += 1
                except Exception as exc:  # noqa: BLE001
                    error(f"Falha ao copiar {bucket_name}/{path}: {exc}")
                    report["errors"] += 1
                finally:
                    progress.advance(task)

    return report
