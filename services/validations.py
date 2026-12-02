"""Validaciones de reglas de negocio antes de escribir en la base de datos."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Iterable

from database.students import normalize_student_name
from services.calculations import calculate_class_total, determine_payment_status
from utils.formatting import format_cop, to_decimal


class BusinessValidationError(ValueError):
    """Error de validación de regla de negocio con mensaje claro para el usuario."""


def validate_student_input(
    nombre: str,
    precio_hora: Any,
    existing_names: Iterable[str] = (),
    current_name: str | None = None,
) -> tuple[str, Decimal]:
    """Valida nombre no vacío, sin duplicados y precio por hora positivo."""
    clean_name = " ".join((nombre or "").strip().split())
    if not clean_name:
        raise BusinessValidationError("El nombre del estudiante es obligatorio.")

    precio_dec = to_decimal(precio_hora)
    if precio_dec <= Decimal("0"):
        raise BusinessValidationError("El precio por hora debe ser mayor a cero.")

    target_norm = normalize_student_name(clean_name)
    current_norm = normalize_student_name(current_name) if current_name else None
    for existing in existing_names:
        existing_norm = normalize_student_name(existing)
        if existing_norm == target_norm and existing_norm != current_norm:
            raise BusinessValidationError(
                f"Ya existe un estudiante registrado con el nombre '{existing}'."
            )

    return clean_name, precio_dec


def validate_class_registration(
    precio_hora: Any,
    horas: Any,
    pago_inicial: Any = Decimal("0"),
) -> dict[str, Any]:
    """Valida los datos del formulario de registro de clase y calcula el resumen previo."""
    precio_dec = to_decimal(precio_hora)
    horas_dec = to_decimal(horas)
    pago_dec = to_decimal(pago_inicial)

    if precio_dec <= Decimal("0"):
        raise BusinessValidationError("La tarifa por hora debe ser mayor a cero.")
    if horas_dec <= Decimal("0"):
        raise BusinessValidationError("Las horas de la clase deben ser mayores a cero.")
    if pago_dec < Decimal("0"):
        raise BusinessValidationError("El pago inicial no puede ser negativo.")

    total = calculate_class_total(precio_dec, horas_dec)
    if pago_dec > total:
        excedente = (pago_dec - total).quantize(Decimal("0.01"))
        raise BusinessValidationError(
            f"El pago inicial ({format_cop(pago_dec)}) supera el valor total de la clase "
            f"({format_cop(total)}) por {format_cop(excedente)}."
        )

    pendiente = (total - pago_dec).quantize(Decimal("0.01"))
    estado = determine_payment_status(total, pago_dec)
    return {
        "precio_hora": precio_dec,
        "horas": horas_dec,
        "total": total,
        "pago_inicial": pago_dec,
        "valor_pendiente": pendiente,
        "estado_pago": estado,
    }


def validate_payment_input(
    valor: Any,
    total_clase: Any,
    total_pagado_actual: Any,
    allow_excess: bool = False,
) -> dict[str, Any]:
    """Valida un pago o abono y detecta excedentes antes de confirmar."""
    valor_dec = to_decimal(valor)
    total_dec = to_decimal(total_clase)
    pagado_dec = to_decimal(total_pagado_actual)

    if valor_dec <= Decimal("0"):
        raise BusinessValidationError("El valor recibido debe ser mayor a cero.")

    saldo_actual = max((total_dec - pagado_dec).quantize(Decimal("0.01")), Decimal("0.00"))
    if saldo_actual <= Decimal("0"):
        raise BusinessValidationError("Esta clase ya se encuentra completamente pagada.")

    excedente = max((valor_dec - saldo_actual).quantize(Decimal("0.01")), Decimal("0.00"))
    if excedente > Decimal("0") and not allow_excess:
        raise BusinessValidationError(
            f"El monto ingresado ({format_cop(valor_dec)}) supera el saldo pendiente "
            f"({format_cop(saldo_actual)}) por {format_cop(excedente)}. "
            "Confirma si deseas aplicar el excedente a otras clases pendientes."
        )

    abono_en_clase = min(valor_dec, saldo_actual)
    nuevo_pagado = (pagado_dec + abono_en_clase).quantize(Decimal("0.01"))
    nuevo_saldo = (total_dec - nuevo_pagado).quantize(Decimal("0.01"))
    nuevo_estado = determine_payment_status(total_dec, nuevo_pagado)

    return {
        "valor_total_ingresado": valor_dec,
        "abono_en_clase": abono_en_clase,
        "es_excedente": excedente > Decimal("0"),
        "excedente": excedente,
        "nuevo_saldo": nuevo_saldo,
        "nuevo_estado": nuevo_estado,
    }


def validate_class_edit(
    nuevo_precio_hora: Any,
    nuevas_horas: Any,
    total_pagado_actual: Any,
) -> Decimal:
    """Valida la edición de una clase asegurando que los pagos existentes no superen el nuevo total."""
    precio_dec = to_decimal(nuevo_precio_hora)
    horas_dec = to_decimal(nuevas_horas)
    pagado_dec = to_decimal(total_pagado_actual)

    if precio_dec <= Decimal("0"):
        raise BusinessValidationError("El precio por hora debe ser mayor a cero.")
    if horas_dec <= Decimal("0"):
        raise BusinessValidationError("Las horas deben ser mayores a cero.")

    nuevo_total = calculate_class_total(precio_dec, horas_dec)
    if pagado_dec > nuevo_total:
        raise BusinessValidationError(
            f"No se puede guardar el cambio: esta clase ya tiene pagos registrados por "
            f"{format_cop(pagado_dec)}, lo cual supera el nuevo total ({format_cop(nuevo_total)})."
        )
    return nuevo_total
