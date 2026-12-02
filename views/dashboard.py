"""Módulo 1: Dashboard financiero con filtros, 8 indicadores y gráficos Plotly."""

from __future__ import annotations

from typing import Any

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database.classes import list_classes_summary
from database.payments import list_all_payments
from database.students import list_students
from services.calculations import compute_dashboard_metrics, compute_monthly_breakdown
from services.exports import export_monthly_income_excel
from services.reports import filter_classes
from utils.formatting import format_cop, today_bogota
from utils.ui import MONTH_NAMES_ES, render_kpi_card


def render_dashboard(client: Any) -> None:
    st.subheader("Resumen financiero")

    all_classes = list_classes_summary(client)
    all_students = list_students(client, only_active=False)
    all_payments = list_all_payments(client)

    # Filtros compactos (Año, Mes, Estudiante)
    years = sorted(
        {int(str(c["fecha"])[:4]) for c in all_classes if c.get("fecha")} | {today_bogota().year},
        reverse=True,
    )
    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        year_opt = st.selectbox("Año", ["Todos"] + years, index=0, key="dash_year")
    with col_f2:
        month_labels = ["Todos"] + [f"{m:02d} - {MONTH_NAMES_ES[m]}" for m in range(1, 13)]
        month_opt = st.selectbox("Mes", month_labels, index=0, key="dash_month")
    with col_f3:
        student_options = {"Todos": None}
        for s in all_students:
            label = s["nombre"] if s["activo"] else f"{s['nombre']} (Inactivo)"
            student_options[label] = s["id"]
        student_label = st.selectbox("Estudiante", list(student_options.keys()), index=0, key="dash_student")

    selected_year = None if year_opt == "Todos" else int(year_opt)
    selected_month = None if month_opt == "Todos" else int(month_opt.split(" - ")[0])
    selected_student_id = student_options[student_label]

    filtered_classes = filter_classes(
        all_classes,
        year=selected_year,
        month=selected_month,
        estudiante_id=selected_student_id,
    )
    filtered_class_ids = {c["clase_id"] for c in filtered_classes}
    filtered_payments = [p for p in all_payments if p["clase_id"] in filtered_class_ids]

    metrics = compute_dashboard_metrics(
        filtered_classes,
        total_students_count=len(all_students) if selected_student_id is None else 1,
    )

    # 8 Indicadores en tarjetas de 2 columnas (móvil-friendly)
    r1_c1, r1_c2 = st.columns(2)
    with r1_c1:
        render_kpi_card("Total generado por clases", format_cop(metrics["total_generado"]), "primary")
    with r1_c2:
        render_kpi_card("Total efectivamente recibido", format_cop(metrics["total_recibido"]), "ok")

    r2_c1, r2_c2 = st.columns(2)
    with r2_c1:
        tone_pend = "danger" if metrics["total_pendiente"] > 0 else "ok"
        render_kpi_card("Total pendiente de pago", format_cop(metrics["total_pendiente"]), tone_pend)
    with r2_c2:
        render_kpi_card("Clases impartidas", str(metrics["num_clases"]))

    r3_c1, r3_c2 = st.columns(2)
    with r3_c1:
        render_kpi_card("Estudiantes registrados", str(metrics["num_estudiantes"]))
    with r3_c2:
        render_kpi_card("Clases pagadas (Sí)", str(metrics["clases_pagadas"]), "ok")

    r4_c1, r4_c2 = st.columns(2)
    with r4_c1:
        render_kpi_card("Parcialmente pagadas (Pendiente)", str(metrics["clases_parciales"]), "warn")
    with r4_c2:
        render_kpi_card("Sin pagar (No)", str(metrics["clases_sin_pagar"]), "danger")

    if not filtered_classes:
        st.info("No hay clases registradas para los filtros seleccionados.")
        return

    st.markdown("#### Evolución mensual (COP)")
    monthly_df = compute_monthly_breakdown(filtered_classes, filtered_payments)
    if not monthly_df.empty:
        fig_bar = go.Figure()
        fig_bar.add_trace(go.Bar(name="Generado", x=monthly_df["Mes"], y=monthly_df["Generado"], marker_color="#2563EB"))
        fig_bar.add_trace(go.Bar(name="Recibido", x=monthly_df["Mes"], y=monthly_df["Recibido"], marker_color="#16A34A"))
        fig_bar.add_trace(go.Bar(name="Pendiente", x=monthly_df["Mes"], y=monthly_df["Pendiente"], marker_color="#DC2626"))
        fig_bar.update_layout(
            barmode="group",
            height=330,
            margin=dict(l=10, r=10, t=20, b=30),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
            yaxis_title="COP",
            xaxis_title="Mes",
        )
        st.plotly_chart(fig_bar, use_container_width=True)

        st.download_button(
            label="Descargar reporte mensual de ingresos (Excel)",
            data=export_monthly_income_excel(monthly_df),
            file_name="reporte_mensual_ingresos.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    st.markdown("#### Distribución de clases por estado de pago")
    status_data = [
        {"Estado": "Pagada (Sí)", "Cantidad": metrics["clases_pagadas"]},
        {"Estado": "Abono parcial (Pendiente)", "Cantidad": metrics["clases_parciales"]},
        {"Estado": "Sin pagar (No)", "Cantidad": metrics["clases_sin_pagar"]},
    ]
    fig_pie = px.pie(
        status_data,
        names="Estado",
        values="Cantidad",
        hole=0.45,
        color="Estado",
        color_discrete_map={
            "Pagada (Sí)": "#16A34A",
            "Abono parcial (Pendiente)": "#D97706",
            "Sin pagar (No)": "#DC2626",
        },
    )
    fig_pie.update_layout(
        height=300,
        margin=dict(l=10, r=10, t=10, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_pie, use_container_width=True)
