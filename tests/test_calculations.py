"""Pruebas unitarias de cálculos financieros y validaciones."""

from __future__ import annotations

import pathlib
import sys
import unittest
from decimal import Decimal

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from services.calculations import (
    calculate_class_total,
    calculate_pending_balance,
    determine_payment_status,
)
from services.validations import (
    BusinessValidationError,
    validate_class_edit,
    validate_class_registration,
    validate_student_input,
)
from utils.formatting import format_cop


class TestCalculationsAndValidations(unittest.TestCase):
    def test_calculate_class_total(self) -> None:
        self.assertEqual(calculate_class_total(Decimal("40000"), Decimal("2")), Decimal("80000.00"))
        self.assertEqual(calculate_class_total(Decimal("35000"), Decimal("1.5")), Decimal("52500.00"))

    def test_reject_zero_or_negative_hours_and_price(self) -> None:
        with self.assertRaises(ValueError):
            calculate_class_total(Decimal("40000"), Decimal("0"))
        with self.assertRaises(ValueError):
            calculate_class_total(Decimal("40000"), Decimal("-1"))
        with self.assertRaises(ValueError):
            calculate_class_total(Decimal("-5000"), Decimal("1"))

    def test_pending_balance_and_status(self) -> None:
        total = Decimal("80000")
        self.assertEqual(calculate_pending_balance(total, []), Decimal("80000.00"))
        self.assertEqual(determine_payment_status(total, Decimal("0")), "No")

        self.assertEqual(calculate_pending_balance(total, [Decimal("30000")]), Decimal("50000.00"))
        self.assertEqual(determine_payment_status(total, Decimal("30000")), "Pendiente")

        self.assertEqual(
            calculate_pending_balance(total, [Decimal("30000"), Decimal("20000"), Decimal("30000")]),
            Decimal("0.00"),
        )
        self.assertEqual(determine_payment_status(total, Decimal("80000")), "Sí")

    def test_student_duplicate_validation(self) -> None:
        clean, price = validate_student_input("  Sofía  Pérez ", "45000", existing_names=["María", "Juan"])
        self.assertEqual(clean, "Sofía Pérez")
        self.assertEqual(price, Decimal("45000.00"))

        with self.assertRaises(BusinessValidationError):
            validate_student_input("maria", "40000", existing_names=["María"])

    def test_class_registration_and_edit_validations(self) -> None:
        summary = validate_class_registration(Decimal("40000"), Decimal("2"), Decimal("30000"))
        self.assertEqual(summary["total"], Decimal("80000.00"))
        self.assertEqual(summary["valor_pendiente"], Decimal("50000.00"))
        self.assertEqual(summary["estado_pago"], "Pendiente")

        with self.assertRaises(BusinessValidationError):
            validate_class_registration(Decimal("40000"), Decimal("2"), Decimal("90000"))

        # Bloquear edición si pagos existentes superan el nuevo total
        with self.assertRaises(BusinessValidationError):
            validate_class_edit(Decimal("20000"), Decimal("1"), Decimal("30000"))

        self.assertEqual(validate_class_edit(Decimal("40000"), Decimal("1.5"), Decimal("30000")), Decimal("60000.00"))

    def test_format_cop(self) -> None:
        self.assertEqual(format_cop(Decimal("80000")), "$80.000")
        self.assertEqual(format_cop(Decimal("205000.00")), "$205.000")


if __name__ == "__main__":
    unittest.main(verbosity=2)
