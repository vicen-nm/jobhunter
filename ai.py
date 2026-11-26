"""Capa de IA (Claude API, sin dependencias extra). Si no hay API key, hay un modo básico por palabras clave."""
import json
import os
import re
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("JOBHUNTER_MODEL", "claude-sonnet-5-5")


class AIError(Exception):
    pass


def api_key(settings):
    return settings.get("anthropic_key") or os.environ.get("ANTHROPIC_API_KEY", "")


def call_claude(settings, system, prompt, max_tokens=1500):
    key = api_key(settings)
    if not key:
        raise AIError("Falta la API key de Anthropic (Ajustes).")
    body = json.dumps({
        "model": MODEL, "max_tokens": max_tokens, "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(API_URL, data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            data = json.loads(r.read())
    except Exception as e:
        raise AIError(f"Error llamando a Claude: {e}")
    return "".join(b.get("text", "") for b in data.get("content", []))


def _json_from(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise AIError("La IA no devolvió JSON válido.")
    return json.loads(m.group(0))


def profile_summary(p):
    return (
        f"Nombre: {p.get('name','')}\nTítulo: {p.get('headline','')}\n"
        f"Roles que busco: {p.get('target_roles','')}\nUbicación/modalidad: {p.get('location','')}\n"
        f"Habilidades: {p.get('skills','')}\nPretensión salarial: {p.get('salary','')}\n"
        f"Notas: {p.get('notes','')}\n\nCV:\n{(p.get('cv_text') or '')[:7000]}"
    )


def extract_profile(settings, cv_text):
    system = "Extraes datos de un CV. Respondes SOLO con JSON."
    prompt = (
        "Del siguiente CV devuelve JSON con las claves: name, headline (título profesional corto), "
        "skills (lista separada por comas), target_roles (3-5 roles probables separados por comas), "
        "location (ciudad/país si aparece).\n\nCV:\n" + cv_text[:9000]
    )
    return _json_from(call_claude(settings, system, prompt, 600))


def keyword_score(profile, job):
    words = {w for w in re.split(r"\W+", (profile.get("skills", "") + " " + profile.get("target_roles", "")).lower()) if len(w) > 2}
    if not words:
        return 0
    blob = (job["title"] + " " + job.get("description", "")).lower()
    hits = sum(1 for w in words if w in blob)
    return min(100, int(100 * hits / max(5, len(words) * 0.6)))


def score_job(settings, profile, job):
    """Devuelve (score 0-100, razón corta)."""
    if not api_key(settings):
        return keyword_score(profile, job), "Puntaje por palabras clave (sin IA)."
    system = "Eres un reclutador senior que evalúa el encaje entre un candidato y una oferta. Respondes SOLO con JSON."
    prompt = (
        f"PERFIL DEL CANDIDATO:\n{profile_summary(profile)}\n\n"
        f"OFERTA:\nTítulo: {job['title']}\nEmpresa: {job['company']}\nUbicación: {job['location']}\n"
        f"Descripción: {job['description'][:3500]}\n\n"
        'Devuelve {"score": 0-100, "reason": "máx 2 frases en español: por qué encaja o qué falta"}. '
        "Sé estricto: 80+ solo si cumple los requisitos principales."
    )
    try:
        d = _json_from(call_claude(settings, system, prompt, 300))
        return int(d["score"]), str(d.get("reason", ""))
    except Exception as e:
        return keyword_score(profile, job), f"IA no disponible ({e}); puntaje por palabras clave."


def write_letter(settings, profile, job):
    """Carta de presentación adaptada. Devuelve texto. No inventa experiencia."""
    system = (
        "Redactas cartas de presentación breves y naturales para postulaciones laborales. "
        "Usa SOLO información real del CV del candidato; nunca inventes experiencia, títulos ni cifras. "
        "Escribe en el mismo idioma de la oferta. Máximo 200 palabras, sin frases genéricas vacías."
    )
    prompt = (
        f"CANDIDATO:\n{profile_summary(profile)}\n\nOFERTA:\nTítulo: {job['title']}\nEmpresa: {job['company']}\n"
        f"Descripción: {job['description'][:4000]}\n\n"
        "Redacta el cuerpo del correo de postulación (saludo, 2-3 párrafos que conecten mi experiencia real con "
        "lo que piden, cierre y firma con mi nombre). Devuelve solo el texto."
    )
    return call_claude(settings, system, prompt, 900).strip()
