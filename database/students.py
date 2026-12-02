"""Operaciones CRUD para la tabla estudiantes."""

from __future__ import annotations

import unicodedata
from decimal import Decimal
from typing import Any


def normalize_student_name(name: str) -> str:
    """Normaliza el nombre para comparaciones sin tildes ni espacios duplicados."""
    collapsed = " ".join(name.strip().split()).lower()
    decomposed = unicodedata.normalize("NFD", collapsed)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def list_students(client: Any, only_active: bool = False) -> list[dict[str, Any]]:
    """Lista estudiantes ordenados alfabéticamente."""
    query = client.table("estudiantes").select("id, nombre, precio_hora, activo, fecha_creacion")
    if only_active:
        query = query.eq("activo", True)
    response = query.order("nombre").execute()
    return response.data or []


def find_student_by_name(client: Any, nombre: str) -> dict[str, Any] | None:
    """Busca un estudiante existente usando el nombre normalizado."""
    target = normalize_student_name(nombre)
    for student in list_students(client, only_active=False):
        if normalize_student_name(student["nombre"]) == target:
            return student
    return None


def create_student(client: Any, nombre: str, precio_hora: Decimal) -> dict[str, Any]:
    """Crea un nuevo estudiante evitando duplicados y tarifas inválidas."""
    clean_name = " ".join(nombre.strip().split())
    if not clean_name:
        raise ValueError("El nombre del estudiante es obligatorio.")
    if precio_hora <= Decimal("0"):
        raise ValueError("El precio por hora debe ser mayor a cero.")

    existing = find_student_by_name(client, clean_name)
    if existing:
        raise ValueError(f"Ya existe un estudiante registrado con el nombre '{existing['nombre']}'.")

    response = (
        client.table("estudiantes")
        .insert({"nombre": clean_name, "precio_hora": str(precio_hora), "activo": True})
        .execute()
    )
    return response.data[0]


def update_student(
    client: Any,
    student_id: str,
    nombre: str | None = None,
    precio_hora: Decimal | None = None,
    activo: bool | None = None,
) -> dict[str, Any]:
    """Actualiza datos de un estudiante sin modificar el precio histórico de sus clases."""
    payload: dict[str, Any] = {}

    if nombre is not None:
        clean_name = " ".join(nombre.strip().split())
        if not clean_name:
            raise ValueError("El nombre del estudiante no puede estar vacío.")
        existing = find_student_by_name(client, clean_name)
        if existing and existing["id"] != student_id:
            raise ValueError(f"Ya existe otro estudiante con el nombre '{existing['nombre']}'.")
        payload["nombre"] = clean_name

    if precio_hora is not None:
        if precio_hora <= Decimal("0"):
            raise ValueError("El precio por hora debe ser mayor a cero.")
        payload["precio_hora"] = str(precio_hora)

    if activo is not None:
        payload["activo"] = bool(activo)

    if not payload:
        raise ValueError("No se especificaron campos para actualizar.")

    response = client.table("estudiantes").update(payload).eq("id", student_id).execute()
    if not response.data:
        raise ValueError("Estudiante no encontrado.")
    return response.data[0]


def set_student_active(client: Any, student_id: str, activo: bool) -> dict[str, Any]:
    """Activa o desactiva un estudiante sin eliminar su historial."""
    return update_student(client, student_id, activo=activo)
