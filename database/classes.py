"""Operaciones CRUD y consultas para clases y la vista v_clases_resumen."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any


def register_class(
    client: Any,
    estudiante_id: str,
    fecha: date,
    horas: Decimal,
    pago_inicial: Decimal = Decimal("0"),
    fecha_pago: date | None = None,
    observaciones: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Registra una clase (y opcionalmente su pago inicial) de forma transaccional vía RPC."""
    if horas <= Decimal("0"):
        raise ValueError("Las horas deben ser mayores a cero.")
    if pago_inicial < Decimal("0"):
        raise ValueError("El pago inicial no puede ser negativo.")

    params = {
        "p_estudiante_id": estudiante_id,
        "p_fecha": fecha.isoformat(),
        "p_horas": str(horas),
        "p_pago_inicial": str(pago_inicial),
        "p_fecha_pago": (fecha_pago or fecha).isoformat() if pago_inicial > 0 else None,
        "p_observaciones": observaciones,
        "p_idempotency_key": idempotency_key or (str(uuid.uuid4()) if pago_inicial > 0 else None),
    }
    response = client.rpc("registrar_clase_con_pago", params).execute()
    return response.data


def list_classes_summary(
    client: Any,
    estudiante_id: str | None = None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
    estado_pago: str | None = None,
    solo_pendientes: bool = False,
) -> list[dict[str, Any]]:
    """Consulta v_clases_resumen ordenada cronológicamente de la más antigua a la más reciente."""
    query = client.table("v_clases_resumen").select("*")
    if estudiante_id:
        query = query.eq("estudiante_id", estudiante_id)
    if fecha_inicio:
        query = query.gte("fecha", fecha_inicio.isoformat())
    if fecha_fin:
        query = query.lte("fecha", fecha_fin.isoformat())
    if solo_pendientes:
        query = query.gt("valor_pendiente", 0)
    elif estado_pago and estado_pago != "Todos":
        query = query.eq("pago", estado_pago)

    response = query.order("fecha", desc=False).order("fecha_creacion", desc=False).execute()
    return response.data or []


def update_class(
    client: Any,
    clase_id: str,
    fecha: date,
    precio_hora: Decimal,
    horas: Decimal,
) -> dict[str, Any]:
    """Edita una clase; el trigger en PostgreSQL bloquea si los pagos existentes superan el nuevo total."""
    if precio_hora <= Decimal("0"):
        raise ValueError("El precio por hora debe ser mayor a cero.")
    if horas <= Decimal("0"):
        raise ValueError("Las horas deben ser mayores a cero.")

    nuevo_total = (precio_hora * horas).quantize(Decimal("0.01"))
    payload = {
        "fecha": fecha.isoformat(),
        "precio_hora": str(precio_hora),
        "horas": str(horas),
        "total": str(nuevo_total),
    }
    response = client.table("clases").update(payload).eq("id", clase_id).execute()
    if not response.data:
        raise ValueError("Clase no encontrada.")
    return response.data[0]
