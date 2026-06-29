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
import resend
from datetime import date
import requests

app = Flask(__name__)

# ============================================================
# CONFIGURACIÓN (variables de entorno en Railway)
# ============================================================
WEBHOOK_SECRET    = os.environ.get("WEBHOOK_SECRET", "")
STREAMLIT_APP_URL = os.environ.get("STREAMLIT_APP_URL", "https://torre-regsan.streamlit.app")
GITHUB_TOKEN      = os.environ.get("GITHUB_TOKEN", "")
GITHUB_REPO       = os.environ.get("GITHUB_REPO", "Edelarosa9989/torre-regsan")
RESEND_API_KEY    = os.environ.get("RESEND_API_KEY", "")

resend.api_key = RESEND_API_KEY

# Planes y sus configuraciones
PLANES = {
    "torre regsan pro — plan basic":      {"plan": "Basic",      "productos": 25},
    "torre regsan pro — plan pro":        {"plan": "Premium",    "productos": 150},
    "torre regsan pro — plan enterprise": {"plan": "Enterprise", "productos": 9999},
}

# ============================================================
# VERIFICAR FIRMA DEL WEBHOOK
# ============================================================
def verificar_webhook(payload_bytes, signature):
    if not WEBHOOK_SECRET:
        return True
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
    base = base[:12] if len(base) > 12 else base
    return f"{base}_{date.today().strftime('%m%d')}"

def generar_password():
    import random, string
    chars = string.ascii_letters + string.digits
    return ''.join(random.choices(chars, k=10))

def hash_password(pw):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

# ============================================================
# CREAR USUARIO EN GITHUB
# ============================================================
def crear_usuario_github(usuario, datos):
    try:
        if not GITHUB_TOKEN:
            print("⚠️ Sin GITHUB_TOKEN")
            return False

        url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/usuarios.json"
        headers = {
            "Authorization": f"token {GITHUB_TOKEN}",
            "Accept": "application/vnd.github.v3+json"
        }

        resp = requests.get(url, headers=headers)
        if resp.status_code == 200:
            import base64
            contenido = json.loads(base64.b64decode(resp.json()["content"]).decode())
            sha = resp.json()["sha"]
        else:
            contenido = {}
            sha = None

        contenido[usuario] = datos

        import base64
        nuevo_contenido = base64.b64encode(
            json.dumps(contenido, indent=4, ensure_ascii=False).encode()
        ).decode()

        body = {"message": f"Nuevo cliente: {usuario}", "content": nuevo_contenido}
        if sha:
            body["sha"] = sha

        resp = requests.put(url, headers=headers, json=body)
        return resp.status_code in [200, 201]

    except Exception as e:
        print(f"❌ Error GitHub: {e}")
        return False

# ============================================================
# ENVIAR EMAIL CON RESEND
# ============================================================
def enviar_email_bienvenida(email_cliente, nombre_empresa, usuario, password, plan):
    try:
        bono = ""
        if plan in ["Premium", "Enterprise"]:
            bono = """
            <div style='background:#d1fae5; border:1px solid #86efac; border-radius:8px; padding:16px; margin:20px 0;'>
                <strong>🎁 Tu bono de bienvenida está activado</strong><br>
                Nos contactaremos en las próximas 24-48 horas para coordinar
                tus 2 asistentes de datos que configurarán tu cuenta durante 3 días.
            </div>
            """

        html = f"""
        <html><body style='font-family:Inter,sans-serif; max-width:600px; margin:0 auto; padding:20px;'>
            <div style='background:linear-gradient(135deg,#0f2747,#1a3a6b); padding:24px; border-radius:12px; text-align:center; margin-bottom:24px;'>
                <h1 style='color:white; margin:0; font-size:1.5rem;'>🗼 Torre REGSAN Pro</h1>
                <p style='color:#90b4e8; margin:8px 0 0;'>Bienvenido a bordo</p>
            </div>

            <p>Hola <strong>{nombre_empresa}</strong>,</p>
            <p>Tu suscripción al <strong>Plan {plan}</strong> está activa. Aquí están tus credenciales:</p>

            <div style='background:#f8fafc; border:2px solid #e2e8f0; border-radius:12px; padding:24px; margin:24px 0; text-align:center;'>
                <p style='margin:0 0 8px; color:#64748b; font-size:0.9rem;'>URL DE ACCESO</p>
                <a href='{STREAMLIT_APP_URL}' style='color:#0f2747; font-weight:700;'>{STREAMLIT_APP_URL}</a>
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

        resend.Emails.send({
            "from": "onboarding@resend.dev",
            "to": email_cliente,
            "subject": "🗼 Bienvenido a Torre REGSAN Pro — Tus credenciales de acceso",
            "html": html
        })

        print(f"✅ Email enviado a {email_cliente}")
        return True

    except Exception as e:
        print(f"❌ Error Resend: {e}")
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

        print(f"📨 Evento: {event_name}")

        if event_name == "order_created":
            orden          = data.get("data", {}).get("attributes", {})
            nombre_empresa = orden.get("user_name", "Cliente")
            email          = orden.get("user_email", "")
            producto       = orden.get("first_order_item", {}).get("product_name", "").lower()

            # Detectar plan
            config_plan = {"plan": "Basic", "productos": 25}
            for nombre_plan, config in PLANES.items():
                if nombre_plan in producto:
                    config_plan = config
                    break

            # Generar credenciales
            usuario  = generar_usuario(nombre_empresa)
            password = generar_password()
            pw_hash  = hash_password(password)

            datos_usuario = {
                "password_hash":  pw_hash,
                "empresa_id":     usuario,
                "nombre_empresa": nombre_empresa,
                "plan":           config_plan["plan"],
                "email":          email,
                "fecha_alta":     str(date.today()),
                "activo":         True
            }

            creado  = crear_usuario_github(usuario, datos_usuario)
            enviado = enviar_email_bienvenida(email, nombre_empresa, usuario, password, config_plan["plan"])

            print(f"✅ {usuario} | GitHub: {creado} | Email: {enviado}")
            return jsonify({"status": "ok", "usuario": usuario}), 200

    except Exception as e:
        print(f"❌ Error: {e}")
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
