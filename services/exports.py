"""Generación en memoria de los 5 reportes descargables en Excel (.xlsx)."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from services.reports import build_classes_dataframe, filter_classes
from utils.formatting import to_decimal

HEADER_FILL = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
TOTAL_FILL = PatternFill(start_color="E8F0FE", end_color="E8F0FE", fill_type="solid")
TOTAL_FONT = Font(bold=True, size=11)
COP_FORMAT = "$#,##0"


def _df_to_excel_bytes(
    df: pd.DataFrame,
    sheet_name: str,
    currency_cols: set[str],
    sum_cols: set[str] | None = None,
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]

    headers = list(df.columns)
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in df.itertuples(index=False, name=None):
        ws.append(list(row))

    last_data_row = ws.max_row
    for col_idx, col_name in enumerate(headers, start=1):
        if col_name in currency_cols:
            for r in range(2, last_data_row + 1):
                ws.cell(row=r, column=col_idx).number_format = COP_FORMAT

    if sum_cols and last_data_row >= 2:
        total_row_idx = last_data_row + 1
        ws.cell(row=total_row_idx, column=1, value="TOTAL").font = TOTAL_FONT
        ws.cell(row=total_row_idx, column=1).fill = TOTAL_FILL
        for col_idx, col_name in enumerate(headers, start=1):
            cell = ws.cell(row=total_row_idx, column=col_idx)
            cell.fill = TOTAL_FILL
            cell.font = TOTAL_FONT
            if col_name in sum_cols:
                col_letter = get_column_letter(col_idx)
                cell.value = f"=SUM({col_letter}2:{col_letter}{last_data_row})"
                if col_name in currency_cols:
                    cell.number_format = COP_FORMAT

    for col_idx, col_name in enumerate(headers, start=1):
        max_len = max(
            [len(str(col_name))]
            + [len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(2, ws.max_row + 1)]
        )
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 36)

    ws.freeze_panes = "A2"
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def export_full_classes_excel(classes_rows: list[dict[str, Any]]) -> bytes:
    """1. Historial completo de clases en Excel."""
    df = build_classes_dataframe(classes_rows, include_student_col=True)
    return _df_to_excel_bytes(
        df,
        sheet_name="Historial Clases",
        currency_cols={"Precio x hora", "Total", "Valor pendiente"},
        sum_cols={"Horas", "Total", "Valor pendiente"},
    )


def export_student_history_excel(classes_rows: list[dict[str, Any]], student_name: str) -> bytes:
    """2. Historial de un estudiante específico en Excel."""
    df = build_classes_dataframe(classes_rows, include_student_col=False)
    safe_name = f"Historial {student_name}".strip()[:31]
    return _df_to_excel_bytes(
        df,
        sheet_name=safe_name or "Historial Estudiante",
        currency_cols={"Precio x hora", "Total", "Valor pendiente"},
        sum_cols={"Horas", "Total", "Valor pendiente"},
    )


def export_pending_classes_excel(classes_rows: list[dict[str, Any]]) -> bytes:
    """3. Reporte de clases pendientes en Excel."""
    pending = filter_classes(classes_rows, solo_pendientes=True)
    df = build_classes_dataframe(pending, include_student_col=True)
    return _df_to_excel_bytes(
        df,
        sheet_name="Clases Pendientes",
        currency_cols={"Precio x hora", "Total", "Valor pendiente"},
        sum_cols={"Horas", "Total", "Valor pendiente"},
    )


def export_monthly_income_excel(monthly_df: pd.DataFrame) -> bytes:
    """4. Reporte mensual de ingresos en Excel."""
    return _df_to_excel_bytes(
        monthly_df,
        sheet_name="Ingresos Mensuales",
        currency_cols={"Generado", "Recibido", "Pendiente"},
        sum_cols={"Generado", "Recibido", "Pendiente"},
    )


def export_payments_history_excel(
    payments_rows: list[dict[str, Any]],
    classes_by_id: dict[str, dict[str, Any]] | None = None,
) -> bytes:
    """5. Historial de pagos y abonos en Excel."""
    classes_map = classes_by_id or {}
    records = []
    ordered = sorted(
        payments_rows,
        key=lambda p: (str(p.get("fecha_pago", "")), str(p.get("fecha_creacion", ""))),
    )
    for pay in ordered:
        clase = classes_map.get(str(pay.get("clase_id")), {})
        records.append(
            {
                "Fecha de pago": str(pay.get("fecha_pago", "")),
                "Estudiante": clase.get("nombre", ""),
                "Fecha de clase": str(clase.get("fecha", "")),
                "Valor pagado": float(to_decimal(pay.get("valor", 0))),
                "Observaciones": pay.get("observaciones") or "",
            }
        )
    df = pd.DataFrame(
        records,
        columns=["Fecha de pago", "Estudiante", "Fecha de clase", "Valor pagado", "Observaciones"],
    )
    return _df_to_excel_bytes(
        df,
        sheet_name="Historial Pagos",
        currency_cols={"Valor pagado"},
        sum_cols={"Valor pagado"},
    )
