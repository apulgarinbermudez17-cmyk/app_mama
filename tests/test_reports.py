"""Pruebas unitarias de reportes, orden cronológico, dashboard y exportaciones Excel."""

from __future__ import annotations

import pathlib
import sys
import unittest
from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from services.calculations import compute_dashboard_metrics, compute_monthly_breakdown
from services.exports import (
    export_full_classes_excel,
    export_monthly_income_excel,
    export_payments_history_excel,
    export_pending_classes_excel,
    export_student_history_excel,
)
from services.reports import (
    build_classes_dataframe,
    compute_student_history_summary,
    filter_classes,
)


class TestReportsAndExports(unittest.TestCase):
    def setUp(self) -> None:
        # Escenario requerido (desordenado intencionalmente para validar orden cronológico)
        self.classes_rows = [
            {
                "clase_id": "c-laura",
                "estudiante_id": "e-laura",
                "nombre": "Laura",
                "precio_hora": "45000",
                "horas": "2",
                "fecha": "2026-11-20",
                "total": "90000",
                "total_pagado": "90000",
                "pago": "Sí",
                "valor_pendiente": "0",
                "fecha_creacion": "2026-11-20T10:00:00Z",
            },
            {
                "clase_id": "c-maria",
                "estudiante_id": "e-maria",
                "nombre": "María",
                "precio_hora": "40000",
                "horas": "2",
                "fecha": "2026-11-05",
                "total": "80000",
                "total_pagado": "30000",
                "pago": "Pendiente",
                "valor_pendiente": "50000",
                "fecha_creacion": "2026-11-05T10:00:00Z",
            },
            {
                "clase_id": "c-juan",
                "estudiante_id": "e-juan",
                "nombre": "Juan",
                "precio_hora": "35000",
                "horas": "1",
                "fecha": "2026-11-12",
                "total": "35000",
                "total_pagado": "0",
                "pago": "No",
                "valor_pendiente": "35000",
                "fecha_creacion": "2026-11-12T10:00:00Z",
            },
        ]
        self.payments_rows = [
            {
                "id": "p-1",
                "clase_id": "c-maria",
                "valor": "30000",
                "fecha_pago": "2026-11-06",
                "observaciones": "Primer abono",
                "fecha_creacion": "2026-11-06T12:00:00Z",
            },
            {
                "id": "p-2",
                "clase_id": "c-laura",
                "valor": "90000",
                "fecha_pago": "2026-11-20",
                "observaciones": "Pago completo",
                "fecha_creacion": "2026-11-20T12:00:00Z",
            },
        ]

    def test_dashboard_three_student_scenario(self) -> None:
        metrics = compute_dashboard_metrics(self.classes_rows, total_students_count=3)
        self.assertEqual(metrics["total_generado"], Decimal("205000.00"))
        self.assertEqual(metrics["total_recibido"], Decimal("120000.00"))
        self.assertEqual(metrics["total_pendiente"], Decimal("85000.00"))
        self.assertEqual(metrics["num_clases"], 3)
        self.assertEqual(metrics["num_estudiantes"], 3)
        self.assertEqual(metrics["clases_pagadas"], 1)
        self.assertEqual(metrics["clases_parciales"], 1)
        self.assertEqual(metrics["clases_sin_pagar"], 1)

    def test_chronological_order_oldest_to_newest(self) -> None:
        df = build_classes_dataframe(self.classes_rows, include_student_col=True)
        self.assertEqual(
            list(df.columns),
            ["Nombre", "Precio x hora", "Horas", "Fecha", "Total", "Pago", "Valor pendiente"],
        )
        self.assertEqual(list(df["Fecha"]), ["2026-11-05", "2026-11-12", "2026-11-20"])
        self.assertEqual(list(df["Nombre"]), ["María", "Juan", "Laura"])

    def test_filters_and_student_summary(self) -> None:
        pendientes = filter_classes(self.classes_rows, solo_pendientes=True)
        self.assertEqual([r["nombre"] for r in pendientes], ["María", "Juan"])

        solo_maria = filter_classes(self.classes_rows, estudiante_id="e-maria")
        resumen_maria = compute_student_history_summary(solo_maria)
        self.assertEqual(resumen_maria["total_generado"], Decimal("80000.00"))
        self.assertEqual(resumen_maria["total_recibido"], Decimal("30000.00"))
        self.assertEqual(resumen_maria["total_pendiente"], Decimal("50000.00"))

        por_fecha = filter_classes(self.classes_rows, fecha_exacta=date(2026, 11, 12))
        self.assertEqual(len(por_fecha), 1)
        self.assertEqual(por_fecha[0]["nombre"], "Juan")

    def test_all_five_excel_exports(self) -> None:
        monthly_df = compute_monthly_breakdown(self.classes_rows, self.payments_rows)
        classes_by_id = {c["clase_id"]: c for c in self.classes_rows}

        files = {
            "full": export_full_classes_excel(self.classes_rows),
            "student": export_student_history_excel([self.classes_rows[1]], "María"),
            "pending": export_pending_classes_excel(self.classes_rows),
            "monthly": export_monthly_income_excel(monthly_df),
            "payments": export_payments_history_excel(self.payments_rows, classes_by_id),
        }

        for name, content in files.items():
            wb = load_workbook(BytesIO(content))
            ws = wb.active
            self.assertGreaterEqual(ws.max_row, 2, f"Excel '{name}' quedó sin filas.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
