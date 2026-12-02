"""Utilidades de formato monetario COP y manejo de fechas en America/Bogota."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from config.settings import APP_TIMEZONE, CURRENCY_SYMBOL


def today_bogota() -> date:
    """Retorna la fecha actual en la zona horaria America/Bogota."""
    return datetime.now(APP_TIMEZONE).date()


def to_decimal(value: Any) -> Decimal:
    """Convierte cualquier valor numérico o texto a Decimal con precisión de 2 decimales."""
    if isinstance(value, Decimal):
        dec = value
    elif value is None or str(value).strip() == "":
        dec = Decimal("0")
    else:
        try:
            dec = Decimal(str(value).strip())
        except InvalidOperation as exc:
            raise ValueError(f"Valor numérico inválido: {value}") from exc
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_cop(amount: Any) -> str:
    """Formatea un valor en pesos colombianos (ej. $80.000 o $80.000,50)."""
    dec = to_decimal(amount)
    negative = dec < 0
    dec = abs(dec)
    if dec == dec.to_integral_value():
        formatted = f"{int(dec):,}".replace(",", ".")
    else:
        whole, frac = f"{dec:,.2f}".split(".")
        formatted = f"{whole.replace(',', '.')},{frac}"
    prefix = "-" if negative else ""
    return f"{prefix}{CURRENCY_SYMBOL}{formatted}"
