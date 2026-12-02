"""Módulo 4: Registro de pagos completos, abonos parciales e historial de abonos."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pandas as pd
import streamlit as st

from database.classes import list_classes_summary
from database.payments import list_payments_by_class, register_payment
from database.students import list_students
from services.validations import BusinessValidationError, validate_payment_input
from utils.formatting import format_cop, to_decimal, today_bogota


def render_payments(client: Any) -> None:
    st.subheader("Pagos y abonos")

    all_students = list_students(client, only_active=False)
    if not all_students:
        st.info("No hay estudiantes registrados.")
        return

    student_map = {
        (s["nombre"] if s["activo"] else f"{s['nombre']} (Inactivo)"): s for s in all_students
    }
    selected_student_label = st.selectbox("1. Selecciona un estudiante", list(student_map.keys()), key="pay_student")
    student = student_map[selected_student_label]

    student_classes = list_classes_summary(client, estudiante_id=student["id"])
    pending_classes = [c for c in student_classes if to_decimal(c["valor_pendiente"]) > Decimal("0")]

    tab_abonar, tab_historial = st.tabs(["Registrar abono", "Historial de abonos"])

    with tab_abonar:
        if not pending_classes:
            st.success(f"{student['nombre']} no tiene clases con saldo pendiente.")
        else:
            class_options = {
                f"{c['fecha']} | {c['horas']}h | Total {format_cop(c['total'])} | Pendiente {format_cop(c['valor_pendiente'])}": c
                for c in pending_classes
            }
            selected_class_label = st.selectbox(
                "2. Selecciona la clase con saldo pendiente",
                list(class_options.keys()),
                key="pay_class_select",
            )
            clase = class_options[selected_class_label]
            total_clase = to_decimal(clase["total"])
            pagado_clase = to_decimal(clase["total_pagado"])
            saldo_clase = to_decimal(clase["valor_pendiente"])

            st.markdown(
                f"""
                <div class="summary-box">
                    <strong>Total de la clase:</strong> {format_cop(total_clase)}<br>
                    <strong>Total abonado:</strong> {format_cop(pagado_clase)}<br>
                    <strong>Saldo pendiente:</strong> {format_cop(saldo_clase)}
                </div>
                """,
                unsafe_allow_html=True,
            )

            col1, col2 = st.columns(2)
            with col1:
                valor_recibido = st.number_input(
                    "3. Valor recibido (COP)",
                    min_value=1000.0,
                    step=5000.0,
                    value=float(saldo_clase),
                    format="%.0f",
                    key=f"pay_amount_{clase['clase_id']}",
                )
            with col2:
                fecha_pago = st.date_input("4. Fecha del pago", value=today_bogota(), key="pay_date")

            observaciones = st.text_input("Observaciones (opcional)", placeholder="Ej. Transferencia Nequi", key="pay_obs")
            valor_dec = to_decimal(valor_recibido)

            aplicar_excedente = False
            if valor_dec > saldo_clase:
                excedente = (valor_dec - saldo_clase).quantize(Decimal("0.01"))
                st.warning(
                    f"El monto ({format_cop(valor_dec)}) supera el saldo pendiente de esta clase "
                    f"({format_cop(saldo_clase)}) por {format_cop(excedente)}."
                )
                aplicar_excedente = st.checkbox(
                    f"Confirmar y aplicar el excedente de {format_cop(excedente)} a las siguientes clases pendientes de {student['nombre']}",
                    value=False,
                    key="pay_confirm_excess",
                )

            if f"pay_idem_{clase['clase_id']}" not in st.session_state:
                st.session_state[f"pay_idem_{clase['clase_id']}"] = str(uuid.uuid4())

            if st.button("Guardar pago", type="primary", use_container_width=True):
                try:
                    preview = validate_payment_input(
                        valor_dec,
                        total_clase,
                        pagado_clase,
                        allow_excess=aplicar_excedente,
                    )
                    idem_key = st.session_state[f"pay_idem_{clase['clase_id']}"]
                    register_payment(
                        client,
                        clase_id=clase["clase_id"],
                        valor=valor_dec,
                        fecha_pago=fecha_pago,
                        observaciones=observaciones,
                        idempotency_key=idem_key,
                        aplicar_excedente=aplicar_excedente,
                    )
                    st.session_state[f"pay_idem_{clase['clase_id']}"] = str(uuid.uuid4())
                    st.success(
                        f"Pago registrado por {format_cop(valor_dec)}. "
                        f"Nuevo estado de la clase: {preview['nuevo_estado']} "
                        f"(Pendiente: {format_cop(preview['nuevo_saldo'])})."
                    )
                    st.rerun()
                except (BusinessValidationError, ValueError) as exc:
                    st.error(str(exc))
                except Exception as exc:
                    st.error(f"No se pudo registrar el pago: {exc}")

    with tab_historial:
        if not student_classes:
            st.info(f"{student['nombre']} aún no tiene clases registradas.")
            return

        all_class_opts = {
            f"{c['fecha']} | Total {format_cop(c['total'])} | Estado: {c['pago']} (Pendiente: {format_cop(c['valor_pendiente'])})": c
            for c in student_classes
        }
        chosen_label = st.selectbox("Consulta los abonos de una clase", list(all_class_opts.keys()), key="hist_abono_clase")
        chosen_class = all_class_opts[chosen_label]
        abonos = list_payments_by_class(client, chosen_class["clase_id"])

        if not abonos:
            st.info("Esta clase todavía no registra abonos.")
        else:
            df_abonos = pd.DataFrame(
                [
                    {
                        "Fecha de pago": p["fecha_pago"],
                        "Valor abonado": format_cop(p["valor"]),
                        "Observaciones": p.get("observaciones") or "-",
                    }
                    for p in abonos
                ]
            )
            st.dataframe(df_abonos, use_container_width=True, hide_index=True)
