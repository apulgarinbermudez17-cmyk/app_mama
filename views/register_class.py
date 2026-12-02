"""Módulo 3: Registro de clases con cálculo automático y confirmación previa."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import streamlit as st

from database.classes import register_class
from database.students import list_students
from services.calculations import calculate_class_total
from services.validations import BusinessValidationError, validate_class_registration
from utils.formatting import format_cop, to_decimal, today_bogota


def render_register_class(client: Any) -> None:
    st.subheader("Registrar clase")

    active_students = list_students(client, only_active=True)
    if not active_students:
        st.warning("Primero debes registrar al menos un estudiante activo en el módulo Estudiantes.")
        return

    if "pending_class_payload" not in st.session_state:
        st.session_state.pending_class_payload = None

    student_map = {s["nombre"]: s for s in active_students}
    selected_name = st.selectbox("1. Estudiante", list(student_map.keys()), key="reg_student")
    student = student_map[selected_name]
    tarifa_actual = to_decimal(student["precio_hora"])

    col1, col2 = st.columns(2)
    with col1:
        fecha_clase = st.date_input("2. Fecha de la clase", value=today_bogota(), key="reg_date")
    with col2:
        horas = st.number_input("3. Horas", min_value=0.25, max_value=24.0, value=1.0, step=0.5, key="reg_hours")

    horas_dec = to_decimal(horas)
    total_calculado = calculate_class_total(tarifa_actual, horas_dec)

    st.markdown(
        f"""
        <div class="summary-box">
            <strong>Tarifa actual de {student['nombre']}:</strong> {format_cop(tarifa_actual)} / hora<br>
            <strong>Total calculado:</strong> {format_cop(total_calculado)}
        </div>
        """,
        unsafe_allow_html=True,
    )

    modo_pago = st.radio(
        "4. ¿Recibiste un pago al registrar esta clase?",
        ["Sin pago inicial (No)", "Pago completo (Sí)", "Abono parcial (Pendiente)"],
        key="reg_payment_mode",
    )

    pago_inicial = Decimal("0.00")
    fecha_pago = fecha_clase
    observaciones = ""

    if modo_pago == "Pago completo (Sí)":
        pago_inicial = total_calculado
        fecha_pago = st.date_input("Fecha del pago", value=fecha_clase, key="reg_pay_date_full")
        observaciones = st.text_input("Observaciones (opcional)", key="reg_pay_obs_full")
    elif modo_pago == "Abono parcial (Pendiente)":
        monto_abono = st.number_input(
            "Valor del abono recibido (COP)",
            min_value=0.0,
            step=5000.0,
            value=0.0,
            format="%.0f",
            key="reg_partial_amount",
        )
        pago_inicial = to_decimal(monto_abono)
        fecha_pago = st.date_input("Fecha del abono", value=fecha_clase, key="reg_pay_date_part")
        observaciones = st.text_input("Observaciones (opcional)", key="reg_pay_obs_part")

    if st.button("Revisar y confirmar registro", type="primary", use_container_width=True):
        try:
            if modo_pago == "Abono parcial (Pendiente)" and pago_inicial <= Decimal("0"):
                raise BusinessValidationError("Ingresa un valor de abono mayor a cero o elige 'Sin pago inicial'.")
            resumen = validate_class_registration(tarifa_actual, horas_dec, pago_inicial)
            st.session_state.pending_class_payload = {
                "estudiante_id": student["id"],
                "nombre": student["nombre"],
                "fecha": fecha_clase,
                "horas": resumen["horas"],
                "precio_hora": resumen["precio_hora"],
                "total": resumen["total"],
                "pago_inicial": resumen["pago_inicial"],
                "valor_pendiente": resumen["valor_pendiente"],
                "estado_pago": resumen["estado_pago"],
                "fecha_pago": fecha_pago,
                "observaciones": observaciones,
                "idempotency_key": str(uuid.uuid4()),
            }
        except (BusinessValidationError, ValueError) as exc:
            st.session_state.pending_class_payload = None
            st.error(str(exc))

    payload = st.session_state.pending_class_payload
    if payload:
        st.warning("Confirma los datos antes de guardar la clase:")
        st.markdown(
            f"""
            - **Estudiante:** {payload['nombre']}
            - **Fecha:** {payload['fecha'].isoformat()}
            - **Tarifa por hora:** {format_cop(payload['precio_hora'])}
            - **Horas:** {payload['horas']}
            - **Total:** {format_cop(payload['total'])}
            - **Pago inicial:** {format_cop(payload['pago_inicial'])}
            - **Estado:** {payload['estado_pago']} | **Pendiente:** {format_cop(payload['valor_pendiente'])}
            """
        )
        c_ok, c_cancel = st.columns(2)
        with c_ok:
            if st.button("Confirmar y guardar", type="primary", use_container_width=True, key="btn_confirm_class"):
                try:
                    register_class(
                        client,
                        estudiante_id=payload["estudiante_id"],
                        fecha=payload["fecha"],
                        horas=payload["horas"],
                        pago_inicial=payload["pago_inicial"],
                        fecha_pago=payload["fecha_pago"],
                        observaciones=payload["observaciones"],
                        idempotency_key=payload["idempotency_key"],
                    )
                    st.session_state.pending_class_payload = None
                    st.success(
                        f"Clase guardada: {payload['nombre']} ({payload['fecha'].isoformat()}) — "
                        f"Total {format_cop(payload['total'])}, Pago {payload['estado_pago']}, "
                        f"Pendiente {format_cop(payload['valor_pendiente'])}."
                    )
                except Exception as exc:
                    st.error(f"No se pudo guardar la clase: {exc}")
        with c_cancel:
            if st.button("Cancelar", use_container_width=True, key="btn_cancel_class"):
                st.session_state.pending_class_payload = None
                st.rerun()
