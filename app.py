import hashlib
import json
import re
import secrets
from pathlib import Path

import requests
import streamlit as st


st.set_page_config(page_title="Evaluación Formativa · Unidad 12", layout="centered")
st.title("Evaluación Formativa · Unidad 12")

catalog_bytes = Path(__file__).with_name("questions_unidad_12.json").read_bytes().replace(b"\r\n", b"\n")
catalog_hash = hashlib.sha256(catalog_bytes).hexdigest()
questions = json.loads(catalog_bytes)["questions"]

try:
    url = st.secrets["APPS_SCRIPT_URL"]
    token = st.secrets["API_TOKEN"]
except (FileNotFoundError, KeyError):
    st.error("Falta configurar la conexión con Google Apps Script. Consultá el README.")
    st.stop()

if not isinstance(url, str) or not re.fullmatch(
    r"https://script\.google\.com/macros/s/[\w-]+/exec", url
):
    st.error("Configurá la URL /exec del despliegue de Apps Script.")
    st.stop()


def api(action, **fields):
    try:
        response = requests.post(
            url,
            json={"action": action, "token": token, "catalog_hash": catalog_hash, **fields},
            timeout=(5, 30),
        )
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError):
        st.error("No se pudo confirmar la operación. Reintentá con el mismo código de intento.")
        return None
    if not isinstance(result, dict):
        st.error("El servicio devolvió una respuesta inesperada.")
        return None
    if result.get("ok") is not True:
        messages = {
            "catalog": "El catálogo local y el de Apps Script tienen versiones distintas.",
            "auth": "El token del servidor no coincide con el de Apps Script.",
            "missing": "El código no corresponde a un intento registrado.",
            "order": "El intento avanzó en otra sesión. Salí y retomalo con tu código.",
            "config": "Revisá las propiedades de Apps Script. El API_TOKEN debe tener al menos 32 caracteres y SPREADSHEET_ID debe estar configurado.",
            "storage": "Apps Script respondió, pero no pudo acceder a la hoja de resultados. Revisá el ID de la planilla y los permisos del despliegue.",
            "busy": "Hay otra operación en curso. Reintentá en unos segundos.",
        }
        st.error(messages.get(result.get("error"), "El servidor no pudo procesar la operación."))
        return None
    return result


state = st.session_state
if "progress" not in state:
    st.subheader("Curso de Metodología y Aplicación de Radioisótopos")
    st.caption("Fundación Escuela de Medicina Nuclear (FUESMEN)")
    st.info("Esta actividad es formativa. La corrección inmediata te ayuda a repasar los contenidos de la Unidad 12.")
    mode = st.radio("Acceso", ["Iniciar", "Retomar"], horizontal=True)
    with st.form("access", border=False):
        if mode == "Iniciar":
            name = st.text_input("Apellido y nombre", max_chars=120)
            student = st.text_input("DNI o identificador institucional", max_chars=80)
            st.markdown(
                "**Cómo funciona**\n\n"
                f"- Vas a responder {len(questions)} preguntas, una por vez.\n"
                "- Elegí una opción y presioná **Comprobar** para ver la corrección.\n"
                "- Guardá tu código si querés retomar el intento más tarde.\n"
                "- Al finalizar, vas a ver los aciertos totales y por tema."
            )
            submit_label = "Comenzar evaluación"
        else:
            resume = st.text_input("Código de intento", max_chars=32, type="password")
            submit_label = "Retomar evaluación"
        if st.form_submit_button(submit_label, type="primary", use_container_width=True):
            if mode == "Iniciar":
                if not name.strip() or not student.strip():
                    st.warning("Completá ambos campos.")
                    st.stop()
                identity = (name.strip(), student.strip())
                if state.get("draft_identity") != identity:
                    state.draft_identity = identity
                    state.draft_code = secrets.token_hex(16)
                code = state.draft_code
                result = api("start", code=code, name=identity[0], student=identity[1])
            else:
                code = resume.strip().lower()
                if not re.fullmatch(r"[0-9a-f]{32}", code):
                    st.warning("Ingresá los 32 caracteres de tu código.")
                    st.stop()
                result = api("status", code=code)
            if result:
                state.attempt_code = code
                state.progress = result
                st.rerun()
    st.stop()

progress = state.progress
with st.expander("Código para retomar este intento"):
    st.caption("Guardalo en privado. Permite retomar el intento y ver sus resultados.")
    st.code(state.attempt_code, language=None)

if st.button("Salir del intento"):
    for key in ("progress", "attempt_code", "feedback", "draft_code", "draft_identity"):
        state.pop(key, None)
    st.rerun()

done = progress["answered"]
total = len(questions)
st.progress(done / total, text=f"{done} de {total} respondidas")

if "feedback" in state:
    if state.feedback:
        st.success("Respuesta correcta.")
    else:
        st.warning("Respuesta incorrecta.")
    if st.button("Ver resultados" if done == total else "Siguiente pregunta", type="primary"):
        del state.feedback
        st.rerun()
    st.stop()

if done == total:
    st.subheader(f"Resultado · {progress['correct']} de {total}")
    st.table([
        {"Tema": row["topic"], "Aciertos": row["correct"], "Preguntas": row["total"]}
        for row in progress["topics"]
    ])
    st.stop()

question = questions[done]
st.subheader(f"Pregunta {done + 1} de {total} · {question['topic']}")
with st.form(f"answer_{state.attempt_code}_{question['id']}"):
    option = st.radio(
        question["prompt"], range(len(question["options"])),
        index=None, format_func=question["options"].__getitem__,
    )
    if st.form_submit_button("Comprobar", type="primary"):
        if option is None:
            st.warning("Elegí una opción.")
        else:
            result = api("answer", code=state.attempt_code, id=question["id"], option=option)
            if result:
                state.progress = result
                state.feedback = result["feedback"]
                st.rerun()


