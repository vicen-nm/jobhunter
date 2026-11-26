"""Fuentes de ofertas.

Solo se usan fuentes que permiten acceso automatizado (APIs / feeds públicos).
LinkedIn, Indeed y Computrabajo prohíben el scraping, así que para esos sitios
la app genera enlaces de búsqueda que abres tú, y puedes pegar la oferta que te
guste con "Agregar oferta manual" para que la IA la evalúe y redacte la propuesta.
"""
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = "JobHunterPersonal/1.0 (uso personal)"
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def find_email(text):
    for m in EMAIL_RE.findall(text or ""):
        if not m.lower().endswith((".png", ".jpg", ".gif")):
            return m
    return ""


def fetch_remotive(query):
    data = json.loads(_get("https://remotive.com/api/remote-jobs?search=" + urllib.parse.quote(query)))
    out = []
    for j in data.get("jobs", [])[:40]:
        desc = clean(j.get("description"))
        out.append({
            "source": "remotive", "external_id": j["id"], "title": j["title"],
            "company": j.get("company_name", ""), "location": j.get("candidate_required_location", "Remoto"),
            "url": j.get("url", ""), "description": desc[:6000], "apply_email": find_email(desc),
        })
    return out


def fetch_remoteok(query):
    data = json.loads(_get("https://remoteok.com/api"))
    words = [w for w in re.split(r"\W+", query.lower()) if len(w) > 2]
    out = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:
            continue
        blob = (j.get("position", "") + " " + " ".join(j.get("tags", []))).lower()
        if words and not any(w in blob for w in words):
            continue
        desc = clean(j.get("description"))
        out.append({
            "source": "remoteok", "external_id": j.get("id"), "title": j["position"],
            "company": j.get("company", ""), "location": j.get("location") or "Remoto",
            "url": j.get("url", ""), "description": desc[:6000], "apply_email": find_email(desc),
        })
    return out[:40]


def fetch_adzuna(query, app_id, app_key, country="us"):
    if not (app_id and app_key):
        return []
    url = (f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?app_id={app_id}&app_key={app_key}"
           f"&results_per_page=30&what={urllib.parse.quote(query)}")
    data = json.loads(_get(url))
    out = []
    for j in data.get("results", []):
        desc = clean(j.get("description"))
        out.append({
            "source": "adzuna", "external_id": j["id"], "title": clean(j["title"]),
            "company": (j.get("company") or {}).get("display_name", ""),
            "location": (j.get("location") or {}).get("display_name", ""),
            "url": j.get("redirect_url", ""), "description": desc[:6000], "apply_email": find_email(desc),
        })
    return out


def fetch_rss(url, query=""):
    """Cualquier feed RSS de empleos (muchos portales y listas de correo lo ofrecen)."""
    root = ET.fromstring(_get(url))
    words = [w for w in re.split(r"\W+", query.lower()) if len(w) > 2]
    out = []
    for item in root.iter("item"):
        title = clean(item.findtext("title"))
        desc = clean(item.findtext("description"))
        if words and not any(w in (title + desc).lower() for w in words):
            continue
        link = item.findtext("link") or ""
        out.append({
            "source": "rss", "external_id": item.findtext("guid") or link, "title": title,
            "company": "", "location": "", "url": link, "description": desc[:6000],
            "apply_email": find_email(desc),
        })
    return out[:40]


def search_links(query, location="Costa Rica"):
    """Enlaces de búsqueda para sitios que NO permiten scraping: los abres tú."""
    q = urllib.parse.quote(query)
    loc = urllib.parse.quote(location)
    slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
    return [
        {"name": "LinkedIn", "url": f"https://www.linkedin.com/jobs/search/?keywords={q}&location={loc}"},
        {"name": "Indeed Costa Rica", "url": f"https://cr.indeed.com/jobs?q={q}"},
        {"name": "Computrabajo CR", "url": f"https://cr.computrabajo.com/trabajo-de-{slug}"},
    ]


def search_all(query, settings):
    """Corre todas las fuentes activas. Un fallo en una fuente no detiene las demás."""
    results, errors = [], []
    enabled = settings.get("sources", {"remotive": True, "remoteok": True})
    jobs_fn = []
    if enabled.get("remotive", True):
        jobs_fn.append(("Remotive", lambda: fetch_remotive(query)))
    if enabled.get("remoteok", True):
        jobs_fn.append(("RemoteOK", lambda: fetch_remoteok(query)))
    if settings.get("adzuna_id") and settings.get("adzuna_key"):
        jobs_fn.append(("Adzuna", lambda: fetch_adzuna(
            query, settings["adzuna_id"], settings["adzuna_key"], settings.get("adzuna_country", "us"))))
    for feed in [u.strip() for u in settings.get("rss_feeds", "").splitlines() if u.strip()]:
        jobs_fn.append((f"RSS {feed[:40]}", lambda feed=feed: fetch_rss(feed, query)))
    for name, fn in jobs_fn:
        try:
            results.extend(fn())
        except Exception as e:  # red caída, API cambió, etc.
            errors.append(f"{name}: {e}")
    return results, errors
