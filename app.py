"""JobHunter: asistente de búsqueda de empleo con IA. Ejecuta: python app.py  ->  http://127.0.0.1:5000"""
import os
from datetime import datetime

from flask import Flask, jsonify, render_template, request
from pypdf import PdfReader

import ai
import db
import mailer
import sources

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
CV_DIR = os.path.join(db.DATA_DIR, "cv")
MAX_TO_SCORE = 25  # tope de ofertas evaluadas con IA por búsqueda (controla el costo)


def settings():
    return db.get_json("settings", {})


def profile():
    return db.get_json("profile", {})


def err(msg, code=400):
    return jsonify({"error": msg}), code


@app.get("/")
def index():
    return render_template("index.html")


# ---------- Perfil ----------
@app.get("/api/profile")
def get_profile():
    p = profile()
    p["has_ai"] = bool(ai.api_key(settings()))
    return jsonify(p)


@app.post("/api/profile")
def save_profile():
    p = profile()
    p.update({k: v for k, v in (request.json or {}).items() if k != "has_ai"})
    db.set_json("profile", p)
    return jsonify({"ok": True})


@app.post("/api/cv")
def upload_cv():
    f = request.files.get("cv")
    if not f or not f.filename:
        return err("Sube un archivo.")
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".pdf", ".txt", ".md"):
        return err("Formatos permitidos: PDF, TXT o MD.")
    os.makedirs(CV_DIR, exist_ok=True)
    path = os.path.join(CV_DIR, "cv" + ext)
    f.save(path)
    try:
        if ext == ".pdf":
            text = "\n".join((pg.extract_text() or "") for pg in PdfReader(path).pages)
        else:
            text = open(path, encoding="utf-8", errors="ignore").read()
    except Exception as e:
        return err(f"No pude leer el archivo: {e}")
    if len(text.strip()) < 50:
        return err("El archivo no tiene texto legible (¿es un PDF escaneado?). Pega el texto de tu CV a mano.")
    p = profile()
    p.update({"cv_text": text.strip(), "cv_path": path, "cv_name": f.filename})
    db.set_json("profile", p)
    return jsonify({"ok": True, "chars": len(text)})


@app.post("/api/profile/analyze")
def analyze_cv():
    p = profile()
    if not p.get("cv_text"):
        return err("Primero sube o pega tu CV.")
    try:
        data = ai.extract_profile(settings(), p["cv_text"])
    except ai.AIError as e:
        return err(str(e))
    return jsonify(data)


# ---------- Ajustes ----------
@app.get("/api/settings")
def get_settings():
    s = dict(settings())
    for k in ("anthropic_key", "smtp_pass", "adzuna_key"):  # no devolvemos secretos
        s[k] = "••••••" if s.get(k) else ""
    return jsonify(s)


@app.post("/api/settings")
def save_settings():
    s = settings()
    for k, v in (request.json or {}).items():
        if v == "••••••":
            continue  # el usuario no cambió el secreto
        s[k] = v
    db.set_json("settings", s)
    return jsonify({"ok": True})


# ---------- Búsqueda ----------
@app.get("/api/links")
def links():
    q = request.args.get("q") or (profile().get("target_roles", "").split(",")[0].strip())
    return jsonify(sources.search_links(q, profile().get("location") or "Costa Rica") if q else [])


@app.post("/api/search")
def search():
    p, s = profile(), settings()
    query = (request.json or {}).get("query", "").strip() or p.get("target_roles", "").split(",")[0].strip()
    if not query:
        return err("Escribe qué buscas o completa 'Roles que busco' en tu perfil.")
    found, errors = sources.search_all(query, s)
    new_ids = [i for i in (db.add_job(j) for j in found) if i]
    # Evalúa con IA las nuevas, empezando por las que más se parecen por palabras clave
    new_jobs = sorted((db.get_job(i) for i in new_ids), key=lambda j: -ai.keyword_score(p, j))
    scored = 0
    for job in new_jobs:
        if scored >= MAX_TO_SCORE:
            sc, why = ai.keyword_score(p, job), "Sin evaluar con IA (límite por búsqueda); puntaje por palabras clave."
        else:
            sc, why = ai.score_job(s, p, job)
            scored += 1
        db.update_job(job["id"], score=sc, reason=why)
    return jsonify({"found": len(found), "new": len(new_ids), "errors": errors})


@app.post("/api/jobs/manual")
def manual_job():
    d = request.json or {}
    if not d.get("title") or not d.get("description"):
        return err("Falta el título o la descripción de la oferta.")
    desc = d["description"]
    job_id = db.add_job({
        "source": "manual", "external_id": d.get("url") or d["title"] + d.get("company", ""),
        "title": d["title"], "company": d.get("company", ""), "location": d.get("location", ""),
        "url": d.get("url", ""), "description": desc, "apply_email": d.get("apply_email") or sources.find_email(desc),
    })
    if not job_id:
        return err("Esa oferta ya estaba guardada.")
    sc, why = ai.score_job(settings(), profile(), db.get_job(job_id))
    db.update_job(job_id, score=sc, reason=why)
    return jsonify({"id": job_id})


# ---------- Ofertas y propuestas ----------
@app.get("/api/jobs")
def jobs():
    return jsonify(db.list_jobs(request.args.get("status")))


@app.post("/api/jobs/<int:job_id>/draft")
def draft(job_id):
    job = db.get_job(job_id)
    if not job:
        return err("No existe esa oferta.", 404)
    p = profile()
    if not p.get("cv_text"):
        return err("Completa tu perfil y CV antes de redactar propuestas.")
    try:
        letter = ai.write_letter(settings(), p, job)
    except ai.AIError as e:
        return err(str(e))
    subject = f"Postulación: {job['title']}" + (f" - {p.get('name')}" if p.get("name") else "")
    db.update_job(job_id, letter=letter, subject=subject, status="ready")
    return jsonify(db.get_job(job_id))


@app.post("/api/jobs/<int:job_id>/save")
def save_draft(job_id):
    d = request.json or {}
    db.update_job(job_id, letter=d.get("letter", ""), subject=d.get("subject", ""),
                  apply_email=d.get("apply_email", ""))
    return jsonify({"ok": True})


@app.post("/api/jobs/<int:job_id>/dismiss")
def dismiss(job_id):
    db.update_job(job_id, status="dismissed")
    return jsonify({"ok": True})


@app.post("/api/jobs/<int:job_id>/send")
def send(job_id):
    """Único punto donde sale una postulación. Exige confirmación explícita y estado 'ready'."""
    job = db.get_job(job_id)
    d = request.json or {}
    if not job:
        return err("No existe esa oferta.", 404)
    if d.get("approved") is not True:
        return err("Falta tu aprobación explícita.", 403)
    if job["status"] != "ready":
        return err("Esa propuesta no está lista para enviar (o ya se envió).", 409)
    to = (d.get("apply_email") or "").strip()
    if "@" not in to:
        return err("Indica el correo del destinatario.")
    p = profile()
    try:
        mailer.send_application(settings(), to, d.get("subject") or job["subject"], d.get("letter") or job["letter"],
                                p.get("cv_path"), p.get("name", ""))
    except Exception as e:
        return err(f"No se pudo enviar: {e}", 502)
    db.update_job(job_id, status="sent", sent_at=datetime.now().isoformat(timespec="seconds"), apply_email=to, letter=d.get("letter") or job["letter"])
    return jsonify({"ok": True})


@app.post("/api/jobs/<int:job_id>/mark_sent")
def mark_sent(job_id):
    """Para postulaciones que enviaste tú en el sitio de la oferta (LinkedIn, formulario, etc.)."""
    db.update_job(job_id, status="sent", sent_at=datetime.now().isoformat(timespec="seconds"))
    return jsonify({"ok": True})


if __name__ == "__main__":
    db.init()
    app.run(host="127.0.0.1", port=5000, debug=False)
