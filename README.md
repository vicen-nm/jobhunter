# JobHunter

Asistente local de búsqueda de empleo con IA. Todo se guarda en tu computadora (`data/`).

## Uso
```
pip install -r requirements.txt
python app.py        # abre http://127.0.0.1:5000
```
1. **Ajustes**: pega tu API key de Anthropic y los datos SMTP de tu correo.
2. **Perfil**: sube tu CV (PDF/TXT), pulsa "Autocompletar con IA", revisa y guarda.
3. **Ofertas**: busca. La IA puntúa cada oferta (0-100) con una razón corta.
4. "Preparar propuesta" redacta la carta; la revisas en "Por aprobar".
5. Solo al pulsar **Aprobar y enviar** (con confirmación) sale el correo con tu CV adjunto.

## Fuentes
- Automáticas: Remotive, RemoteOK, Adzuna (opcional) y feeds RSS.
- LinkedIn / Indeed / Computrabajo: prohíben el scraping y la postulación automática,
  así que la app te da enlaces de búsqueda y puedes pegar la oferta con "Agregar oferta manual".

## Seguridad
- Nada se envía sin tu aprobación explícita (el servidor lo exige).
- La IA tiene instrucción de no inventar experiencia; aun así, revisa cada carta.
- Las claves se guardan en `data/jobhunter.db`: no compartas esa carpeta.
"# jobhunter" 
