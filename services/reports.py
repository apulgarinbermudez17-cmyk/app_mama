"""Consultas filtradas, orden cronológico y tablas de presentación."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd

from services.calculations import compute_dashboard_metrics
from utils.formatting import to_decimal


def sort_classes_chronologically(classes_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ordena las clases estrictamente de la más antigua a la más reciente."""
    return sorted(
        classes_rows,
        key=lambda r: (str(r.get("fecha", "")), str(r.get("fecha_creacion", ""))),
    )


def filter_classes(
    classes_rows: list[dict[str, Any]],
    year: int | None = None,
    month: int | None = None,
    estudiante_id: str | None = None,
    nombre_query: str | None = None,
    fecha_exacta: date | None = None,
    estado_pago: str | None = None,
    solo_pendientes: bool = False,
) -> list[dict[str, Any]]:
    """Filtra clases en memoria conservando el orden cronológico ascendente."""
    filtered: list[dict[str, Any]] = []
    q = (nombre_query or "").strip().lower()

    for row in classes_rows:
        fecha_str = str(row.get("fecha", ""))
        if year is not None and (len(fecha_str) < 4 or int(fecha_str[:4]) != year):
            continue
        if month is not None and (len(fecha_str) < 7 or int(fecha_str[5:7]) != month):
            continue
        if fecha_exacta is not None and fecha_str != fecha_exacta.isoformat():
            continue
        if estudiante_id and str(row.get("estudiante_id")) != str(estudiante_id):
            continue
        if q and q not in str(row.get("nombre", "")).lower():
            continue
        if solo_pendientes and to_decimal(row.get("valor_pendiente", 0)) <= Decimal("0"):
            continue
        if not solo_pendientes and estado_pago and estado_pago != "Todos" and row.get("pago") != estado_pago:
            continue
        filtered.append(row)

    return sort_classes_chronologically(filtered)


def build_classes_dataframe(
    classes_rows: list[dict[str, Any]],
    include_student_col: bool = True,
) -> pd.DataFrame:
    """Construye el DataFrame con las 7 columnas visibles (o 6 para historial de un estudiante)."""
    ordered = sort_classes_chronologically(classes_rows)
    columns_7 = ["Nombre", "Precio x hora", "Horas", "Fecha", "Total", "Pago", "Valor pendiente"]
    columns_6 = ["Fecha", "Precio x hora", "Horas", "Total", "Pago", "Valor pendiente"]
    cols = columns_7 if include_student_col else columns_6

    if not ordered:
        return pd.DataFrame(columns=cols)

    records = []
    for row in ordered:
        rec = {
            "Fecha": str(row["fecha"]),
            "Precio x hora": float(to_decimal(row["precio_hora"])),
            "Horas": float(to_decimal(row["horas"])),
            "Total": float(to_decimal(row["total"])),
            "Pago": row["pago"],
            "Valor pendiente": float(to_decimal(row["valor_pendiente"])),
        }
        if include_student_col:
            rec = {"Nombre": row["nombre"], **rec}
        records.append(rec)

    return pd.DataFrame(records, columns=cols)


def compute_student_history_summary(classes_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Resumen al final del historial de un estudiante (7 métricas requeridas)."""
    metrics = compute_dashboard_metrics(classes_rows)
    return {
        "num_clases": metrics["num_clases"],
        "total_generado": metrics["total_generado"],
        "total_recibido": metrics["total_recibido"],
        "total_pendiente": metrics["total_pendiente"],
        "clases_pagadas": metrics["clases_pagadas"],
        "clases_parciales": metrics["clases_parciales"],
        "clases_sin_pagar": metrics["clases_sin_pagar"],
    }
