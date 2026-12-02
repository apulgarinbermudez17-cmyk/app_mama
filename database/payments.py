"""Operaciones CRUD y consultas para la tabla pagos."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any


def register_payment(
    client: Any,
    clase_id: str,
    valor: Decimal,
    fecha_pago: date,
    observaciones: str | None = None,
    idempotency_key: str | None = None,
    aplicar_excedente: bool = False,
) -> dict[str, Any]:
    """Registra un pago completo o abono parcial de forma transaccional vía RPC."""
    if valor <= Decimal("0"):
        raise ValueError("El valor del pago debe ser mayor a cero.")

    params = {
        "p_clase_id": clase_id,
        "p_valor": str(valor),
        "p_fecha_pago": fecha_pago.isoformat(),
        "p_observaciones": observaciones,
        "p_idempotency_key": idempotency_key or str(uuid.uuid4()),
        "p_aplicar_excedente": bool(aplicar_excedente),
    }
    response = client.rpc("registrar_pago", params).execute()
    return response.data


def list_payments_by_class(client: Any, clase_id: str) -> list[dict[str, Any]]:
    """Obtiene el historial cronológico de abonos de una clase específica."""
    response = (
        client.table("pagos")
        .select("id, clase_id, valor, fecha_pago, observaciones, fecha_creacion")
        .eq("clase_id", clase_id)
        .order("fecha_pago", desc=False)
        .order("fecha_creacion", desc=False)
        .execute()
    )
    return response.data or []


def list_all_payments(
    client: Any,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
) -> list[dict[str, Any]]:
    """Lista todos los movimientos de pago ordenados cronológicamente."""
    query = client.table("pagos").select("id, clase_id, valor, fecha_pago, observaciones, fecha_creacion")
    if fecha_inicio:
        query = query.gte("fecha_pago", fecha_inicio.isoformat())
    if fecha_fin:
        query = query.lte("fecha_pago", fecha_fin.isoformat())
    response = query.order("fecha_pago", desc=False).order("fecha_creacion", desc=False).execute()
    return response.data or []
