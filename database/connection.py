"""Conexión y gestión del cliente de Supabase."""

from __future__ import annotations

from typing import Any

from config.settings import get_supabase_config


def create_supabase_client(access_token: str | None = None, refresh_token: str | None = None) -> Any:
    """Crea una instancia del cliente Supabase y opcionalmente adjunta la sesión autenticada."""
    from supabase import create_client  # type: ignore

    cfg = get_supabase_config()
    client = create_client(cfg.url, cfg.anon_key)
    if access_token and refresh_token:
        client.auth.set_session(access_token, refresh_token)
    return client
