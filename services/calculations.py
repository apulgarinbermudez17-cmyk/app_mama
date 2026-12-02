"""Cálculos financieros exactos con Decimal para clases, pagos y dashboard."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable

import pandas as pd

from utils.formatting import to_decimal


def calculate_class_total(precio_hora: Decimal, horas: Decimal) -> Decimal:
    """Calcula Total = Precio x hora * Horas con redondeo financiero exacto."""
    ph = to_decimal(precio_hora)
    hrs = to_decimal(horas)
    if ph <= Decimal("0"):
        raise ValueError("El precio por hora debe ser mayor a cero.")
    if hrs <= Decimal("0"):
        raise ValueError("Las horas deben ser mayores a cero.")
    return (ph * hrs).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_pending_balance(total: Decimal, pagos_recibidos: Iterable[Decimal]) -> Decimal:
    """Calcula Valor pendiente = Total - suma de pagos asociados a la clase."""
    total_dec = to_decimal(total)
    total_pagado = sum((to_decimal(p) for p in pagos_recibidos), Decimal("0.00"))
    pendiente = (total_dec - total_pagado).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return max(pendiente, Decimal("0.00"))


def determine_payment_status(total: Decimal, total_pagado: Decimal) -> str:
    """Determina el estado de pago: 'Sí', 'No' o 'Pendiente'."""
    total_dec = to_decimal(total)
    pagado_dec = to_decimal(total_pagado)
    if pagado_dec <= Decimal("0"):
        return "No"
    if pagado_dec >= total_dec:
        return "Sí"
    return "Pendiente"


def compute_dashboard_metrics(
    classes_rows: list[dict[str, Any]],
    total_students_count: int | None = None,
) -> dict[str, Any]:
    """Calcula los 8 indicadores principales del Dashboard."""
    total_generado = Decimal("0.00")
    total_recibido = Decimal("0.00")
    total_pendiente = Decimal("0.00")
    clases_pagadas = 0
    clases_parciales = 0
    clases_sin_pagar = 0
    student_ids: set[str] = set()

    for row in classes_rows:
        total = to_decimal(row.get("total", 0))
        pagado = to_decimal(row.get("total_pagado", 0))
        pendiente = to_decimal(row.get("valor_pendiente", total - pagado))
        estado = row.get("pago") or determine_payment_status(total, pagado)

        total_generado += total
        total_recibido += pagado
        total_pendiente += pendiente

        if row.get("estudiante_id"):
            student_ids.add(str(row["estudiante_id"]))

        if estado == "Sí":
            clases_pagadas += 1
        elif estado == "Pendiente":
            clases_parciales += 1
        else:
            clases_sin_pagar += 1

    return {
        "total_generado": total_generado.quantize(Decimal("0.01")),
        "total_recibido": total_recibido.quantize(Decimal("0.01")),
        "total_pendiente": total_pendiente.quantize(Decimal("0.01")),
        "num_clases": len(classes_rows),
        "num_estudiantes": total_students_count if total_students_count is not None else len(student_ids),
        "clases_pagadas": clases_pagadas,
        "clases_parciales": clases_parciales,
        "clases_sin_pagar": clases_sin_pagar,
    }


def compute_monthly_breakdown(
    classes_rows: list[dict[str, Any]],
    payments_rows: list[dict[str, Any]] | None = None,
) -> pd.DataFrame:
    """Agrupa valor generado, valor pendiente e ingresos recibidos por mes (YYYY-MM)."""
    monthly: dict[str, dict[str, Decimal]] = {}

    def _ensure_month(ym: str) -> dict[str, Decimal]:
        if ym not in monthly:
            monthly[ym] = {
                "generado": Decimal("0.00"),
                "recibido": Decimal("0.00"),
                "pendiente": Decimal("0.00"),
            }
        return monthly[ym]

    for row in classes_rows:
        ym = str(row["fecha"])[:7]
        bucket = _ensure_month(ym)
        bucket["generado"] += to_decimal(row.get("total", 0))
        bucket["pendiente"] += to_decimal(row.get("valor_pendiente", 0))
        if payments_rows is None:
            bucket["recibido"] += to_decimal(row.get("total_pagado", 0))

    if payments_rows is not None:
        for pay in payments_rows:
            ym = str(pay["fecha_pago"])[:7]
            bucket = _ensure_month(ym)
            bucket["recibido"] += to_decimal(pay.get("valor", 0))

    if not monthly:
        return pd.DataFrame(columns=["Mes", "Generado", "Recibido", "Pendiente"])

    records = [
        {
            "Mes": ym,
            "Generado": float(vals["generado"]),
            "Recibido": float(vals["recibido"]),
            "Pendiente": float(vals["pendiente"]),
        }
        for ym, vals in sorted(monthly.items())
    ]
    return pd.DataFrame(records)
