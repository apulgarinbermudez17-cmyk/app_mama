"""Estilos responsivos mobile-first y componentes reutilizables de interfaz."""

from __future__ import annotations

import streamlit as st

MOBILE_CSS = """
<style>
/* Contenedor optimizado para pantallas móviles y escritorio */
.block-container {
    padding-top: 4.2rem;
    padding-bottom: 3rem;
    max-width: 960px;
}

/* Evita zoom automático en iOS y mejora legibilidad táctil */
input, select, textarea {
    font-size: 16px !important;
}

/* Botones grandes y fáciles de tocar en celular */
div.stButton > button, div.stDownloadButton > button, div.stFormSubmitButton > button {
    min-height: 48px;
    border-radius: 10px;
    font-weight: 600;
    font-size: 1rem;
    width: 100%;
    padding: 0.6rem 1rem;
}

/* Tarjetas KPI limpias */
.kpi-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 0.9rem 1rem;
    margin-bottom: 0.65rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.kpi-label {
    font-size: 0.82rem;
    color: #475569;
    font-weight: 600;
    margin-bottom: 0.2rem;
}
.kpi-value {
    font-size: 1.35rem;
    font-weight: 700;
    color: #0F172A;
    line-height: 1.2;
}
.kpi-value.ok { color: #15803D; }
.kpi-value.warn { color: #B45309; }
.kpi-value.danger { color: #B91C1C; }
.kpi-value.primary { color: #1D4ED8; }

.summary-box {
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 12px;
    padding: 1rem;
    margin: 0.75rem 0;
}

/* Mejor espaciado entre secciones en móvil */
h1, h2, h3 {
    color: #0F172A;
    letter-spacing: -0.01em;
}

@media (max-width: 640px) {
    .block-container {
        padding-left: 0.85rem;
        padding-right: 0.85rem;
    }
    .kpi-value {
        font-size: 1.2rem;
    }
}
</style>
"""

MONTH_NAMES_ES = {
    1: "Enero",
    2: "Febrero",
    3: "Marzo",
    4: "Abril",
    5: "Mayo",
    6: "Junio",
    7: "Julio",
    8: "Agosto",
    9: "Septiembre",
    10: "Octubre",
    11: "Noviembre",
    12: "Diciembre",
}


def inject_mobile_styles() -> None:
    """Inyecta CSS responsivo pensado para teléfonos celulares."""
    st.markdown(MOBILE_CSS, unsafe_allow_html=True)


def render_kpi_card(label: str, value: str, tone: str = "") -> None:
    """Muestra una tarjeta de indicador limpia y legible en pantallas pequeñas."""
    tone_cls = f" {tone}" if tone else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value{tone_cls}">{value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
