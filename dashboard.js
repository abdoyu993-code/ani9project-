'use strict';

const $ = id => document.getElementById(id);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[character]);
const icon = name => `<svg aria-hidden="true"><use href="#${name}"/></svg>`;
const percent = value => value.toLocaleString('fr-FR', {style: 'percent', maximumFractionDigits: 1});
const date = value => new Date(value).toLocaleString('fr-FR', {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'
});
const titles = {
  overview: 'Tableau de bord',
  detections: 'Historique',
  assistant: 'Assistant AURA',
  sources: 'Bibliothèque de sources',
  settings: 'Paramètres'
};
let records = [];
let catalog = {};
let setup = false;
let activePage = '';
let minimized = false;

function toast(message) {
  $('toast').textContent = message;
  $('toast').classList.add('show');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => $('toast').classList.remove('show'), 3600);
}

async function api(path, data) {
  const options = data === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401) await authentication();
    throw Error(result.error || 'Erreur du serveur');
  }
  return result;
}

// Navigation
const drawer = window.matchMedia('(max-width: 1100px)');
function menu(open) {
  document.body.classList.toggle('menu-open', open);
  $('menuButton').setAttribute('aria-expanded', String(open));
  $('shade').hidden = !open;
  document.querySelector('.shell').inert = open;
  if (open) $('navigation').querySelector('[aria-current]')?.focus();
  else if (drawer.matches && $('navigation').contains(document.activeElement)) $('menuButton').focus();
}
$('menuButton').onclick = () => menu(true);
$('shade').onclick = () => menu(false);
drawer.onchange = () => menu(false);
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !$('shade').hidden) menu(false);
});

function showAssistant() {
  const full = activePage === 'assistant';
  $('assistant').hidden = !full && (activePage !== 'overview' || minimized);
  $('restoreChat').hidden = activePage !== 'overview' || !minimized;
  $('expandChat').hidden = full;
  $('streamlit').hidden = !full;
  $('minimize').title = full ? 'Revenir au tableau de bord' : 'Réduire l’assistant';
  $('minimize').setAttribute('aria-label', $('minimize').title);
}

function page(name) {
  if (!Object.hasOwn(titles, name)) name = 'overview';
  menu(false);
  activePage = name;
  document.querySelectorAll('.page').forEach(el => el.hidden = el.id !== 'page-' + name);
  document.querySelectorAll('nav [data-page]').forEach(el => {
    if (el.dataset.page === name) el.setAttribute('aria-current', 'page');
    else el.removeAttribute('aria-current');
  });
  $('breadcrumb').textContent = titles[name];
  document.title = 'AgriVision · ' + titles[name];
  if (location.hash !== '#' + name) location.hash = name;
  showAssistant();
  window.scrollTo(0, 0);
  if (name === 'settings') {
    loadSettings().catch(error => toast(error.message));
    loadReportSettings().catch(error => toast(error.message));
  }
  if (name === 'sources') loadSources().catch(error => toast(error.message));
}

document.querySelectorAll('[data-page]').forEach(button => {
  button.onclick = () => page(button.dataset.page);
});
window.addEventListener('hashchange', () => {
  if (activePage && location.hash.slice(1) !== activePage) page(location.hash.slice(1));
});
$('today').textContent = new Date().toLocaleDateString('fr-FR', {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'
});
$('notifications').onclick = () => {
  $('cropFilter').value = '';
  $('search').value = '';
  $('stateFilter').value = 'pending';
  filterRecords();
  page('detections');
};

// Observation history
function table(rows, recent = false) {
  if (!rows.length) {
    if (records.length) return '<div class="empty-state">Aucune analyse ne correspond à ces filtres.</div>';
    return `<div class="empty-state">${icon('leaf')}<h3>Aucune analyse enregistrée</h3>
      <p>Importez une photo de feuille pour commencer votre suivi.</p>
      <button class="secondary" data-upload>Analyser une feuille</button></div>`;
  }
  const body = rows.map(record => {
    const filename = escapeHTML(record.filename);
    const id = escapeHTML(record.id);
    const plant = escapeHTML(record.plant);
    const status = record.review === 'reviewed' ? 'Examinée' : 'À examiner';
    return `<tr data-record="${id}">
      <td><div class="leaf-cell">
        <img loading="lazy" src="/api/admin/thumbnail/${id}" alt="">
        <div>${plant}${recent ? '' : `<small title="${filename}">${filename}</small>`}</div>
      </div></td>
      <td><span class="result ${record.healthy ? 'healthy' : ''}">${escapeHTML(record.disease)}</span></td>
      <td><div class="confidence"><i><em style="width:${record.confidence * 100}%"></em></i>${percent(record.confidence)}</div></td>
      <td><time datetime="${escapeHTML(record.created_at)}">${date(record.created_at)}</time></td>
      ${recent ? '' : `<td class="review">${status}</td>`}
      <td><button class="icon-button row-open" aria-label="Détails de ${filename}">${icon('next')}</button></td>
    </tr>`;
  }).join('');
  return `<div class="table-scroll"><table><thead><tr>
    <th>Culture</th><th>Résultat</th><th>Confiance</th><th>Date</th>
    ${recent ? '' : '<th>Suivi</th>'}<th aria-label="Détails"></th>
  </tr></thead><tbody>${body}</tbody></table></div>`;
}

function filterRecords() {
  const query = $('search').value.trim().toLocaleLowerCase('fr');
  const crop = $('cropFilter').value;
  const state = $('stateFilter').value;
  const filtered = records.filter(record => {
    if (crop && record.plant !== crop) return false;
    if (state === 'pending' && record.review !== 'pending') return false;
    if (state === 'disease' && record.healthy) return false;
    if (state === 'healthy' && !record.healthy) return false;
    return [record.filename, record.plant, record.disease].some(text => text.toLocaleLowerCase('fr').includes(query));
  });
  $('detectionTable').innerHTML = table(filtered);
}
['search', 'cropFilter', 'stateFilter'].forEach(id => $(id).oninput = filterRecords);

async function refresh() {
  const data = await api('/api/admin/detections');
  records = data.detections;
  catalog = data.catalog;
  const healthy = records.filter(record => record.healthy).length;
  $('statTotal').textContent = records.length;
  $('statDiseased').textContent = records.length - healthy;
  $('statHealthy').textContent = healthy;
  $('statScore').textContent = records.length ? percent(healthy / records.length) : '—';
  const pending = records.filter(record => record.review === 'pending').length;
  $('notifications').classList.toggle('pending', pending > 0);
  $('notifications').title = `Analyses à examiner (${pending})`;
  $('notifications').setAttribute('aria-label', $('notifications').title);
  $('recentTable').innerHTML = table(records.slice(0, 5), true);
  filterRecords();
  renderDistribution();
  renderActivity();
  const selected = $('chatDetection').value;
  $('chatDetection').replaceChildren(new Option('Choisir une analyse', ''));
  for (const record of records) {
    const label = `${record.plant} · ${record.disease} · ${date(record.created_at)}`;
    $('chatDetection').add(new Option(label, record.id));
  }
  $('chatDetection').value = selected;
}

function openRecord(id) {
  const record = records.find(row => row.id === id);
  if (!record) return;
  const alternatives = record.top_k.map(item => {
    const label = catalog[item.class_name];
    const text = label ? label.plant + ' · ' + label.disease : item.class_name;
    return `<div><span>${escapeHTML(text)}</span><b>${percent(item.confidence)}</b></div>`;
  });
  $('detectionDetails').innerHTML = `
    <time>${date(record.created_at)}</time>
    <div class="detail-layout">
      <img src="/api/admin/thumbnail/${escapeHTML(id)}" alt="Feuille de ${escapeHTML(record.plant)}">
      <div>
        <b>${escapeHTML(record.plant)}</b>
        <h2 id="detailTitle">${escapeHTML(record.disease)}</h2>
        <p>${escapeHTML(record.filename)}</p>
        <strong>${percent(record.confidence)} de confiance</strong>
      </div>
    </div>
    <h3>Prédictions du modèle</h3>
    <div class="detail-top">${alternatives.join('')}</div>
    <p class="detail-note">Le score indique la confiance du modèle pour cette photo. Une observation de la plante reste nécessaire pour confirmer le diagnostic.</p>
    <div class="actions">
      <button class="primary" id="askAboutRecord">${icon('spark')}Comprendre avec AURA</button>
      <button class="secondary" id="reportRecord">${icon('spark')}Rapport PDF · Gemini</button>
      <button class="secondary" id="reviewRecord">${record.review === 'reviewed' ? 'Remettre à examiner' : 'Marquer comme examinée'}</button>
    </div>`;
  $('askAboutRecord').onclick = () => {
    $('detectionDialog').close();
    page('assistant');
    $('attachment').hidden = false;
    $('chatDetection').value = id;
    $('question').focus();
  };
  $('reportRecord').onclick = event => sendReport('/api/v1/reports/detections/' + encodeURIComponent(id), event.currentTarget);
  $('reviewRecord').onclick = async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api('/api/admin/review', {id, review: record.review === 'reviewed' ? 'pending' : 'reviewed'});
      await refresh();
      $('detectionDialog').close();
      toast('Suivi mis à jour.');
    } catch (error) {
      $('detectionDialog').close();
      toast(error.message);
    } finally {
      button.disabled = false;
    }
  };
  $('detectionDialog').showModal();
}
$('closeDetection').onclick = () => $('detectionDialog').close();
document.addEventListener('click', event => {
  const row = event.target.closest('[data-record]');
  if (row) openRecord(row.dataset.record);
  if (event.target.closest('[data-upload]')) {
    menu(false);
    $('uploadInput').click();
  }
});

$('uploadInput').onchange = async event => {
  const files = Array.from(event.target.files);
  if (!files.length) return;
  if (files.length > 12) {
    toast('Sélectionnez 12 images maximum par envoi.');
    event.target.value = '';
    return;
  }
  document.querySelectorAll('[data-upload]').forEach(button => button.disabled = true);
  let success = 0;
  let failure = '';
  try {
    for (const [index, file] of files.entries()) {
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 10 * 1024 * 1024) {
        failure = 'Formats acceptés : JPG, PNG ou WebP jusqu’à 10 Mo.';
        continue;
      }
      toast(`Analyse ${index + 1}/${files.length} en cours…`);
      const response = await fetch('/api/predict', {
        method: 'POST', headers: {'Content-Type': file.type, 'X-Filename': encodeURIComponent(file.name)}, body: file
      });
      const result = await response.json();
      if (response.ok) success++;
      else failure = result.error;
    }
  } catch (error) {
    failure = error.message;
  } finally {
    event.target.value = '';
    if (success) {
      $('search').value = $('cropFilter').value = $('stateFilter').value = '';
      try {
        await refresh();
        page('detections');
      } catch (error) {
        failure = error.message;
      }
    }
    document.querySelectorAll('[data-upload]').forEach(button => button.disabled = false);
    const message = success === 1 ? '1 analyse enregistrée.' : `${success} analyses enregistrées.`;
    toast(failure ? `${message} ${failure}` : message);
  }
};

// Analytics
function renderDistribution() {
  const crops = [
    {name: 'Tomate', color: '#19865b'},
    {name: 'Pomme de terre', color: '#99cf60'},
    {name: 'Poivron', color: '#f6bf57'}
  ];
  const stops = [];
  let offset = 0;
  const legend = crops.map(crop => {
    const count = records.filter(record => record.plant === crop.name).length;
    if (count) {
      const end = offset + count / records.length * 100;
      const gap = count === records.length ? 0 : Math.min(.55, (end - offset) / 6);
      stops.push(`${crop.color} ${offset}% ${end - gap}%, white ${end - gap}% ${end}%`);
      offset = end;
    }
    return `<li style="--dot:${crop.color}">${crop.name}<b>${count}</b></li>`;
  });
  $('cropDistribution').innerHTML = `
    <div class="ring"><span><b>${records.length}</b>${records.length === 1 ? 'analyse' : 'analyses'}</span></div>
    <ul>${legend.join('')}</ul>`;
  if (stops.length) document.querySelector('.ring').style.background = `conic-gradient(${stops.join(',')})`;
}

function renderActivity() {
  const chart = $('activityChart');
  const width = chart.clientWidth;
  if (!width) return;
  const height = chart.clientHeight;
  const range = Number($('period').value);
  const days = new Map();
  for (let index = range - 1; index >= 0; index--) {
    const day = new Date();
    day.setDate(day.getDate() - index);
    days.set(day.toDateString(), {
      label: day.toLocaleDateString('fr-FR', {day: '2-digit', month: '2-digit'}),
      healthy: 0, diseased: 0
    });
  }
  for (const record of records) {
    const day = days.get(new Date(record.created_at).toDateString());
    if (day) day[record.healthy ? 'healthy' : 'diseased']++;
  }
  const values = Array.from(days.values());
  const step = Math.max(1, Math.ceil(Math.max(...values.flatMap(day => [day.healthy, day.diseased])) / 4));
  const base = height - 25;
  const left = 12 + String(step * 4).length * 7;
  const spacing = (width - left - 19) / (range - 1);
  const x = index => left + index * spacing;
  const y = count => base - (base - 9) * count / (4 * step);
  const grid = Array.from({length: 5}, (_, index) => {
    const line = y(index * step);
    return `<path d="M${left} ${line}H${width - 10}" stroke="#dfe8e2" stroke-dasharray="3 4"/>
      <text x="0" y="${line + 4}">${index * step}</text>`;
  });
  const series = (key, color) => {
    const points = values.map((day, index) => `${x(index)} ${y(day[key])}`).join(' L');
    const markers = values.map((day, index) =>
      `<circle cx="${x(index)}" cy="${y(day[key])}" r="${range === 7 ? 3.3 : 2.3}" fill="white" stroke="${color}" stroke-width="2"/>`);
    return `<defs><linearGradient id="${key}Fill" x1="0" x2="0" y1="0" y2="1">
        <stop stop-color="${color}" stop-opacity=".17"/><stop offset="1" stop-color="${color}" stop-opacity=".01"/>
      </linearGradient></defs>
      <path d="M${points} V${base} H${left}Z" fill="url(#${key}Fill)"/>
      <path d="M${points}" fill="none" stroke="${color}" stroke-width="2.35"/>
      ${markers.join('')}`;
  };
  const interval = Math.ceil(40 / spacing);
  const labels = values.map((day, index) => {
    const label = (range - 1 - index) % interval === 0 ? `<text x="${x(index)}" y="${height - 3}" text-anchor="middle">${day.label}</text>` : '';
    const tooltip = `${day.label}\nFeuilles saines · ${day.healthy}\nMaladies suspectées · ${day.diseased}`;
    const start = Math.max(0, x(index) - spacing / 2);
    const end = Math.min(width, x(index) + spacing / 2);
    return `${label}<rect x="${start}" width="${end - start}" height="${height}" fill="transparent" tabindex="0" role="img" aria-label="${tooltip}"/>`;
  });
  chart.innerHTML = `<svg viewBox="0 0 ${width} ${height}" aria-label="Détections quotidiennes">
      ${grid.join('')}${series('diseased','var(--disease)')}${series('healthy','var(--healthy)')}${labels.join('')}
    </svg><div id="chartTip" hidden></div>`;
  const tip = $('chartTip');
  chart.querySelectorAll('rect').forEach((rect, index) => {
    rect.onpointerenter = rect.onfocus = () => {
      tip.textContent = rect.getAttribute('aria-label');
      tip.hidden = false;
      const edge = tip.offsetWidth / 2;
      tip.style.left = Math.max(edge, Math.min(width - edge, x(index))) + 'px';
    };
    rect.onpointerleave = rect.onblur = () => tip.hidden = true;
  });
}
$('period').onchange = renderActivity;
new ResizeObserver(renderActivity).observe($('activityChart'));

// AURA
let chatBusy = false;
const chatHistory = [];
$('streamlit').onclick = () => {
  const detection = $('chatDetection').value;
  $('streamlit').href = detection ? '/assistant?detection_id=' + encodeURIComponent(detection) : '/assistant';
};
$('expandChat').onclick = () => page('assistant');
$('minimize').onclick = () => {
  minimized = activePage === 'overview';
  if (minimized) showAssistant();
  else page('overview');
};
$('restoreChat').onclick = () => {
  minimized = false;
  showAssistant();
  $('question').focus();
};
$('attach').onclick = () => {
  if (!records.length) return toast('Analysez une feuille pour pouvoir joindre son résultat.');
  $('attachment').hidden = false;
  $('chatDetection').focus();
};
$('detach').onclick = () => {
  $('chatDetection').value = '';
  $('attachment').hidden = true;
};
document.querySelectorAll('[data-prompt]').forEach(button => button.onclick = () => {
  $('question').value = button.dataset.prompt;
  $('question').focus();
});
$('question').onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $('inlineChat').requestSubmit();
  }
};

function bubble(content, className) {
  const node = document.createElement('div');
  node.className = className;
  node.textContent = content;
  $('chatLog').append(node);
  $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
  return node;
}

$('inlineChat').onsubmit = async event => {
  event.preventDefault();
  const question = $('question').value.trim();
  if (!question || chatBusy) return;
  chatBusy = true;
  $('sendChat').disabled = true;
  $('welcome').hidden = true;
  const detection = $('chatDetection').value;
  const context = detection ? $('chatDetection').selectedOptions[0].textContent + '\n' : '';
  bubble(context + question, 'chat-user');
  $('question').value = '';
  const response = bubble('AURA consulte les sources…', 'chat-answer');
  try {
    const result = await api('/api/v1/chat/messages', {
      question, detection_id: detection || null, history: chatHistory.slice(-6)
    });
    const mode = document.createElement('small');
    mode.textContent = result.mode === 'agentic' ? 'AURA · GEMINI' : 'AURA · DOCUMENTATION';
    mode.title = result.notice;
    response.replaceChildren(mode, document.createTextNode(result.answer));
    if (result.sources.length) {
      const links = document.createElement('div');
      links.className = 'citation-links';
      for (const source of result.sources) {
        const link = document.createElement('a');
        link.href = source.url;
        link.textContent = `[${source.id}] ${source.title} ↗`;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        links.append(link);
      }
      response.append(links);
    }
    chatHistory.push({role: 'user', content: question}, {role: 'assistant', content: result.answer.slice(0, 2000)});
  } catch (error) {
    response.textContent = error.message;
    if (!$('question').value) $('question').value = question;
  } finally {
    chatBusy = false;
    $('sendChat').disabled = false;
  }
};

async function loadSources() {
  const data = await api('/api/admin/sources');
  $('sourceLibrary').innerHTML = data.sources.map(source => `
    <article class="card source-card">
      <small>${escapeHTML(source.id)} · ${escapeHTML(source.publisher)}</small>
      <h2>${escapeHTML(source.title)}</h2>
      <p>${escapeHTML(source.text.split('. ').slice(0, 2).join('. '))}.</p>
      <details><summary>Lire la synthèse complète</summary><p>${escapeHTML(source.text)}</p></details>
      <small>${escapeHTML(source.kind)} · ${escapeHTML(source.reviewed_at)}</small>
      <a href="${escapeHTML(source.url)}" target="_blank" rel="noopener noreferrer">Consulter la source originale ↗</a>
    </article>`).join('');
}

async function loadSettings() {
  const cfg = await api('/api/admin/settings');
  $('model').value = cfg.model;
  $('settingsStatus').textContent = cfg.configured ? 'Clé enregistrée · test de connexion disponible' : 'Clé non configurée · mode documentaire actif';
}
$('settingsForm').onsubmit = async event => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type=submit]');
  submit.disabled = true;
  try {
    await api('/api/admin/settings', {model: $('model').value, api_key: $('apiKey').value.trim()});
    $('apiKey').value = '';
    await loadSettings();
    $('settingsFeedback').textContent = 'Configuration enregistrée. Testez la connexion pour vérifier votre accès.';
  } catch (error) {
    $('settingsFeedback').textContent = error.message;
  } finally {
    submit.disabled = false;
  }
};
$('testGemini').onclick = async () => {
  $('testGemini').disabled = true;
  $('settingsFeedback').textContent = 'Connexion à Gemini…';
  try {
    const result = await api('/api/admin/test-gemini', {});
    $('settingsFeedback').textContent = result.ok ? 'Gemini a répondu. Connexion validée.' : 'Réponse vide de Gemini.';
  } catch (error) {
    $('settingsFeedback').textContent = error.message;
  } finally {
    $('testGemini').disabled = false;
  }
};
$('removeKey').onclick = async () => {
  try {
    await api('/api/admin/settings', {model: $('model').value, clear_key: true});
    await loadSettings();
    $('settingsFeedback').textContent = 'Clé locale retirée.';
  } catch (error) {
    toast(error.message);
  }
};

// Rapports PDF rédigés par Gemini et envoyés à l’endpoint
async function sendReport(path, button) {
  button.disabled = true;
  const label = button.innerHTML;
  button.textContent = 'Gemini rédige le rapport…';
  try {
    const result = await api(path, {});
    $('reportMessage').textContent = result.message;
    $('reportTitle').textContent = result.sent ? 'Rapport envoyé' : 'Rapport généré';
    $('reportLink').href = result.download_url;
    $('reportLink').hidden = false;
  } catch (error) {
    $('reportTitle').textContent = 'Rapport non généré';
    $('reportMessage').textContent = error.message;
    $('reportLink').hidden = true;
  } finally {
    button.disabled = false;
    button.innerHTML = label;
  }
  if ($('detectionDialog').open) $('detectionDialog').close();
  $('reportDialog').showModal();
}
$('summaryReport').onclick = event => sendReport('/api/v1/reports/summary', event.currentTarget);
$('closeReport').onclick = () => $('reportDialog').close();

async function loadReportSettings() {
  const cfg = await api('/api/v1/reports/settings');
  $('reportModel').value = cfg.report_model;
  $('reportEndpoint').value = cfg.endpoint;
  $('reportStatus').textContent = (cfg.gemini_configured ? 'Clé Gemini enregistrée · modèle ' + cfg.report_model : 'Clé Gemini non configurée (Paramètres → Assistant)') + ' · ' +
    (cfg.endpoint ? 'endpoint configuré' + (cfg.endpoint_token_configured ? ' avec jeton' : '') : 'endpoint non configuré (PDF gardé sur ce PC)');
}
$('reportSettingsForm').onsubmit = async event => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type=submit]');
  submit.disabled = true;
  try {
    await api('/api/v1/reports/settings', {
      report_model: $('reportModel').value.trim(),
      endpoint: $('reportEndpoint').value.trim(), endpoint_token: $('reportToken').value.trim()
    });
    $('reportToken').value = '';
    await loadReportSettings();
    $('reportFeedback').textContent = 'Configuration enregistrée. Testez Gemini pour vérifier la clé et le modèle.';
  } catch (error) {
    $('reportFeedback').textContent = error.message;
  } finally {
    submit.disabled = false;
  }
};
$('testGemini').onclick = async () => {
  $('testGemini').disabled = true;
  $('reportFeedback').textContent = 'Connexion à Gemini…';
  try {
    const result = await api('/api/v1/reports/settings/test', {});
    $('reportFeedback').textContent = `Gemini a répondu. Modèle ${result.model} disponible.`;
  } catch (error) {
    $('reportFeedback').textContent = error.message;
  } finally {
    $('testGemini').disabled = false;
  }
};
$('removeToken').onclick = async () => {
  try {
    await api('/api/v1/reports/settings', {
      report_model: $('reportModel').value.trim(), endpoint: $('reportEndpoint').value.trim(),
      clear_endpoint_token: true
    });
    await loadReportSettings();
    $('reportFeedback').textContent = 'Jeton de l’endpoint retiré.';
  } catch (error) {
    toast(error.message);
  }
};

// Administrator access
async function authentication() {
  const status = await api('/api/auth/status');
  if (status.authenticated) return true;
  setup = status.setup_required;
  $('authTitle').textContent = setup ? 'Créer mon espace' : 'Connexion';
  $('authText').textContent = setup ? 'Choisissez un mot de passe de 10 caractères minimum pour protéger votre historique.' : 'Connectez-vous pour retrouver vos analyses et accéder à votre tableau de bord.';
  $('authSubmit').querySelector('span').textContent = setup ? 'Créer mon accès' : 'Se connecter';
  $('password').minLength = setup ? 10 : 1;
  $('password').autocomplete = setup ? 'new-password' : 'current-password';
  if (!$('authDialog').open) $('authDialog').showModal();
  return false;
}

$('authDialog').oncancel = event => event.preventDefault();
$('reveal').onclick = () => {
  const visible = $('password').type === 'password';
  $('password').type = visible ? 'text' : 'password';
  $('reveal').setAttribute('aria-pressed', String(visible));
  $('reveal').setAttribute('aria-label', visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe');
};
$('authForm').onsubmit = async event => {
  event.preventDefault();
  $('authSubmit').disabled = true;
  try {
    await api(setup ? '/api/auth/setup' : '/api/auth/login', {password: $('password').value});
    $('password').value = '';
    if ($('password').type === 'text') $('reveal').click();
    $('authError').textContent = '';
    $('authDialog').close();
    page(location.hash.slice(1));
    await refresh();
  } catch (error) {
    if ($('authDialog').open) $('authError').textContent = error.message;
    else toast(error.message);
  } finally {
    $('authSubmit').disabled = false;
  }
};
$('logout').onclick = async () => {
  try {
    await api('/api/auth/logout', {});
    location.reload();
  } catch (error) {
    toast(error.message);
  }
};

async function init() {
  try {
    if (await authentication()) {
      page(location.hash.slice(1));
      await refresh();
    }
  } catch (error) {
    toast('Serveur indisponible. ' + error.message);
  }
}
init();
