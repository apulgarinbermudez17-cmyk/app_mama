"""Módulo 5: Historial cronológico, filtros, edición validada y descargas Excel."""

from __future__ import annotations

from datetime import date
from typing import Any

import streamlit as st

from database.classes import list_classes_summary, update_class
from database.payments import list_all_payments
from database.students import list_students
from services.exports import (
    export_full_classes_excel,
    export_payments_history_excel,
    export_pending_classes_excel,
    export_student_history_excel,
)
from services.reports import (
    build_classes_dataframe,
    compute_student_history_summary,
    filter_classes,
)
from services.validations import BusinessValidationError, validate_class_edit
from utils.formatting import format_cop, to_decimal, today_bogota
from utils.ui import MONTH_NAMES_ES, render_kpi_card


def _format_display_table(df):
    display = df.copy()
    for col in ["Precio x hora", "Total", "Valor pendiente"]:
        if col in display.columns:
            display[col] = display[col].apply(format_cop)
    return display


def render_history(client: Any) -> None:
    st.subheader("Historial y consultas")

    all_classes = list_classes_summary(client)
    all_students = list_students(client, only_active=False)

    # Buscador y filtros
    col_s1, col_s2 = st.columns(2)
    with col_s1:
        nombre_query = st.text_input("Buscar estudiante por nombre", placeholder="Ej. María", key="hist_search")
    with col_s2:
        student_opts = {"Todos los estudiantes": None}
        for s in all_students:
            if not nombre_query or nombre_query.strip().lower() in s["nombre"].lower():
                label = s["nombre"] if s["activo"] else f"{s['nombre']} (Inactivo)"
                student_opts[label] = s
        selected_student_label = st.selectbox("Estudiante", list(student_opts.keys()), key="hist_student_select")
        selected_student = student_opts[selected_student_label]

    years = sorted(
        {int(str(c["fecha"])[:4]) for c in all_classes if c.get("fecha")} | {today_bogota().year},
        reverse=True,
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        year_opt = st.selectbox("Año", ["Todos"] + years, key="hist_year")
    with c2:
        month_labels = ["Todos"] + [f"{m:02d} - {MONTH_NAMES_ES[m]}" for m in range(1, 13)]
        month_opt = st.selectbox("Mes", month_labels, key="hist_month")
    with c3:
        estado_opt = st.selectbox("Estado de pago", ["Todos", "Sí", "Pendiente", "No"], key="hist_status")

    c4, c5 = st.columns(2)
    with c4:
        solo_pendientes = st.toggle("Mostrar solo clases pendientes", value=False, key="hist_only_pending")
    with c5:
        filtrar_fecha = st.toggle("Filtrar por fecha exacta", value=False, key="hist_use_date")

    fecha_exacta = st.date_input("Fecha exacta", value=today_bogota(), key="hist_exact_date") if filtrar_fecha else None

    filtered = filter_classes(
        all_classes,
        year=None if year_opt == "Todos" else int(year_opt),
        month=None if month_opt == "Todos" else int(month_opt.split(" - ")[0]),
        estudiante_id=selected_student["id"] if selected_student else None,
        nombre_query=None if selected_student else nombre_query,
        fecha_exacta=fecha_exacta,
        estado_pago=estado_opt,
        solo_pendientes=solo_pendientes,
    )

    st.caption("Orden cronológico: de la clase más antigua a la más reciente.")
    include_student_col = selected_student is None
    df = build_classes_dataframe(filtered, include_student_col=include_student_col)

    if df.empty:
        st.info("No se encontraron clases con los filtros aplicados.")
    else:
        st.dataframe(_format_display_table(df), use_container_width=True, hide_index=True)

        resumen = compute_student_history_summary(filtered)
        st.markdown("#### Resumen del historial")
        r1, r2 = st.columns(2)
        with r1:
            render_kpi_card("Clases impartidas", str(resumen["num_clases"]))
            render_kpi_card("Total generado", format_cop(resumen["total_generado"]), "primary")
            render_kpi_card("Total recibido", format_cop(resumen["total_recibido"]), "ok")
            render_kpi_card("Total pendiente", format_cop(resumen["total_pendiente"]), "danger" if resumen["total_pendiente"] > 0 else "ok")
        with r2:
            render_kpi_card("Clases pagadas (Sí)", str(resumen["clases_pagadas"]), "ok")
            render_kpi_card("Parcialmente pagadas", str(resumen["clases_parciales"]), "warn")
            render_kpi_card("Sin pagar (No)", str(resumen["clases_sin_pagar"]), "danger")

        # Edición de clase con confirmación y validación de pagos existentes
        with st.expander("Editar un registro de clase"):
            edit_map = {
                f"{c['fecha']} — {c['nombre']} ({c['horas']}h × {format_cop(c['precio_hora'])} = {format_cop(c['total'])})": c
                for c in filtered
            }
            edit_label = st.selectbox("Selecciona la clase a editar", list(edit_map.keys()), key="hist_edit_select")
            target = edit_map[edit_label]
            pagado_actual = to_decimal(target["total_pagado"])

            st.caption(f"Pagos registrados en esta clase: {format_cop(pagado_actual)}. El nuevo total no puede ser menor a este valor.")
            new_date = st.date_input("Fecha", value=date.fromisoformat(str(target["fecha"])), key=f"edit_date_{target['clase_id']}")
            col_e1, col_e2 = st.columns(2)
            with col_e1:
                new_price = st.number_input(
                    "Precio x hora (COP)",
                    min_value=1000.0,
                    step=5000.0,
                    value=float(to_decimal(target["precio_hora"])),
                    format="%.0f",
                    key=f"edit_price_{target['clase_id']}",
                )
            with col_e2:
                new_hours = st.number_input(
                    "Horas",
                    min_value=0.25,
                    max_value=24.0,
                    step=0.5,
                    value=float(to_decimal(target["horas"])),
                    key=f"edit_hours_{target['clase_id']}",
                )

            confirm_edit = st.checkbox("Confirmo que deseo actualizar este registro de clase", key=f"edit_confirm_{target['clase_id']}")
            if st.button("Guardar cambios en la clase", type="primary", use_container_width=True):
                if not confirm_edit:
                    st.warning("Marca la casilla de confirmación antes de guardar.")
                else:
                    try:
                        nuevo_total = validate_class_edit(new_price, new_hours, pagado_actual)
                        update_class(
                            client,
                            clase_id=target["clase_id"],
                            fecha=new_date,
                            precio_hora=to_decimal(new_price),
                            horas=to_decimal(new_hours),
                        )
                        st.success(f"Clase actualizada correctamente. Nuevo total: {format_cop(nuevo_total)}.")
                        st.rerun()
                    except (BusinessValidationError, ValueError) as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        st.error(f"No se pudo actualizar la clase: {exc}")

    # Exportaciones descargables en Excel (.xlsx)
    st.markdown("#### Descargar reportes en Excel")
    all_payments = list_all_payments(client)
    classes_by_id = {c["clase_id"]: c for c in all_classes}

    d1, d2 = st.columns(2)
    with d1:
        st.download_button(
            "Historial completo de clases",
            data=export_full_classes_excel(all_classes),
            file_name="historial_completo_clases.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        st.download_button(
            "Reporte de clases pendientes",
            data=export_pending_classes_excel(all_classes),
            file_name="clases_pendientes.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    with d2:
        st.download_button(
            "Historial de pagos",
            data=export_payments_history_excel(all_payments, classes_by_id),
            file_name="historial_pagos.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        if selected_student is not None:
            safe_slug = selected_student["nombre"].lower().replace(" ", "_")
            st.download_button(
                f"Historial de {selected_student['nombre']}",
                data=export_student_history_excel(filtered, selected_student["nombre"]),
                file_name=f"historial_{safe_slug}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
