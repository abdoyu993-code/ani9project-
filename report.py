"""Rapports PDF rédigés par Gemini (Google) puis envoyés à un endpoint externe.

Deux rapports : une analyse (détection CNN) ou le bilan de toutes les analyses.
Gemini rédige le texte à partir des résultats du CNN et des fiches documentaires ;
le PDF est construit localement (fpdf2), enregistré dans DATA/reports, puis
envoyé à l'endpoint configuré en multipart/form-data (champ « file »).
"""
import io
import json
import os
import re
import secrets
import threading
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
from fpdf import FPDF

import rag
import storage
from knowledge import CATALOG, search

GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/openai'
REPORTS = storage.DATA / 'reports'
FONT_DIR = '/usr/share/fonts/truetype/dejavu'
FILENAME = re.compile(r'^aura-(detection-[0-9a-f]{24}|summary)-\d{8}-\d{6}-[0-9a-f]{6}\.pdf$')
slots = threading.BoundedSemaphore(1)


# ---------------------------------------------------------------- configuration
def configuration():
    """La clé Gemini est celle de l’assistant AURA (Paramètres → Assistant)."""
    cfg = storage.settings()
    return {
        'gemini_key': cfg.get('gemini_key') or os.environ.get('GEMINI_API_KEY', ''),
        'report_model': (cfg.get('report_model') or os.environ.get('AURA_REPORT_MODEL')
                         or cfg.get('model') or os.environ.get('GEMINI_MODEL', rag.DEFAULT_MODEL)),
        'endpoint': cfg.get('report_endpoint') or os.environ.get('AURA_REPORT_ENDPOINT', ''),
        'endpoint_token': cfg.get('report_endpoint_token') or os.environ.get('AURA_REPORT_TOKEN', ''),
    }


def public_configuration():
    cfg = configuration()
    return {'report_model': cfg['report_model'], 'gemini_configured': bool(cfg['gemini_key']),
            'endpoint': cfg['endpoint'], 'endpoint_token_configured': bool(cfg['endpoint_token'])}


def check_endpoint(url):
    if not url:
        return ''
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise ValueError('URL de l’endpoint invalide : utilisez http:// ou https://.')
    return url


# ----------------------------------------------------------------------- Gemini
NO_KEY = 'Ajoutez votre clé Gemini dans Paramètres → Assistant.'


def _gemini_error(error):
    messages = {400: 'Requête refusée par Gemini : vérifiez l’identifiant du modèle.',
                401: 'Clé Gemini refusée.', 403: 'Accès Gemini refusé : vérifiez la clé et ses autorisations.',
                404: 'Modèle Gemini introuvable.', 429: 'Quota Gemini atteint. Réessayez plus tard.'}
    return ValueError(messages.get(error.response.status_code, 'Service Gemini indisponible.'))


def gemini_models():
    cfg = configuration()
    if not cfg['gemini_key']:
        raise ValueError(NO_KEY)
    try:
        response = requests.get(GEMINI_URL + '/models', headers={'Authorization': 'Bearer ' + cfg['gemini_key']}, timeout=20)
        response.raise_for_status()
        return sorted(model['id'].removeprefix('models/') for model in response.json().get('data', []))
    except requests.HTTPError as error:
        raise _gemini_error(error) from None
    except (requests.RequestException, ValueError, KeyError):
        raise ValueError('Gemini ne répond pas correctement. Réessayez.') from None


def test_gemini():
    models = gemini_models()
    model = configuration()['report_model']
    if model not in models:
        raise ValueError(f'Clé valide, mais le modèle « {model} » n’est pas disponible. Exemples : '
                         + ', '.join(m for m in models if m.startswith('gemini-') and 'flash' in m)[:400])
    return {'ok': True, 'model': model}


def gemini_json(system, user):
    """Demande à Gemini un objet JSON et le renvoie décodé."""
    cfg = configuration()
    if not cfg['gemini_key']:
        raise ValueError(NO_KEY)
    payload = {'model': cfg['report_model'], 'temperature': 0.2, 'max_tokens': 4000,
               'response_format': {'type': 'json_object'},
               'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]}
    try:
        response = requests.post(GEMINI_URL + '/chat/completions', json=payload, timeout=120,
                                 headers={'Authorization': 'Bearer ' + cfg['gemini_key']})
        response.raise_for_status()
        content = response.json()['choices'][0]['message']['content']
    except requests.HTTPError as error:
        raise _gemini_error(error) from None
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        raise ValueError('Gemini ne répond pas correctement. Réessayez.') from None
    content = re.sub(r'^```(?:json)?\s*|\s*```$', '', (content or '').strip())
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        raise ValueError('Gemini a renvoyé un texte illisible. Réessayez.') from None
    if not isinstance(data, dict):
        raise ValueError('Gemini a renvoyé un format inattendu. Réessayez.')
    return data


SYSTEM = ('Tu es un agronome qui rédige des rapports en français pour un agriculteur. '
          'Tu t’appuies uniquement sur les résultats du modèle CNN et sur les fiches fournies, '
          'que tu cites sous la forme [S1], [S2]… Tu rappelles qu’une prédiction CNN doit être '
          'confirmée par une observation au champ. Tu ne recommandes aucun produit ni dose précise. '
          'Réponds uniquement avec un objet JSON valide.')


def _sources_text(sources):
    return '\n'.join(f"[{s['id']}] {s['title']} ({s['publisher']}) : {s['text']}" for s in sources)


def _text(value, limit=1500):
    return str(value or '').strip()[:limit]


def _items(value, limit=8):
    if isinstance(value, str):
        value = [value]
    return [_text(item, 600) for item in (value or []) if _text(item)][:limit]


# ----------------------------------------------------------------------- PDF
class ReportPDF(FPDF):
    title_text = 'Rapport AURA'

    def header(self):
        self.set_font('DejaVu', 'B', 9)
        self.set_text_color(13, 110, 80)
        self.cell(0, 6, 'AgriAI AURA · ' + self.title_text, new_x='LMARGIN', new_y='NEXT', align='L')
        self.set_draw_color(210, 225, 218)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-14)
        self.set_font('DejaVu', '', 7.5)
        self.set_text_color(120, 130, 140)
        self.multi_cell(0, 3.6, 'Rapport rédigé par Gemini (Google) à partir des prédictions du CNN PlantCNN et de fiches '
                        'universitaires. Une prédiction doit être confirmée par une observation au champ. '
                        f'Page {self.page_no()}/{{nb}}', align='C')


def new_pdf(title):
    pdf = ReportPDF()
    pdf.title_text = title
    pdf.add_font('DejaVu', '', f'{FONT_DIR}/DejaVuSans.ttf')
    pdf.add_font('DejaVu', 'B', f'{FONT_DIR}/DejaVuSans-Bold.ttf')
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_margins(18, 14, 18)
    pdf.alias_nb_pages()
    pdf.set_title(title)
    pdf.set_author('AgriAI AURA')
    pdf.add_page()
    pdf.set_font('DejaVu', 'B', 19)
    pdf.set_text_color(23, 43, 77)
    pdf.multi_cell(0, 9, title, new_x='LMARGIN', new_y='NEXT', align='L')
    pdf.set_font('DejaVu', '', 9)
    pdf.set_text_color(110, 120, 135)
    pdf.cell(0, 6, 'Généré le ' + datetime.now().strftime('%d/%m/%Y à %H:%M'), new_x='LMARGIN', new_y='NEXT', align='L')
    pdf.ln(3)
    return pdf


def heading(pdf, text):
    pdf.ln(3)
    pdf.set_font('DejaVu', 'B', 12.5)
    pdf.set_text_color(13, 110, 80)
    pdf.multi_cell(0, 7, text, new_x='LMARGIN', new_y='NEXT', align='L')
    pdf.ln(1)


def paragraph(pdf, text):
    pdf.set_font('DejaVu', '', 10)
    pdf.set_text_color(40, 52, 70)
    pdf.multi_cell(0, 5.4, text, new_x='LMARGIN', new_y='NEXT', align='L')
    pdf.ln(1)


def bullets(pdf, items):
    pdf.set_font('DejaVu', '', 10)
    pdf.set_text_color(40, 52, 70)
    for item in items:
        pdf.multi_cell(0, 5.4, '•  ' + item, new_x='LMARGIN', new_y='NEXT', align='L')
        pdf.ln(0.8)


def table(pdf, header, rows, widths):
    pdf.set_font('DejaVu', 'B', 8.5)
    pdf.set_fill_color(232, 243, 238)
    pdf.set_text_color(23, 43, 77)
    for text, width in zip(header, widths):
        pdf.cell(width, 7, text, border=0, fill=True)
    pdf.ln()
    pdf.set_font('DejaVu', '', 8.5)
    pdf.set_text_color(40, 52, 70)
    for row in rows:
        if pdf.get_y() > pdf.h - 28:
            pdf.add_page()
        for text, width in zip(row, widths):
            text = str(text)
            while pdf.get_string_width(text) > width - 2 and len(text) > 3:
                text = text[:-2].rstrip() + '…'
            pdf.cell(width, 6.2, text)
        pdf.ln()
        pdf.set_draw_color(230, 236, 242)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())


def references(pdf, sources):
    if not sources:
        return
    heading(pdf, 'Sources consultées')
    pdf.set_font('DejaVu', '', 8.5)
    pdf.set_text_color(70, 85, 100)
    for s in sources:
        pdf.multi_cell(0, 4.6, f"[{s['id']}] {s['title']} — {s['publisher']}. {s['url']}", new_x='LMARGIN', new_y='NEXT', align='L')
        pdf.ln(0.6)


def label(class_name):
    plant, disease, _ = CATALOG.get(class_name, (class_name, '', ''))
    return f'{plant} · {disease}' if disease else plant


def local_date(value):
    return datetime.fromisoformat(value).astimezone().strftime('%d/%m/%Y %H:%M')


# ------------------------------------------------------------------- reports
def detection_report(identity):
    record = storage.detection(identity)
    if not record:
        raise ValueError('Détection introuvable.')
    sources = search(record['disease'] + ' ' + record['plant'], record['class_name'], limit=3)
    top = '\n'.join(f"- {label(item['class_name'])} : {item['confidence']:.1%}" for item in record['top_k'])
    content = gemini_json(SYSTEM, f'''Rédige le rapport d’une analyse de feuille.
Culture : {record['plant']}
Classe prédite par le CNN : {record['disease']} ({record['class_name']}), confiance {record['confidence']:.1%}
Trois meilleures prédictions :
{top}
Date de l’analyse : {local_date(record['created_at'])}
Fiches disponibles :
{_sources_text(sources)}

Renvoie un JSON avec exactement ces clés :
"resume" (2 à 3 phrases), "interpretation" (paragraphe sur la fiabilité de la prédiction et les confusions possibles),
"symptomes" (liste de signes à vérifier sur la plante), "recommandations" (liste d’actions concrètes),
"points_a_confirmer" (liste).''')
    pdf = new_pdf('Rapport d’analyse · ' + record['plant'])
    thumb = storage.thumbnail(identity)
    y = pdf.get_y()
    if thumb:
        pdf.image(io.BytesIO(thumb), x=pdf.l_margin, y=y, w=48)
    pdf.set_xy(pdf.l_margin + (54 if thumb else 0), y)
    pdf.set_font('DejaVu', 'B', 14)
    pdf.set_text_color(23, 43, 77)
    pdf.multi_cell(0, 7, record['disease'], new_x='LEFT', new_y='NEXT', align='L')
    pdf.set_font('DejaVu', '', 9.5)
    pdf.set_text_color(70, 85, 100)
    for line in (f"Culture : {record['plant']}", f"Confiance du CNN : {record['confidence']:.1%}",
                 f"Fichier : {record['filename']}", f"Analyse du {local_date(record['created_at'])}",
                 f"Suivi : {'examinée' if record['review'] == 'reviewed' else 'à examiner'}"):
        pdf.multi_cell(0, 5.2, line, new_x='LEFT', new_y='NEXT', align='L')
    pdf.set_y(max(pdf.get_y(), y + (50 if thumb else 0)) + 3)
    pdf.set_x(pdf.l_margin)
    heading(pdf, 'Prédictions du modèle')
    table(pdf, ['Classe', 'Confiance'], [[label(i['class_name']), f"{i['confidence']:.1%}"] for i in record['top_k']], [120, 54])
    heading(pdf, 'Résumé')
    paragraph(pdf, _text(content.get('resume')))
    heading(pdf, 'Interprétation')
    paragraph(pdf, _text(content.get('interpretation'), 2500))
    for title, key in (('Symptômes à vérifier', 'symptomes'), ('Recommandations', 'recommandations'),
                       ('Points à confirmer', 'points_a_confirmer')):
        if _items(content.get(key)):
            heading(pdf, title)
            bullets(pdf, _items(content.get(key)))
    references(pdf, sources)
    meta = {'report_type': 'detection', 'detection_id': identity, 'class_name': record['class_name'],
            'confidence': f"{record['confidence']:.4f}"}
    return bytes(pdf.output()), 'detection-' + identity, meta


def summary_report():
    records = storage.detections()
    if not records:
        raise ValueError('Aucune analyse enregistrée : analysez au moins une feuille.')
    diseases = Counter(r['plant'] + ' · ' + r['disease'] for r in records if not r['healthy'])
    crops = Counter(r['plant'] for r in records)
    healthy = sum(r['healthy'] for r in records)
    pending = sum(r['review'] == 'pending' for r in records)
    mean = sum(r['confidence'] for r in records) / len(records)
    low = sum(r['confidence'] < 0.6 for r in records)
    seen = {}
    for record in records:
        if not record['healthy']:
            for s in search(record['disease'], record['class_name'], limit=2):
                seen.setdefault(s['id'], s)
    sources = list(seen.values())[:6]
    lines = '\n'.join(f"- {local_date(r['created_at'])} · {r['plant']} · {r['disease']} · {r['confidence']:.1%}"
                      f" · {'examinée' if r['review'] == 'reviewed' else 'à examiner'}" for r in records[:80])
    content = gemini_json(SYSTEM, f'''Rédige le bilan de toutes les analyses de feuilles de l’exploitation.
Nombre d’analyses : {len(records)} ; classées saines : {healthy} ; à examiner : {pending}
Confiance moyenne du CNN : {mean:.1%} ; analyses avec une confiance < 60 % : {low}
Cultures : {dict(crops)}
Maladies suspectées (nombre d’analyses) : {dict(diseases)}
Analyses (les plus récentes d’abord) :
{lines}
Fiches disponibles :
{_sources_text(sources)}

Renvoie un JSON avec exactement ces clés :
"synthese" (paragraphe), "constats" (liste), "recommandations" (liste d’actions concrètes),
"priorites" (liste ordonnée des analyses ou maladies à traiter en premier).''')
    pdf = new_pdf('Bilan des analyses')
    heading(pdf, 'Chiffres clés')
    table(pdf, ['Indicateur', 'Valeur'], [
        ['Analyses enregistrées', len(records)], ['Classées saines', healthy],
        ['Maladies suspectées', len(records) - healthy], ['À examiner', pending],
        ['Confiance moyenne du CNN', f'{mean:.1%}'], ['Confiance inférieure à 60 %', low],
        ['Cultures', ', '.join(f'{k} ({v})' for k, v in crops.most_common())],
    ], [80, 94])
    if diseases:
        heading(pdf, 'Maladies suspectées')
        table(pdf, ['Culture · maladie', 'Analyses'], [[k, v] for k, v in diseases.most_common()], [140, 34])
    heading(pdf, 'Synthèse')
    paragraph(pdf, _text(content.get('synthese'), 3000))
    for title, key in (('Constats', 'constats'), ('Recommandations', 'recommandations'), ('Priorités', 'priorites')):
        if _items(content.get(key), 10):
            heading(pdf, title)
            bullets(pdf, _items(content.get(key), 10))
    heading(pdf, 'Détail des analyses')
    table(pdf, ['Date', 'Culture', 'Résultat', 'Confiance', 'Suivi'],
          [[local_date(r['created_at']), r['plant'], r['disease'], f"{r['confidence']:.1%}",
            'examinée' if r['review'] == 'reviewed' else 'à examiner'] for r in records], [32, 32, 56, 24, 30])
    references(pdf, sources)
    meta = {'report_type': 'summary', 'detections_count': str(len(records))}
    return bytes(pdf.output()), 'summary', meta


# ------------------------------------------------------------------ delivery
def send(pdf, filename, meta):
    cfg = configuration()
    url = check_endpoint(cfg['endpoint'])
    if not url:
        return {'sent': False, 'status': None, 'message': 'Endpoint non configuré : le PDF est seulement enregistré sur ce PC.'}
    headers = {'Authorization': 'Bearer ' + cfg['endpoint_token']} if cfg['endpoint_token'] else {}
    try:
        response = requests.post(url, files={'file': (filename, pdf, 'application/pdf')},
                                 data={**meta, 'filename': filename, 'source': 'AgriAI AURA'},
                                 headers=headers, timeout=60)
    except requests.RequestException:
        return {'sent': False, 'status': None, 'message': 'L’endpoint ne répond pas. Le PDF est enregistré sur ce PC.'}
    ok = 200 <= response.status_code < 300
    return {'sent': ok, 'status': response.status_code,
            'message': 'Rapport envoyé à l’endpoint.' if ok else f'L’endpoint a refusé le rapport (HTTP {response.status_code}). Le PDF est enregistré sur ce PC.',
            'response': response.text[:300]}


def generate_and_send(kind, identity=None):
    if not slots.acquire(blocking=False):
        raise ValueError('Un rapport est déjà en cours de génération. Réessayez dans un instant.')
    try:
        check_endpoint(configuration()['endpoint'])
        pdf, stem, meta = detection_report(identity) if kind == 'detection' else summary_report()
        now = datetime.now(timezone.utc)
        filename = f"aura-{stem}-{now.astimezone().strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}.pdf"
        meta['generated_at'] = now.isoformat()
        REPORTS.mkdir(parents=True, exist_ok=True)
        (REPORTS / filename).write_bytes(pdf)
        return {**send(pdf, filename, meta), 'filename': filename, 'size': len(pdf),
                'download_url': '/api/v1/reports/files/' + filename}
    finally:
        slots.release()


def report_file(filename):
    if not FILENAME.match(filename) or not (REPORTS / filename).is_file():
        raise FileNotFoundError(filename)
    return REPORTS / filename
