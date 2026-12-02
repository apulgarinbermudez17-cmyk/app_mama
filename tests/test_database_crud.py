"""Pruebas de Etapa 2: verificación del esquema SQL y operaciones CRUD con cliente simulado."""

from __future__ import annotations

import pathlib
import sys
import unittest
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.classes import list_classes_summary, register_class, update_class
from database.payments import list_payments_by_class, register_payment
from database.students import create_student, list_students, set_student_active, update_student


@dataclass
class _Resp:
    data: Any


class FakeSupabaseClient:
    """Simulador en memoria que replica las reglas relacionales, vista y RPCs de schema.sql."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "estudiantes": [],
            "clases": [],
            "pagos": [],
        }

    def table(self, name: str) -> "_FakeTableQuery":
        return _FakeTableQuery(self, name)

    def rpc(self, fn_name: str, params: dict[str, Any]) -> "_FakeRpcCall":
        return _FakeRpcCall(self, fn_name, params)

    def _build_view_rows(self) -> list[dict[str, Any]]:
        students_by_id = {s["id"]: s for s in self.tables["estudiantes"]}
        rows = []
        for c in self.tables["clases"]:
            est = students_by_id[c["estudiante_id"]]
            total_pagado = sum(
                (Decimal(p["valor"]) for p in self.tables["pagos"] if p["clase_id"] == c["id"]),
                Decimal("0.00"),
            )
            total = Decimal(c["total"])
            pendiente = (total - total_pagado).quantize(Decimal("0.01"))
            if total_pagado >= total:
                estado = "Sí"
            elif total_pagado == 0:
                estado = "No"
            else:
                estado = "Pendiente"
            rows.append(
                {
                    "clase_id": c["id"],
                    "estudiante_id": c["estudiante_id"],
                    "nombre": est["nombre"],
                    "estudiante_activo": est["activo"],
                    "precio_hora": c["precio_hora"],
                    "horas": c["horas"],
                    "fecha": c["fecha"],
                    "total": str(total),
                    "total_pagado": str(total_pagado),
                    "pago": estado,
                    "valor_pendiente": str(pendiente),
                    "fecha_creacion": c["fecha_creacion"],
                    "fecha_actualizacion": c["fecha_actualizacion"],
                }
            )
        return rows


class _FakeTableQuery:
    def __init__(self, db: FakeSupabaseClient, table_name: str) -> None:
        self.db = db
        self.table_name = table_name
        self._op = "select"
        self._payload: Any = None
        self._filters: list[tuple[str, str, Any]] = []
        self._orders: list[tuple[str, bool]] = []

    def select(self, _cols: str) -> "_FakeTableQuery":
        self._op = "select"
        return self

    def insert(self, payload: dict[str, Any]) -> "_FakeTableQuery":
        self._op = "insert"
        self._payload = dict(payload)
        return self

    def update(self, payload: dict[str, Any]) -> "_FakeTableQuery":
        self._op = "update"
        self._payload = dict(payload)
        return self

    def eq(self, col: str, val: Any) -> "_FakeTableQuery":
        self._filters.append(("eq", col, val))
        return self

    def gte(self, col: str, val: Any) -> "_FakeTableQuery":
        self._filters.append(("gte", col, val))
        return self

    def lte(self, col: str, val: Any) -> "_FakeTableQuery":
        self._filters.append(("lte", col, val))
        return self

    def gt(self, col: str, val: Any) -> "_FakeTableQuery":
        self._filters.append(("gt", col, val))
        return self

    def order(self, col: str, desc: bool = False) -> "_FakeTableQuery":
        self._orders.append((col, desc))
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        for op, col, val in self._filters:
            rv = row.get(col)
            if op == "eq" and rv != val:
                return False
            if op == "gte" and str(rv) < str(val):
                return False
            if op == "lte" and str(rv) > str(val):
                return False
            if op == "gt" and Decimal(str(rv)) <= Decimal(str(val)):
                return False
        return True

    def execute(self) -> _Resp:
        now = datetime.now(timezone.utc).isoformat()
        if self._op == "insert":
            row = dict(self._payload)
            row.setdefault("id", str(uuid.uuid4()))
            row.setdefault("fecha_creacion", now)
            self.db.tables[self.table_name].append(row)
            return _Resp([row])

        if self._op == "update":
            updated = []
            for row in self.db.tables[self.table_name]:
                if self._matches(row):
                    if self.table_name == "clases":
                        nuevo_total = Decimal(self._payload["total"])
                        pagado = sum(
                            (Decimal(p["valor"]) for p in self.db.tables["pagos"] if p["clase_id"] == row["id"]),
                            Decimal("0.00"),
                        )
                        if pagado > nuevo_total:
                            raise ValueError(
                                f"Los pagos registrados (${pagado}) superan el nuevo total (${nuevo_total})."
                            )
                        row["fecha_actualizacion"] = now
                    row.update(self._payload)
                    updated.append(dict(row))
            return _Resp(updated)

        rows = (
            self.db._build_view_rows()
            if self.table_name == "v_clases_resumen"
            else [dict(r) for r in self.db.tables[self.table_name]]
        )
        rows = [r for r in rows if self._matches(r)]
        for col, desc in reversed(self._orders):
            rows.sort(key=lambda r: str(r.get(col, "")), reverse=desc)
        return _Resp(rows)


class _FakeRpcCall:
    def __init__(self, db: FakeSupabaseClient, fn_name: str, params: dict[str, Any]) -> None:
        self.db = db
        self.fn_name = fn_name
        self.params = params

    def execute(self) -> _Resp:
        now = datetime.now(timezone.utc).isoformat()
        if self.fn_name == "registrar_clase_con_pago":
            est = next(
                (s for s in self.db.tables["estudiantes"] if s["id"] == self.params["p_estudiante_id"]),
                None,
            )
            if not est:
                raise ValueError("Estudiante no encontrado.")
            if not est["activo"]:
                raise ValueError("Estudiante inactivo.")

            precio_hora = Decimal(est["precio_hora"])
            horas = Decimal(self.params["p_horas"])
            total = (precio_hora * horas).quantize(Decimal("0.01"))
            pago_inicial = Decimal(self.params["p_pago_inicial"])
            if pago_inicial > total:
                raise ValueError("El pago inicial supera el total de la clase.")

            clase_id = str(uuid.uuid4())
            self.db.tables["clases"].append(
                {
                    "id": clase_id,
                    "estudiante_id": est["id"],
                    "fecha": self.params["p_fecha"],
                    "precio_hora": str(precio_hora),
                    "horas": str(horas),
                    "total": str(total),
                    "fecha_creacion": now,
                    "fecha_actualizacion": now,
                }
            )
            pago_id = None
            if pago_inicial > 0:
                pago_id = str(uuid.uuid4())
                self.db.tables["pagos"].append(
                    {
                        "id": pago_id,
                        "clase_id": clase_id,
                        "valor": str(pago_inicial),
                        "fecha_pago": self.params["p_fecha_pago"],
                        "observaciones": self.params["p_observaciones"],
                        "idempotency_key": self.params["p_idempotency_key"],
                        "fecha_creacion": now,
                    }
                )
            return _Resp(
                {
                    "clase_id": clase_id,
                    "pago_id": pago_id,
                    "precio_hora": str(precio_hora),
                    "total": str(total),
                    "pago_inicial": str(pago_inicial),
                    "valor_pendiente": str(total - pago_inicial),
                }
            )

        if self.fn_name == "registrar_pago":
            idem = self.params.get("p_idempotency_key")
            if idem:
                existente = next((p for p in self.db.tables["pagos"] if p.get("idempotency_key") == idem), None)
                if existente:
                    return _Resp({"duplicado_evitado": True, "pago_id": existente["id"]})

            clase = next((c for c in self.db.tables["clases"] if c["id"] == self.params["p_clase_id"]), None)
            if not clase:
                raise ValueError("Clase no encontrada.")

            valor = Decimal(self.params["p_valor"])
            pagado = sum(
                (Decimal(p["valor"]) for p in self.db.tables["pagos"] if p["clase_id"] == clase["id"]),
                Decimal("0.00"),
            )
            saldo = Decimal(clase["total"]) - pagado
            if valor > saldo and not self.params.get("p_aplicar_excedente"):
                raise ValueError("El pago supera el saldo pendiente de la clase.")

            pago_id = str(uuid.uuid4())
            self.db.tables["pagos"].append(
                {
                    "id": pago_id,
                    "clase_id": clase["id"],
                    "valor": str(min(valor, saldo)),
                    "fecha_pago": self.params["p_fecha_pago"],
                    "observaciones": self.params["p_observaciones"],
                    "idempotency_key": idem,
                    "fecha_creacion": now,
                }
            )
            return _Resp({"duplicado_evitado": False, "pagos_creados": [{"pago_id": pago_id}]})

        raise NotImplementedError(self.fn_name)


class TestStage2Database(unittest.TestCase):
    def test_schema_sql_contains_all_required_objects(self) -> None:
        sql_text = (ROOT_DIR / "sql" / "schema.sql").read_text(encoding="utf-8")
        required_tokens = [
            "CREATE TABLE IF NOT EXISTS public.estudiantes",
            "CREATE TABLE IF NOT EXISTS public.clases",
            "CREATE TABLE IF NOT EXISTS public.pagos",
            "NUMERIC(12, 2)",
            "ON DELETE RESTRICT",
            "CREATE INDEX IF NOT EXISTS idx_clases_estudiante_fecha",
            "CREATE OR REPLACE VIEW public.v_clases_resumen",
            "CREATE OR REPLACE FUNCTION public.registrar_clase_con_pago",
            "CREATE OR REPLACE FUNCTION public.registrar_pago",
            "ENABLE ROW LEVEL SECURITY",
            "idempotency_key UUID UNIQUE",
        ]
        for token in required_tokens:
            self.assertIn(token, sql_text, f"Falta el objeto SQL esperado: {token}")

    def test_crud_and_three_student_scenario(self) -> None:
        db = FakeSupabaseClient()

        maria = create_student(db, "María", Decimal("40000"))
        juan = create_student(db, "Juan", Decimal("35000"))
        laura = create_student(db, "Laura", Decimal("45000"))

        # Evitar duplicados (sin importar tildes o mayúsculas)
        with self.assertRaises(ValueError):
            create_student(db, "maria ", Decimal("42000"))

        # Registrar las 3 clases del escenario de prueba
        c_maria = register_class(db, maria["id"], date(2026, 11, 10), Decimal("2"), pago_inicial=Decimal("30000"))
        register_class(db, juan["id"], date(2026, 11, 12), Decimal("1"), pago_inicial=Decimal("0"))
        register_class(db, laura["id"], date(2026, 11, 15), Decimal("2"), pago_inicial=Decimal("90000"))

        # Cambiar tarifa de María NO debe alterar su clase anterior
        update_student(db, maria["id"], precio_hora=Decimal("50000"))
        resumen = list_classes_summary(db)
        self.assertEqual(len(resumen), 3)
        self.assertEqual([r["nombre"] for r in resumen], ["María", "Juan", "Laura"])
        self.assertEqual(Decimal(resumen[0]["precio_hora"]), Decimal("40000"))
        self.assertEqual(resumen[0]["pago"], "Pendiente")
        self.assertEqual(Decimal(resumen[0]["valor_pendiente"]), Decimal("50000"))
        self.assertEqual(resumen[1]["pago"], "No")
        self.assertEqual(resumen[2]["pago"], "Sí")

        # Totales globales del escenario
        total_generado = sum(Decimal(r["total"]) for r in resumen)
        total_recibido = sum(Decimal(r["total_pagado"]) for r in resumen)
        total_pendiente = sum(Decimal(r["valor_pendiente"]) for r in resumen)
        self.assertEqual(total_generado, Decimal("205000"))
        self.assertEqual(total_recibido, Decimal("120000"))
        self.assertEqual(total_pendiente, Decimal("85000"))

        # Bloquear edición de clase si el nuevo total queda por debajo de los pagos existentes
        with self.assertRaises(ValueError):
            update_class(db, c_maria["clase_id"], date(2026, 11, 10), Decimal("10000"), Decimal("2"))

        # Completar abonos de María y validar protección contra pagos duplicados
        idem_key = str(uuid.uuid4())
        r1 = register_payment(db, c_maria["clase_id"], Decimal("20000"), date(2026, 11, 18), idempotency_key=idem_key)
        r2 = register_payment(db, c_maria["clase_id"], Decimal("20000"), date(2026, 11, 18), idempotency_key=idem_key)
        self.assertFalse(r1["duplicado_evitado"])
        self.assertTrue(r2["duplicado_evitado"])

        register_payment(db, c_maria["clase_id"], Decimal("30000"), date(2026, 11, 20))
        abonos_maria = list_payments_by_class(db, c_maria["clase_id"])
        self.assertEqual(len(abonos_maria), 3)

        maria_actual = list_classes_summary(db, estudiante_id=maria["id"])[0]
        self.assertEqual(maria_actual["pago"], "Sí")
        self.assertEqual(Decimal(maria_actual["valor_pendiente"]), Decimal("0"))

        # Desactivar estudiante conserva su historial
        set_student_active(db, juan["id"], False)
        self.assertEqual(len(list_students(db, only_active=True)), 2)
        self.assertEqual(len(list_classes_summary(db, estudiante_id=juan["id"])), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
