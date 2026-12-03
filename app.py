"""Punto de entrada principal de la aplicación Control de Clases y Pagos."""

from __future__ import annotations

import streamlit as st

from database.auth import sign_in_with_password, sign_out
from database.connection import create_supabase_client
from utils.ui import inject_mobile_styles
from views.dashboard import render_dashboard
from views.history import render_history
from views.payments import render_payments
from views.register_class import render_register_class
from views.students import render_students

st.set_page_config(
    page_title="Control de Clases y Pagos",
    page_icon="📘",
    layout="centered",
    initial_sidebar_state="collapsed",
)

inject_mobile_styles()


def _render_login() -> None:
    st.title("Control de Clases y Pagos")
    st.caption("Inicia sesión con tu cuenta autorizada para continuar.")

    with st.form("login_form"):
        email = st.text_input("Correo electrónico", placeholder="correo@ejemplo.com")
        password = st.text_input("Contraseña", type="password")
        submit = st.form_submit_button("Iniciar sesión", type="primary", use_container_width=True)

    if submit:
        if not email.strip() or not password:
            st.error("Ingresa tu correo y contraseña.")
            return
        try:
            session_info = sign_in_with_password(email, password)
            except Exception as exc:
                st.error(f"Error de inicio de sesión: {exc}")
        except PermissionError as exc:
            st.error(str(exc))
        except Exception:
            st.error("Correo o contraseña incorrectos. Verifica tus datos e intenta de nuevo.")


def main() -> None:
    auth = st.session_state.get("auth")
    if not auth:
        _render_login()
        return

    try:
        client = create_supabase_client(auth["access_token"], auth["refresh_token"])
    except Exception as exc:
        st.error(f"Error de conexión con Supabase: {exc}")
        return

    header_col, logout_col = st.columns([3, 1])
    with header_col:
        st.markdown("### Control de Clases y Pagos")
        st.caption(f"Sesión activa: {auth['nombre']} ({auth['email']})")
    with logout_col:
        if st.button("Salir", use_container_width=True):
            try:
                sign_out(client)
            except Exception:
                pass
            st.session_state.pop("auth", None)
            st.rerun()

    menu_options = [
        "Dashboard",
        "Registrar clase",
        "Pagos y abonos",
        "Historial",
        "Estudiantes",
    ]
    selected_module = st.radio(
        "Navegación",
        menu_options,
        horizontal=True,
        label_visibility="collapsed",
        key="main_nav",
    )

    if selected_module == "Dashboard":
        render_dashboard(client)
    elif selected_module == "Registrar clase":
        render_register_class(client)
    elif selected_module == "Pagos y abonos":
        render_payments(client)
    elif selected_module == "Historial":
        render_history(client)
    elif selected_module == "Estudiantes":
        render_students(client)


if __name__ == "__main__":
    main()
