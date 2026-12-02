"""Módulo 2: Registro y administración de estudiantes."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pandas as pd
import streamlit as st

from database.students import create_student, list_students, set_student_active, update_student
from services.validations import BusinessValidationError, validate_student_input
from utils.formatting import format_cop, to_decimal


def render_students(client: Any) -> None:
    st.subheader("Estudiantes")

    all_students = list_students(client, only_active=False)
    existing_names = [s["nombre"] for s in all_students]

    tab_list, tab_new, tab_edit = st.tabs(["Listado", "Nuevo estudiante", "Editar / Estado"])

    with tab_list:
        estado_filtro = st.radio(
            "Mostrar",
            ["Activos", "Inactivos", "Todos"],
            horizontal=True,
            key="students_filter_status",
        )
        filtered = [
            s
            for s in all_students
            if estado_filtro == "Todos"
            or (estado_filtro == "Activos" and s["activo"])
            or (estado_filtro == "Inactivos" and not s["activo"])
        ]
        if not filtered:
            st.info("No hay estudiantes en esta categoría.")
        else:
            df = pd.DataFrame(
                [
                    {
                        "Nombre": s["nombre"],
                        "Precio x hora": format_cop(s["precio_hora"]),
                        "Estado": "Activo" if s["activo"] else "Inactivo",
                        "Fecha registro": str(s.get("fecha_creacion", ""))[:10],
                    }
                    for s in filtered
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True)

    with tab_new:
        st.caption("Cada clase guardará una copia de la tarifa vigente del estudiante.")
        with st.form("form_new_student", clear_on_submit=True):
            nombre = st.text_input("Nombre completo", placeholder="Ej. María Gómez")
            precio_hora = st.number_input(
                "Precio por hora (COP)",
                min_value=1000.0,
                step=5000.0,
                value=40000.0,
                format="%.0f",
            )
            submitted = st.form_submit_button("Guardar estudiante", type="primary", use_container_width=True)

        if submitted:
            try:
                clean_name, price_dec = validate_student_input(
                    nombre, Decimal(str(precio_hora)), existing_names=existing_names
                )
                create_student(client, clean_name, price_dec)
                st.success(f"Estudiante '{clean_name}' registrado con tarifa de {format_cop(price_dec)}/hora.")
                st.rerun()
            except (BusinessValidationError, ValueError) as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"No se pudo registrar el estudiante: {exc}")

    with tab_edit:
        if not all_students:
            st.info("Aún no hay estudiantes registrados.")
            return

        options = {
            f"{s['nombre']} — {format_cop(s['precio_hora'])} ({'Activo' if s['activo'] else 'Inactivo'})": s
            for s in all_students
        }
        selected_label = st.selectbox("Selecciona un estudiante", list(options.keys()), key="edit_student_select")
        student = options[selected_label]

        st.info("Si cambias la tarifa por hora, las clases anteriores conservarán su precio original.")
        with st.form("form_edit_student"):
            nuevo_nombre = st.text_input("Nombre", value=student["nombre"])
            nueva_tarifa = st.number_input(
                "Precio por hora (COP)",
                min_value=1000.0,
                step=5000.0,
                value=float(to_decimal(student["precio_hora"])),
                format="%.0f",
            )
            nuevo_estado = st.checkbox("Estudiante activo", value=bool(student["activo"]))
            save_edit = st.form_submit_button("Actualizar datos", type="primary", use_container_width=True)

        if save_edit:
            try:
                clean_name, price_dec = validate_student_input(
                    nuevo_nombre,
                    Decimal(str(nueva_tarifa)),
                    existing_names=existing_names,
                    current_name=student["nombre"],
                )
                update_student(
                    client,
                    student["id"],
                    nombre=clean_name,
                    precio_hora=price_dec,
                    activo=nuevo_estado,
                )
                st.success(f"Datos de '{clean_name}' actualizados correctamente.")
                st.rerun()
            except (BusinessValidationError, ValueError) as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"No se pudo actualizar el estudiante: {exc}")

        if student["activo"]:
            if st.button("Desactivar estudiante (conserva su historial)", use_container_width=True):
                set_student_active(client, student["id"], False)
                st.success(f"'{student['nombre']}' fue desactivado sin afectar su historial.")
                st.rerun()
        else:
            if st.button("Reactivar estudiante", use_container_width=True):
                set_student_active(client, student["id"], True)
                st.success(f"'{student['nombre']}' fue reactivado.")
                st.rerun()
