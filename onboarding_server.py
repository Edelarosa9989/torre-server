"""
Servidor de Onboarding Automático — Torre REGSAN Pro
Recibe webhooks de Lemon Squeezy, crea usuarios y envía credenciales por email
"""
from flask import Flask, request, jsonify
import hashlib
import hmac
import json
import os
import bcrypt
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import date
import requests

app = Flask(__name__)

# ============================================================
# CONFIGURACIÓN (variables de entorno en Railway)
# ============================================================
WEBHOOK_SECRET    = os.environ.get("WEBHOOK_SECRET", "")
STREAMLIT_APP_URL = os.environ.get("STREAMLIT_APP_URL", "https://torre-regsan.streamlit.app")
GMAIL_USER        = os.environ.get("GMAIL_USER", "")
GMAIL_PASSWORD    = os.environ.get("GMAIL_PASSWORD", "")
STREAMLIT_TOKEN   = os.environ.get("STREAMLIT_TOKEN", "")  # Para actualizar secrets via API

# Planes y sus configuraciones
PLANES = {
    "Torre REGSAN Pro — Plan Basic":      {"plan": "Basic",      "productos": 25,   "paises": 1,  "usuarios": 1},
    "Torre REGSAN Pro — Plan Pro":        {"plan": "Premium",    "productos": 150,  "paises": 3,  "usuarios": 5},
    "Torre REGSAN Pro — Plan Enterprise": {"plan": "Enterprise", "productos": 9999, "paises": 99, "usuarios": 99},
}

# ============================================================
# VERIFICAR FIRMA DEL WEBHOOK
# ============================================================
def verificar_webhook(payload_bytes, signature):
    if not WEBHOOK_SECRET:
        return True  # En desarrollo sin secret
    expected = hmac.new(
        WEBHOOK_SECRET.encode(),
        payload_bytes,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature or "")

# ============================================================
# GENERAR CREDENCIALES
# ============================================================
def generar_usuario(nombre_empresa):
    base = nombre_empresa.lower()
    base = ''.join(c for c in base if c.isalnum() or c == '_')
    base = base[:15] if len(base) > 15 else base
    return f"{base}_{date.today().strftime('%m%d')}"

def generar_password():
    import random, string
    chars = string.ascii_letters + string.digits
    return ''.join(random.choices(chars, k=10))

def hash_password(pw):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

# ============================================================
# ACTUALIZAR SECRETS DE STREAMLIT
# ============================================================
def actualizar_streamlit_secrets(usuario, datos):
    """
    Actualiza el archivo usuarios.json en GitHub para que
    Streamlit Cloud lo detecte en el próximo arranque.
    En producción esto se hace via GitHub API.
    """
    try:
        github_token = os.environ.get("GITHUB_TOKEN", "")
        repo         = os.environ.get("GITHUB_REPO", "Edelarosa9989/torre-regsan")

        if not github_token:
            print("⚠️ Sin GITHUB_TOKEN, usuario no creado en Streamlit")
            return False

        # Obtener secrets actuales de Streamlit via API de GitHub
        url = f"https://api.github.com/repos/{repo}/contents/usuarios.json"
        headers = {
            "Authorization": f"token {github_token}",
            "Accept": "application/vnd.github.v3+json"
        }

        # Leer archivo actual
        resp = requests.get(url, headers=headers)
        if resp.status_code == 200:
            import base64
            contenido = json.loads(base64.b64decode(resp.json()["content"]).decode())
            sha = resp.json()["sha"]
        else:
            contenido = {}
            sha = None

        # Agregar nuevo usuario
        contenido[usuario] = datos

        # Subir archivo actualizado
        import base64
        nuevo_contenido = base64.b64encode(
            json.dumps(contenido, indent=4, ensure_ascii=False).encode()
        ).decode()

        body = {
            "message": f"Nuevo cliente: {usuario}",
            "content": nuevo_contenido,
        }
        if sha:
            body["sha"] = sha

        resp = requests.put(url, headers=headers, json=body)
        return resp.status_code in [200, 201]

    except Exception as e:
        print(f"❌ Error actualizando GitHub: {e}")
        return False

# ============================================================
# ENVIAR EMAIL DE BIENVENIDA
# ============================================================
def enviar_email_bienvenida(email_cliente, nombre_empresa, usuario, password, plan):
    if not GMAIL_USER or not GMAIL_PASSWORD:
        print("⚠️ Sin credenciales de email")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "🗼 Bienvenido a Torre REGSAN Pro — Tus credenciales de acceso"
        msg["From"]    = GMAIL_USER
        msg["To"]      = email_cliente

        bono = ""
        if plan in ["Premium", "Enterprise"]:
            bono = """
            <div style='background:#d1fae5; border:1px solid #86efac; border-radius:8px; padding:16px; margin:20px 0;'>
                <strong>🎁 Tu bono de bienvenida está activado</strong><br>
                Nos estaremos comunicando contigo en las próximas 24-48 horas para coordinar
                a tus 2 asistentes de datos que configurarán tu cuenta durante 3 días.
            </div>
            """

        html = f"""
        <html><body style='font-family:Inter,sans-serif; max-width:600px; margin:0 auto; padding:20px;'>
            <div style='background:linear-gradient(135deg,#0f2747,#1a3a6b); padding:24px; border-radius:12px; text-align:center; margin-bottom:24px;'>
                <h1 style='color:white; margin:0; font-size:1.5rem;'>🗼 Torre REGSAN Pro</h1>
                <p style='color:#90b4e8; margin:8px 0 0;'>Bienvenido a bordo</p>
            </div>

            <p>Hola <strong>{nombre_empresa}</strong>,</p>
            <p>Tu suscripción al <strong>Plan {plan}</strong> está activa. Aquí están tus credenciales de acceso:</p>

            <div style='background:#f8fafc; border:2px solid #e2e8f0; border-radius:12px; padding:24px; margin:24px 0; text-align:center;'>
                <p style='margin:0 0 8px; color:#64748b; font-size:0.9rem;'>URL DE ACCESO</p>
                <a href='{STREAMLIT_APP_URL}' style='color:#0f2747; font-weight:700; font-size:1.1rem;'>{STREAMLIT_APP_URL}</a>
                <hr style='margin:16px 0; border-color:#e2e8f0;'>
                <p style='margin:0 0 4px; color:#64748b; font-size:0.9rem;'>USUARIO</p>
                <p style='font-size:1.3rem; font-weight:800; color:#0f2747; margin:0 0 16px;'>{usuario}</p>
                <p style='margin:0 0 4px; color:#64748b; font-size:0.9rem;'>CONTRASEÑA</p>
                <p style='font-size:1.3rem; font-weight:800; color:#0f2747; margin:0;'>{password}</p>
            </div>

            {bono}

            <p style='color:#64748b; font-size:0.85rem;'>
                ¿Necesitas ayuda? Escríbenos a <a href='mailto:contacto@torreregsan.com'>contacto@torreregsan.com</a>
            </p>

            <div style='background:#0f2747; padding:16px; border-radius:8px; text-align:center; margin-top:24px;'>
                <p style='color:#90b4e8; margin:0; font-size:0.8rem;'>© 2026 Torre REGSAN Pro · Panamá</p>
            </div>
        </body></html>
        """

        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_USER, GMAIL_PASSWORD)
            server.sendmail(GMAIL_USER, email_cliente, msg.as_string())

        print(f"✅ Email enviado a {email_cliente}")
        return True

    except Exception as e:
        print(f"❌ Error enviando email: {e}")
        return False

# ============================================================
# WEBHOOK ENDPOINT
# ============================================================
@app.route("/webhook", methods=["POST"])
def webhook():
    payload_bytes = request.get_data()
    signature     = request.headers.get("X-Signature")

    if not verificar_webhook(payload_bytes, signature):
        return jsonify({"error": "Firma inválida"}), 401

    try:
        data       = json.loads(payload_bytes)
        event_name = data.get("meta", {}).get("event_name", "")

        print(f"📨 Evento recibido: {event_name}")

        if event_name == "order_created":
            orden      = data.get("data", {}).get("attributes", {})
            first_name = orden.get("user_name", "Cliente").split()[0]
            email      = orden.get("user_email", "")
            producto   = orden.get("first_order_item", {}).get("product_name", "")

            # Detectar plan
            config_plan = None
            for nombre_plan, config in PLANES.items():
                if nombre_plan.lower() in producto.lower():
                    config_plan = config
                    break

            if not config_plan:
                config_plan = PLANES["Torre REGSAN Pro — Plan Basic"]

            # Generar credenciales
            nombre_empresa = orden.get("user_name", first_name)
            empresa_id     = generar_usuario(nombre_empresa)
            password       = generar_password()
            pw_hash        = hash_password(password)

            datos_usuario = {
                "password_hash":  pw_hash,
                "empresa_id":     empresa_id,
                "nombre_empresa": nombre_empresa,
                "plan":           config_plan["plan"],
                "email":          email,
                "fecha_alta":     str(date.today()),
                "activo":         True
            }

            # Crear usuario en GitHub
            creado = actualizar_streamlit_secrets(empresa_id, datos_usuario)

            # Enviar email
            enviado = enviar_email_bienvenida(
                email, nombre_empresa, empresa_id, password, config_plan["plan"]
            )

            print(f"✅ Procesado: {empresa_id} | Creado: {creado} | Email: {enviado}")
            return jsonify({"status": "ok", "usuario": empresa_id}), 200

    except Exception as e:
        print(f"❌ Error procesando webhook: {e}")
        return jsonify({"error": str(e)}), 500

    return jsonify({"status": "ignorado"}), 200

# ============================================================
# HEALTH CHECK
# ============================================================
@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "Torre REGSAN Onboarding Server — OK"}), 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
