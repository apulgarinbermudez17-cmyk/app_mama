"""Pruebas unitarias de pagos completos, abonos parciales y control de excedentes."""

from __future__ import annotations

import pathlib
import sys
import unittest
from decimal import Decimal

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from services.validations import BusinessValidationError, validate_payment_input


class TestPaymentsWorkflow(unittest.TestCase):
    def test_maria_step_by_step_partial_payments(self) -> None:
        total = Decimal("80000")
        pagado = Decimal("0")

        # Primer abono: $30.000 -> Pendiente $50.000
        step1 = validate_payment_input(Decimal("30000"), total, pagado)
        self.assertEqual(step1["nuevo_saldo"], Decimal("50000.00"))
        self.assertEqual(step1["nuevo_estado"], "Pendiente")
        pagado += step1["abono_en_clase"]

        # Segundo abono: $20.000 -> Pendiente $30.000
        step2 = validate_payment_input(Decimal("20000"), total, pagado)
        self.assertEqual(step2["nuevo_saldo"], Decimal("30000.00"))
        self.assertEqual(step2["nuevo_estado"], "Pendiente")
        pagado += step2["abono_en_clase"]

        # Tercer abono: $30.000 -> Pendiente $0, estado 'Sí'
        step3 = validate_payment_input(Decimal("30000"), total, pagado)
        self.assertEqual(step3["nuevo_saldo"], Decimal("0.00"))
        self.assertEqual(step3["nuevo_estado"], "Sí")

    def test_excess_payment_blocked_until_confirmed(self) -> None:
        with self.assertRaises(BusinessValidationError):
            validate_payment_input(Decimal("60000"), Decimal("80000"), Decimal("30000"), allow_excess=False)

        confirmed = validate_payment_input(Decimal("60000"), Decimal("80000"), Decimal("30000"), allow_excess=True)
        self.assertTrue(confirmed["es_excedente"])
        self.assertEqual(confirmed["abono_en_clase"], Decimal("50000.00"))
        self.assertEqual(confirmed["excedente"], Decimal("10000.00"))
        self.assertEqual(confirmed["nuevo_saldo"], Decimal("0.00"))
        self.assertEqual(confirmed["nuevo_estado"], "Sí")

    def test_reject_payment_on_paid_class_or_non_positive(self) -> None:
        with self.assertRaises(BusinessValidationError):
            validate_payment_input(Decimal("0"), Decimal("80000"), Decimal("0"))
        with self.assertRaises(BusinessValidationError):
            validate_payment_input(Decimal("10000"), Decimal("80000"), Decimal("80000"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
