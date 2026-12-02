"""Operaciones de autenticación con Supabase Auth."""

from __future__ import annotations

from typing import Any

from database.connection import create_supabase_client


def sign_in_with_password(email: str, password: str, client: Any | None = None) -> dict[str, Any]:
    """Inicia sesión en Supabase Auth y valida autorización en usuarios_autorizados."""
    supabase = client or create_supabase_client()
    response = supabase.auth.sign_in_with_password(
        {"email": email.strip().lower(), "password": password}
    )
    session = response.session
    user = response.user
    if not session or not user:
        raise ValueError("Credenciales inválidas.")

    auth_check = (
        supabase.table("usuarios_autorizados")
        .select("email, nombre, activo")
        .eq("email", user.email.lower())
        .eq("activo", True)
        .execute()
    )
    if not auth_check.data:
        supabase.auth.sign_out()
        raise PermissionError("Tu cuenta no está autorizada para acceder a esta aplicación.")

    return {
        "email": user.email.lower(),
        "nombre": auth_check.data[0]["nombre"],
        "access_token": session.access_token,
        "refresh_token": session.refresh_token,
    }


def sign_out(client: Any) -> None:
    """Cierra la sesión activa."""
    client.auth.sign_out()
