"""Configuración centralizada de la aplicación."""

from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

APP_TIMEZONE_NAME = os.getenv("APP_TIMEZONE", "America/Bogota")
APP_TIMEZONE = ZoneInfo(APP_TIMEZONE_NAME)
CURRENCY_CODE = "COP"
CURRENCY_SYMBOL = "$"


@dataclass(frozen=True)
class SupabaseConfig:
    url: str
    anon_key: str


def _read_streamlit_secret(key: str) -> str | None:
    try:
        import streamlit as st  # type: ignore

        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        return None
    return None


def get_supabase_config() -> SupabaseConfig:
    """Lee credenciales de Streamlit Secrets o variables de entorno."""
    url = _read_streamlit_secret("SUPABASE_URL") or os.getenv("SUPABASE_URL", "").strip()
    anon_key = (
        _read_streamlit_secret("SUPABASE_ANON_KEY")
        or os.getenv("SUPABASE_ANON_KEY", "").strip()
    )

    if not url or not anon_key:
        raise ValueError(
            "Faltan las credenciales de Supabase. Configura SUPABASE_URL y "
            "SUPABASE_ANON_KEY en .env o en Streamlit Secrets."
        )

    return SupabaseConfig(url=url, anon_key=anon_key)
