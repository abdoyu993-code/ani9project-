import { createField, home } from './field3d.js';
('use strict');
const $ = (id) => document.getElementById(id);
const canvas = $('world');
let missionGeneration = 0;
let gamepadIndex = null,
  gamepadPosition = { ...home },
  gamepadManual = false,
  gamepadButtons = [],
  gamepadLast = 0;
let terrainPhotos = [],
  selectedPhoto = 0,
  placingPhoto = null,
  photoSequence = 0,
  importing = false;
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
let angle = 0,
  zoom = 1,
  tilt = 0.43,
  layer = 'natural',
  quiet = reduceMotion,
  selected = 0,
  lastTime = 0,
  elapsed = 0,
  mission = 'ready',
  progress = 0,
  history = [];
// Example photos for the simulated observations.
// A https://iriis2.britelynx.com/fr/node/30130
// B https://simplegardenlife.com/water-tomato-plants/
// C https://extension.purdue.edu/county/pike/pages/growing-tomatoes-faq.html
const observations = [
  {
    n: '01',
    x: -2.1,
    z: 2.5,
    short: 'Alternariose suspectée',
    summary: 'Des taches foliaires ont été signalées dans la zone A.',
    zone: 'A · Rang 04',
    plants: '06',
    priority: 'Haute',
    confidence: 91,
    index: 'A–04',
    advice:
      'Photographier de près les feuilles tachées, puis faire confirmer la cause par un agronome avant tout traitement.',
  },
  {
    n: '02',
    x: 3.4,
    z: -1.7,
    short: 'Stress hydrique possible',
    summary: 'Une variation de vigueur apparaît dans la zone B.',
    zone: 'B · Rang 09',
    plants: '12',
    priority: 'Modérée',
    confidence: 76,
    index: 'B–09',
    advice:
      'Contrôler l’humidité du sol et le fonctionnement de l’irrigation. Un changement de couleur ne suffit pas à identifier sa cause.',
  },
  {
    n: '03',
    x: 2.9,
    z: 3.4,
    short: 'Taches foliaires à explorer',
    summary: 'Un groupe de plants présente des signes à examiner.',
    zone: 'C · Rang 14',
    plants: '04',
    priority: 'Haute',
    confidence: 88,
    index: 'C–14',
    advice:
      'Comparer plusieurs feuilles et prélever des photos rapprochées. Les signes peuvent avoir plusieurs origines.',
  },
];
let field;
try {
  field = createField(canvas, observations);
} catch (error) {
  $('sceneState').textContent = 'WebGL indisponible · activez l’accélération graphique';
  throw error;
}
function notify(text) {
  const container = document.querySelector('dialog[open]') || document.body;
  if ($('toast').parentElement !== container) container.append($('toast'));
  $('toast').textContent = text;
  $('toast').classList.add('show');
  clearTimeout(notify.timer);
  notify.timer = setTimeout(() => $('toast').classList.remove('show'), 3600);
}
function buildTerrain() {
  field.camera(angle, tilt, zoom);
  const north = Math.atan2(Math.sin(0.68 + angle), Math.cos(0.68 + angle) * Math.sin(tilt * 1.42));
  document.querySelector('.compass').style.setProperty('--north', north + 'rad');
}
function resize() {
  const rect = canvas.parentElement.getBoundingClientRect();
  field.resize(rect.width, rect.height);
  buildTerrain();
  updatePositions();
}
function updatePositions() {
  const items = terrainPhotos.length ? terrainPhotos : observations;
  document.querySelectorAll('.hotspot').forEach((button, i) => {
    if (!items[i]) return;
    const height = terrainPhotos.length ? 2.25 : i === 1 ? 1.8 : 0.9;
    const point = field.project(items[i].x, items[i].z, height);
    button.style.left = point.x + 'px';
    button.style.top = point.y + 'px';
  });
}

// Start above the orchard, traverse the beds and return to the departure point.
const circuit = [
  [home.x, home.z],
  [4.8, -4.1],
  [4.8, 4.8],
  [2.4, 4.8],
  [2.4, -3.6],
  [0, -3.6],
  [0, 4.8],
  [-2.4, 4.8],
  [-2.4, -0.5],
  [-4.8, -0.5],
  [-4.8, 4.8],
  [home.x, home.z],
];
const legs = circuit.slice(1).map(([x, z], i) => Math.hypot(x - circuit[i][0], z - circuit[i][1]));
const routeLength = legs.reduce((sum, distance) => sum + distance, 0);
function dronePosition() {
  if (gamepadIndex !== null && gamepadManual) return gamepadPosition;
  if (terrainPhotos.length) return photoDronePosition();
  let distance = (progress / 100) * routeLength;
  let i = 0;
  while (i < legs.length - 1 && distance > legs[i]) distance -= legs[i++];
  const t = distance / legs[i];
  const [x, z] = circuit[i];
  return { x: x + (circuit[i + 1][0] - x) * t, z: z + (circuit[i + 1][1] - z) * t, h: home.h };
}
function deadzone(value, threshold = 0.16) {
  const magnitude = Math.abs(value);
  return magnitude < threshold ? 0 : (Math.sign(value) * (magnitude - threshold)) / (1 - threshold);
}
function setGamepadStatus(connected, name = '') {
  const status = $('gamepadStatus');
  if (!status) return;
  status.textContent = connected ? 'Manette connectée' : 'Manette déconnectée';
  status.classList.toggle('connected', connected);
  status.title = connected ? name : 'Branchez le joystick et appuyez sur un bouton.';
  if (connected && name.toLowerCase().includes('extreme 3d')) $('gamepadHelp').hidden = false;
}
function pollGamepad(timestamp) {
  if (gamepadIndex === null || timestamp - gamepadLast < 32) return;
  gamepadLast = timestamp;
  const pad = navigator.getGamepads?.()[gamepadIndex];
  if (!pad) {
    gamepadIndex = null;
    gamepadManual = false;
    setGamepadStatus(false);
    return;
  }
  const x = deadzone(pad.axes[0] || 0),
    z = deadzone(pad.axes[1] || 0),
    slider = deadzone(pad.axes[2] || 0, 0.2);
  if (gamepadManual) {
    gamepadPosition.x = Math.max(-5.4, Math.min(5.4, gamepadPosition.x + x * 0.095));
    gamepadPosition.z = Math.max(-5.4, Math.min(5.4, gamepadPosition.z + z * 0.095));
    gamepadPosition.h = Math.max(0.65, Math.min(4.5, gamepadPosition.h + slider * 0.04));
    if (x || z || slider) {
      if (mission === 'running') {
        mission = 'paused';
        setLaunch('Reprendre');
        $('sceneState').textContent = 'Pilotage manuel · Pause';
      } else $('sceneState').textContent = 'Pilotage manuel';
      $('missionLabel').textContent = terrainPhotos.length
        ? 'Joystick · survolez une photo et appuyez sur le bouton 1 pour l’analyser.'
        : 'Joystick · pilotage virtuel actif.';
    }
  }
  pad.buttons.forEach((button, i) => {
    const pressed = typeof button === 'object' ? button.pressed : button > 0;
    if (pressed && !gamepadButtons[i]) {
      if (i === 0) {
        if (mission === 'analyzing') return;
        if (terrainPhotos.length && gamepadManual) {
          captureNearestPhoto();
        } else $('startMission').click();
      } else if (i === 1 && mission !== 'analyzing') {
        const current = dronePosition();
        gamepadManual = !gamepadManual;
        gamepadPosition = { ...current };
        mission = 'ready';
        progress = 0;
        $('sceneState').textContent = 'Drone en attente';
        $('missionLabel').textContent = gamepadManual
          ? 'Pilotage manuel activé. Bouton 1 : analyser la photo la plus proche.'
          : 'Retour au point de départ.';
      } else if (i === 2) turn(-Math.PI / 8);
      else if (i === 3) turn(Math.PI / 8);
    }
    gamepadButtons[i] = pressed;
  });
}
window.addEventListener('gamepadconnected', (event) => {
  gamepadIndex = event.gamepad.index;
  gamepadButtons = [];
  setGamepadStatus(true, event.gamepad.id);
  notify('Joystick connecté · ' + event.gamepad.id);
});
window.addEventListener('gamepaddisconnected', (event) => {
  if (gamepadIndex === event.gamepad.index) {
    gamepadIndex = null;
    gamepadManual = false;
    gamepadButtons = [];
    setGamepadStatus(false);
    notify('Joystick déconnecté.');
  }
});
$('closeGamepadHelp').onclick = () => ($('gamepadHelp').hidden = true);
function captureNearestPhoto() {
  if (!terrainPhotos.length) return;
  let nearest = 0,
    distance = Infinity;
  terrainPhotos.forEach((photo, i) => {
    const d = Math.hypot(photo.x - gamepadPosition.x, photo.z - gamepadPosition.z);
    if (d < distance) {
      nearest = i;
      distance = d;
    }
  });
  if (distance > 1.35) {
    notify('Approchez le drone d’une photo pour la capturer.');
    return;
  }
  const photo = terrainPhotos[nearest];
  selectedPhoto = nearest;
  if (!photo.captured) {
    photo.captured = true;
    analyzePhoto(photo);
    progress = (100 * terrainPhotos.filter((p) => p.captured).length) / terrainPhotos.length;
    refreshPhotoMarkers();
    updatePhotoMission();
    if (progress === 100) finishPhotoMission();
    notify('Photo ' + (nearest + 1) + ' capturée · analyse CNN en cours.');
  } else if (photo.status === 'error') {
    analyzePhoto(photo);
    notify('Nouvelle tentative d’analyse.');
  } else notify(photo.result ? 'Cette photo est déjà analysée.' : 'Analyse de cette photo en cours.');
  selectTerrainPhoto(nearest);
}
function render(timestamp) {
  requestAnimationFrame(render);
  if (document.hidden || timestamp - lastTime < 1000 / 36) return;
  pollGamepad(timestamp);
  const dt = lastTime ? Math.min(1, (timestamp - lastTime) / 1000) : 0;
  lastTime = timestamp;
  if (!quiet) elapsed += dt;
  if (mission === 'running' && !gamepadManual) {
    const duration = terrainPhotos.length ? (terrainPhotos.length + 1) * 3.5 : 25;
    progress = Math.min(100, progress + (dt * 100) / duration);
    updateMission();
    if (terrainPhotos.length) captureVisitedPhotos();
    if (progress === 100) finishMission();
  }
  const pos = dronePosition();
  field.draw(pos, terrainPhotos, layer, elapsed, gamepadManual, mission === 'running');
  const label = field.project(pos.x, pos.z, pos.h + 0.6);
  $('droneLabel').style.left = label.x + 'px';
  $('droneLabel').style.top = label.y + 'px';
  $('droneLabel').hidden = label.y < 32 || label.x < 60 || label.x > canvas.clientWidth - 60;
  $('droneAltitude').textContent = Math.round((pos.h * 18) / home.h) + ' m';
}
document.addEventListener('visibilitychange', () => (lastTime = 0));

function selectObservation(i) {
  if (terrainPhotos.length) return selectTerrainPhoto(i);
  selected = i;
  const ob = observations[i];
  const preview = document.querySelector('.leaf-art');
  preview.src = 'vendor/zone-' + ob.index[0].toLowerCase() + '.jpg';
  preview.alt = 'Illustration de la zone ' + ob.index[0] + ' · ' + ob.short;
  $('observationNum').textContent = ob.n;
  $('diagTitle').textContent = ob.short;
  $('diagSummary').textContent = ob.summary;
  $('confidence').textContent = ob.confidence + ' %';
  $('confidenceBar').style.width = ob.confidence + '%';
  $('zoneValue').textContent = ob.zone;
  $('plantsValue').textContent = ob.plants;
  $('priorityValue').textContent = ob.priority;
  $('leafIndex').textContent = ob.index;
  $('riskLabel').textContent = i === 1 ? 'À surveiller' : 'À vérifier';
  document.querySelectorAll('.hotspot').forEach((button, j) => {
    button.classList.toggle('active', j === i);
    button.setAttribute('aria-pressed', String(j === i));
  });
  if (!quiet) preview.animate?.([{ opacity: 0.5 }, { opacity: 1 }], { duration: 240 });
}
function stepZone(direction) {
  const count = terrainPhotos.length || observations.length;
  const index = terrainPhotos.length ? selectedPhoto : selected;
  selectObservation((index + direction + count) % count);
}
$('previousZone').onclick = () => stepZone(-1);
$('nextZone').onclick = () => stepZone(1);

document.querySelectorAll('[data-layer]').forEach(
  (btn) =>
    (btn.onclick = () => {
      layer = btn.dataset.layer;
      document.querySelectorAll('[data-layer]').forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      buildTerrain();
      notify(
        terrainPhotos.length
          ? layer === 'health'
            ? 'Consultez chaque photo pour voir sa prédiction CNN.'
            : layer === 'wire'
              ? 'Structure et positions de vos photos.'
              : 'Vos photos réelles sur la parcelle virtuelle.'
          : layer === 'natural'
            ? 'Couleurs du vivant · vue illustrée'
            : layer === 'health'
              ? 'Carte de santé simulée · les zones orange sont à vérifier'
              : 'Structure de la parcelle · représentation géométrique',
      );
    }),
);
function turn(delta) {
  angle += delta;
  buildTerrain();
  updatePositions();
}
function magnify(factor) {
  zoom = Math.max(0.72, Math.min(1.55, zoom * factor));
  buildTerrain();
  updatePositions();
}
$('zoomIn').onclick = () => magnify(1.13);
$('zoomOut').onclick = () => magnify(1 / 1.13);
$('rotateLeft').onclick = () => turn(-Math.PI / 8);
$('rotateRight').onclick = () => turn(Math.PI / 8);
$('resetCamera').onclick = () => {
  angle = 0;
  zoom = 1;
  tilt = 0.43;
  resize();
};
$('ambientBtn').setAttribute('aria-pressed', String(quiet));
$('ambientBtn').onclick = () => {
  quiet = !quiet;
  $('ambientBtn').setAttribute('aria-pressed', String(quiet));
  notify(quiet ? 'Animations réduites' : 'Animations activées');
};

function updateMission() {
  if (terrainPhotos.length) {
    updatePhotoMission();
    return;
  }
  const pct = Math.floor(progress);
  $('progressFill').style.width = pct + '%';
  $('progressPercent').textContent = pct + '%';
  $('progressText').textContent =
    pct < 10 ? 'Décollage virtuel' : pct < 95 ? 'Observation des cultures' : 'Préparation du rapport';
  if (mission === 'running') $('sceneState').textContent = 'Survol en cours';
}
function setLaunch(label, icon = 'play') {
  $('startMission').innerHTML = '<svg><use href="#i-' + icon + '"/></svg><span>' + label + '</span>';
}
$('startMission').onclick = () => {
  gamepadManual = false;
  if (mission === 'running') {
    mission = 'paused';
    setLaunch('Reprendre');
    $('sceneState').textContent = 'Survol en pause';
    $('progressText').textContent = 'Observation suspendue';
    return;
  }
  if (placingPhoto) {
    placingPhoto = null;
    canvas.style.cursor = '';
    $('legendHelp').textContent = 'Cliquer sur une photo pour l’examiner';
  }
  if (mission === 'analyzing') return;
  if (mission === 'done') {
    resetInference();
    progress = 0;
    terrainPhotos.forEach((p) => (p.captured = false));
    refreshPhotoMarkers();
    if (terrainPhotos.length) selectTerrainPhoto(selectedPhoto);
  }
  mission = 'running';
  setLaunch('Mettre en pause', 'pause');
  $('missionLabel').textContent = 'Scout 01 · Survol automatique';
  $('sceneState').textContent = 'Survol en cours';
};
function finishMission() {
  if (terrainPhotos.length) {
    finishPhotoMission();
    return;
  }
  mission = 'done';
  setLaunch('Nouveau survol');
  $('sceneState').textContent = 'Survol terminé';
  $('progressText').textContent = 'Inspection terminée';
  $('missionLabel').textContent = '3 zones à vérifier';
  history.unshift({
    time: new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }),
    n: history.length + 1,
    mode: 'demo',
  });
  notify('Exploration terminée · 1 800 plants fictifs · 3 zones à vérifier');
}
$('resetMission').onclick = () => {
  gamepadManual = false;
  placingPhoto = null;
  canvas.style.cursor = '';
  resetInference();
  terrainPhotos.forEach((p) => (p.captured = false));
  if (terrainPhotos.length) {
    refreshPhotoMarkers();
    selectTerrainPhoto(selectedPhoto);
  }
  mission = 'ready';
  progress = 0;
  $('progressFill').style.width = '0%';
  $('progressPercent').textContent = '0%';
  $('progressText').textContent = 'Prêt au décollage';
  $('sceneState').textContent = 'Drone en attente';
  $('missionLabel').textContent = 'Scout 01 · Survol automatique';
  setLaunch('Lancer le survol');
};
$('detailBtn').onclick = () => {
  if (terrainPhotos.length) {
    showPhotoDetails();
    return;
  }
  const o = observations[selected];
  $('detailTitle').textContent = o.short;
  $('detailText').textContent = o.summary;
  $('detailFacts').innerHTML =
    '<div><small>Zone</small><b>' +
    o.index +
    '</b></div><div><small>Plants simulés</small><b>' +
    o.plants +
    '</b></div><div><small>Score simulé</small><b>' +
    o.confidence +
    '%</b></div>';
  $('detailAdvice').textContent = o.advice;
  $('detailDialog').querySelector('.disclaimer').textContent =
    'Les mesures et diagnostics de cet univers sont fictifs. Ils ne constituent pas un diagnostic agronomique.';
  $('detailDialog').showModal();
};
function activeTab(tab) {
  document.querySelectorAll('[data-tab]').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
}
document.querySelectorAll('[data-tab]').forEach(
  (b) =>
    (b.onclick = () => {
      const tab = b.dataset.tab;
      activeTab(tab);
      if (tab === 'lab') $('labDialog').showModal();
      if (tab === 'explore') $('resetCamera').click();
      if (tab === 'missions') {
        $('missionHistory').innerHTML = history.length
          ? history
              .map(
                (m) =>
                  '<div class="history-row"><div><strong>Exploration ' +
                  String(m.n).padStart(2, '0') +
                  '</strong><small>Aujourd’hui · ' +
                  m.time +
                  ' · ' +
                  (m.mode === 'photos' ? m.count + ' photo' + (m.count > 1 ? 's' : '') : '12,4 ha simulés') +
                  '</small></div><span>TERMINÉE<br><br>' +
                  (m.mode === 'photos' ? m.success + ' / ' + m.count + ' analysées' : '3 zones fictives') +
                  '</span></div>',
              )
              .join('')
          : '<div class="history-row"><div><strong>Votre première mission vous attend.</strong><small>Lancez une exploration pour créer un rapport fictif.</small></div></div>';
        $('missionsDialog').showModal();
      }
    }),
);
document.querySelectorAll('dialog').forEach((d) => {
  d.addEventListener('close', () => {
    activeTab('explore');
    if (d.contains($('toast'))) document.body.append($('toast'));
  });
  d.addEventListener('click', (e) => {
    if (e.target === d) {
      const r = d.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) d.close();
    }
  });
});
document.querySelectorAll('[data-close]').forEach((b) => (b.onclick = () => b.closest('dialog').close()));
$('backToFlight').onclick = () => $('missionsDialog').close();
function flightBusy() {
  return mission === 'running' || mission === 'paused' || mission === 'analyzing';
}
function rebuildPhotoPins() {
  const items = terrainPhotos.length ? terrainPhotos : observations;
  $('hotspots').replaceChildren();
  items.forEach((p, i) => {
    const b = document.createElement('button');
    b.className = 'hotspot' + ((terrainPhotos.length ? selectedPhoto : selected) === i ? ' active' : '');
    if (terrainPhotos.length) b.classList.add('photo-hotspot');
    b.innerHTML =
      '<span class="bubble">' + String(i + 1).padStart(2, '0') + '</span><span class="stem"></span>';
    b.setAttribute(
      'aria-label',
      terrainPhotos.length ? 'Photo ' + (i + 1) + ' : ' + p.name : p.zone + ' · ' + p.short,
    );
    b.setAttribute('aria-pressed', String(b.classList.contains('active')));
    b.title = b.getAttribute('aria-label');
    b.onclick = () => {
      selectObservation(i);
      if (matchMedia('(max-width: 900px)').matches)
        $('inspector').scrollIntoView({ behavior: quiet ? 'instant' : 'smooth', block: 'nearest' });
    };
    $('hotspots').appendChild(b);
  });
  updatePositions();
  refreshPhotoMarkers();
}
function refreshPhotoMarkers() {
  if (!terrainPhotos.length) return;
  document.querySelectorAll('.hotspot').forEach((b, i) => {
    b.classList.toggle('captured', !!terrainPhotos[i]?.captured);
    b.classList.toggle('active', i === selectedPhoto);
    b.setAttribute('aria-pressed', String(i === selectedPhoto));
  });
  $('photoCount').textContent = terrainPhotos.length;
}
function photoDronePosition() {
  if (mission === 'ready') return home;
  const steps = terrainPhotos.length + 1,
    u = Math.min((progress / 100) * steps, steps - 0.00001),
    idx = Math.floor(u),
    fraction = u - idx,
    from = idx ? terrainPhotos[idx - 1] : home,
    to = idx < terrainPhotos.length ? terrainPhotos[idx] : home;
  const raw = Math.min(1, fraction / 0.65),
    t = raw * raw * (3 - 2 * raw);
  return { x: from.x + (to.x - from.x) * t, z: from.z + (to.z - from.z) * t, h: home.h };
}
function photoStatus(p) {
  return p.result
    ? labelFor(p.result.class_name)
    : p.status === 'pending'
      ? 'Analyse en cours…'
      : p.status === 'error'
        ? 'Erreur : ' + p.error
        : p.captured
          ? 'En attente d’analyse'
          : 'À survoler';
}
function labelFor(name) {
  return name.replace(/_+/g, ' ').trim();
}
function selectTerrainPhoto(i) {
  if (!terrainPhotos.length) return;
  selectedPhoto = Math.max(0, Math.min(i, terrainPhotos.length - 1));
  const p = terrainPhotos[selectedPhoto];
  $('observationNum').textContent = String(selectedPhoto + 1).padStart(2, '0');
  $('observationKind').textContent = 'Votre photo';
  document.querySelector('.leaf-art').style.visibility = 'hidden';
  $('terrainPhotoPreview').hidden = false;
  $('terrainPhotoPreview').src = p.url;
  $('diagTitle').textContent = photoStatus(p);
  $('diagSummary').textContent =
    p.name + (p.result ? ' · Classe prédite par le CNN.' : ' · Analyse au passage du drone.');
  $('confidenceLabel').textContent = 'Score du CNN';
  $('confidence').textContent = p.result ? (p.result.confidence * 100).toFixed(1) + ' %' : '—';
  $('confidenceBar').style.width = p.result ? p.result.confidence * 100 + '%' : '0%';
  $('zoneLabel').textContent = 'Photo';
  $('plantsLabel').textContent = 'Capture';
  $('priorityLabel').textContent = 'Analyse';
  $('zoneValue').textContent = String(selectedPhoto + 1).padStart(2, '0');
  $('plantsValue').textContent = p.captured ? 'Oui' : 'À venir';
  $('priorityValue').textContent = p.result
    ? 'Terminée'
    : p.status === 'error'
      ? 'Échec'
      : p.status === 'pending'
        ? 'En cours'
        : 'À venir';
  $('leafIndex').textContent = 'Photo ' + (selectedPhoto + 1);
  $('riskLabel').textContent = p.result
    ? 'Prédiction CNN'
    : p.status === 'error'
      ? 'Échec'
      : p.status === 'pending'
        ? 'En cours'
        : 'En attente';
  $('detailBtn').innerHTML = 'Voir l’analyse <svg><use href="#i-arrow"/></svg>';
  $('movePhoto').hidden = false;
  refreshPhotoMarkers();
}
function resetInference() {
  missionGeneration++;
  terrainPhotos.forEach((p) => {
    p.controller?.abort();
    p.controller = null;
    p.result = null;
    p.status = null;
    p.error = null;
    p.promise = null;
  });
  $('startMission').disabled = false;
}
async function analyzePhoto(p) {
  const generation = missionGeneration;
  p.status = 'pending';
  p.controller = new AbortController();
  const timer = setTimeout(() => p.controller?.abort(), 60000);
  p.promise = (async () => {
    try {
      const response = await fetch('/api/predict', {
        method: 'POST',
        headers: { 'Content-Type': p.file.type, 'X-Filename': encodeURIComponent(p.name) },
        body: p.file,
        signal: p.controller.signal,
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'Serveur indisponible');
      if (!Number.isFinite(result.confidence) || typeof result.class_name !== 'string')
        throw new Error('Réponse du modèle invalide');
      if (generation === missionGeneration) {
        p.result = result;
        p.status = 'done';
      }
    } catch (error) {
      if (generation === missionGeneration) {
        p.status = 'error';
        p.error = error.name === 'AbortError' ? 'Délai dépassé' : error.message;
      }
    } finally {
      clearTimeout(timer);
      if (generation === missionGeneration) {
        renderPhotoList();
        if (terrainPhotos[selectedPhoto] === p) selectTerrainPhoto(selectedPhoto);
      }
    }
  })();
  return p.promise;
}

function photoMode() {
  document.body.classList.toggle('photo-mode', terrainPhotos.length > 0);
  $('clearPhotos').hidden = !terrainPhotos.length;
  $('photoCount').textContent = terrainPhotos.length || '';
  if (terrainPhotos.length) {
    $('legendFirst').textContent = 'Photo capturée';
    $('legendSecond').textContent = 'Photo à survoler';
    $('legendHelp').textContent = 'Cliquer sur une photo pour l’examiner';
    $('modeFootnote').textContent = 'Drone virtuel · Photos réelles';
    selectTerrainPhoto(selectedPhoto);
  } else {
    document.querySelector('.leaf-art').style.visibility = 'visible';
    $('terrainPhotoPreview').hidden = true;
    $('movePhoto').hidden = true;
    $('observationKind').textContent = 'Simulation';
    $('confidenceLabel').textContent = 'Confiance simulée';
    $('zoneLabel').textContent = 'Zone';
    $('plantsLabel').textContent = 'Plants';
    $('priorityLabel').textContent = 'Priorité';
    $('legendFirst').textContent = 'Culture saine';
    $('legendSecond').textContent = 'À vérifier';
    $('legendHelp').textContent = 'Sélectionnez un repère';
    $('modeFootnote').textContent = 'Simulation';
    $('detailBtn').innerHTML = 'Examiner la zone <svg><use href="#i-arrow"/></svg>';
    selectObservation(0);
  }
  rebuildPhotoPins();
  buildTerrain();
  renderPhotoList();
}
function updatePhotoMission() {
  const count = terrainPhotos.filter((p) => p.captured).length;
  $('progressFill').style.width = progress + '%';
  $('progressPercent').textContent = Math.floor(progress) + '%';
  $('progressText').textContent = count + ' / ' + terrainPhotos.length + ' photos capturées';
  $('sceneState').textContent = 'Survol des photos';
  $('missionLabel').textContent = 'Vos photos · analyse CNN au survol.';
}
function captureVisitedPhotos() {
  let changed = false;
  terrainPhotos.forEach((p, i) => {
    if (!p.captured && progress >= ((i + 0.65) / (terrainPhotos.length + 1)) * 100) {
      p.captured = true;
      analyzePhoto(p);
      selectTerrainPhoto(i);
      changed = true;
    }
  });
  if (changed) {
    refreshPhotoMarkers();
    updatePhotoMission();
  }
}
async function finishPhotoMission() {
  mission = 'analyzing';
  const generation = missionGeneration;
  $('startMission').disabled = true;
  setLaunch('Analyse en cours');
  $('sceneState').textContent = 'Analyse des photos';
  await Promise.all(terrainPhotos.map((p) => p.promise));
  if (generation !== missionGeneration) return;
  mission = 'done';
  $('startMission').disabled = false;
  setLaunch('Nouveau survol');
  const success = terrainPhotos.filter((p) => p.result).length,
    errors = terrainPhotos.length - success;
  $('sceneState').textContent = errors ? 'Survol avec erreurs' : 'Survol terminé';
  $('progressText').textContent = success + ' / ' + terrainPhotos.length + ' analyses réussies';
  $('missionLabel').textContent = errors
    ? 'Relancez le survol pour réessayer.'
    : 'Résultats CNN disponibles sur chaque photo.';
  history.unshift({
    time: new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }),
    n: history.length + 1,
    mode: 'photos',
    count: terrainPhotos.length,
    success,
    errors,
    results: terrainPhotos.map((p) => ({ name: p.name, result: p.result, error: p.error })),
  });
  notify(
    errors
      ? 'Certaines photos n’ont pas pu être analysées.'
      : 'Analyse terminée. Sélectionnez un repère pour voir le résultat.',
  );
  renderPhotoList();
}
function showPhotoDetails() {
  const p = terrainPhotos[selectedPhoto];
  $('detailTitle').textContent = photoStatus(p);
  $('detailText').textContent = p.name;
  $('detailFacts').replaceChildren();
  const entries = p.result
    ? p.result.top_k.map((r) => [labelFor(r.class_name), (r.confidence * 100).toFixed(2) + ' %'])
    : [['Analyse', photoStatus(p)]];
  for (const [label, value] of entries) {
    const div = document.createElement('div'),
      small = document.createElement('small'),
      b = document.createElement('b');
    small.textContent = label;
    b.textContent = value;
    div.append(small, b);
    $('detailFacts').append(div);
  }
  $('detailAdvice').textContent = p.result
    ? 'Les trois classes les mieux notées sont affichées ci-dessus. Le modèle reconnaît 15 classes de feuilles de tomate, pomme de terre et poivron.'
    : p.status === 'error'
      ? 'Vérifiez que le serveur start.sh est actif, puis relancez le survol.'
      : 'Lancez le survol pour analyser cette photo.';
  $('detailDialog').querySelector('.disclaimer').textContent =
    'Score du modèle parmi ses classes connues, pas une confirmation agronomique. Une image hors de ces classes peut aussi recevoir un score élevé. Le vol reste virtuel.';
  $('detailDialog').showModal();
}

function renderPhotoList() {
  const list = $('terrainPhotoList');
  list.replaceChildren();
  terrainPhotos.forEach((p, i) => {
    const card = document.createElement('div');
    card.className = 'photo-item';
    const img = document.createElement('img');
    img.src = p.url;
    img.alt = 'Photo ' + (i + 1);
    const text = document.createElement('div');
    const name = document.createElement('b');
    name.textContent = String(i + 1).padStart(2, '0') + ' · ' + p.name;
    const state = document.createElement('small');
    state.textContent = photoStatus(p);
    text.append(name, state);
    const view = document.createElement('button');
    view.textContent = 'Voir';
    view.className = 'photo-view';
    view.onclick = () => {
      selectTerrainPhoto(i);
      $('labDialog').close();
    };
    const remove = document.createElement('button');
    remove.textContent = '×';
    remove.className = 'photo-remove';
    remove.setAttribute('aria-label', 'Retirer ' + p.name);
    remove.onclick = () => {
      if (flightBusy()) {
        notify('Réinitialisez la mission avant de retirer une photo.');
        return;
      }
      URL.revokeObjectURL(p.url);
      terrainPhotos.splice(i, 1);
      selectedPhoto = Math.min(selectedPhoto, Math.max(0, terrainPhotos.length - 1));
      placingPhoto = null;
      $('resetMission').onclick();
      photoMode();
    };
    card.append(img, text, view, remove);
    list.appendChild(card);
  });
}
$('addPhotos').onclick = () => {
  renderPhotoList();
  activeTab('lab');
  $('labDialog').showModal();
};
$('launchPhotoMission').onclick = () => $('labDialog').close();
$('photoInput').onchange = async (e) => {
  if (importing) return;
  if (flightBusy()) {
    notify('Réinitialisez la mission avant d’ajouter des photos.');
    e.target.value = '';
    return;
  }
  importing = true;
  e.target.disabled = true;
  $('startMission').disabled = true;
  let added = 0,
    failed = 0;
  try {
    for (const file of Array.from(e.target.files)) {
      if (terrainPhotos.length >= 12) {
        notify('La parcelle peut contenir 12 photos maximum.');
        break;
      }
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 10 * 1024 * 1024) {
        failed++;
        continue;
      }
      const url = URL.createObjectURL(file);
      try {
        const image = await new Promise((resolve, reject) => {
          const im = new Image();
          im.onload = () => resolve(im);
          im.onerror = reject;
          im.src = url;
        });
        const slots = [
          [-3.3, 2.4],
          [3.8, -2.5],
          [3.2, 3.8],
          [0.1, -3.8],
          [0.1, 0.2],
          [3.8, 0.8],
          [-3.2, 4.7],
          [0.2, 3.9],
          [5.2, 4.1],
          [-5.2, -0.7],
          [1.8, -1.5],
          [1.8, 2.1],
        ];
        const pos =
          slots.find((s) => terrainPhotos.every((p) => Math.hypot(p.x - s[0], p.z - s[1]) > 1.5)) ||
          slots[terrainPhotos.length];
        terrainPhotos.push({
          id: ++photoSequence,
          file,
          name: file.name,
          url,
          image,
          x: pos[0],
          z: pos[1],
          captured: false,
        });
        added++;
      } catch {
        URL.revokeObjectURL(url);
        failed++;
      }
    }
    if (added) {
      selectedPhoto = terrainPhotos.length - 1;
      $('resetMission').onclick();
      photoMode();
      notify(
        added +
          ' photo(s) placée(s) sur la parcelle' +
          (failed ? ' · ' + failed + ' fichier(s) ignoré(s)' : ''),
      );
    } else if (failed) notify('Images illisibles ou non acceptées : JPG, PNG, WebP, 10 Mo maximum.');
  } finally {
    importing = false;
    e.target.disabled = false;
    e.target.value = '';
    $('startMission').disabled = false;
  }
};
$('clearPhotos').onclick = () => {
  if (flightBusy()) {
    notify('Réinitialisez la mission avant de vider la parcelle.');
    return;
  }
  terrainPhotos.forEach((p) => URL.revokeObjectURL(p.url));
  terrainPhotos = [];
  selectedPhoto = 0;
  placingPhoto = null;
  canvas.style.cursor = '';
  $('resetMission').onclick();
  photoMode();
};
$('movePhoto').onclick = () => {
  if (flightBusy()) {
    notify('Réinitialisez la mission avant de déplacer une photo.');
    return;
  }
  placingPhoto = terrainPhotos[selectedPhoto].id;
  canvas.scrollIntoView({ block: 'nearest' });
  canvas.style.cursor = 'crosshair';
  $('legendHelp').textContent = 'Cliquez sur la parcelle pour placer la photo';
  notify('Cliquez sur un emplacement de la parcelle pour déplacer cette photo.');
};
let cameraDrag = null;
canvas.addEventListener('pointerdown', (e) => {
  if (placingPhoto !== null || e.button !== 0) return;
  cameraDrag = {
    id: e.pointerId,
    x: e.clientX,
    y: e.clientY,
    lastX: e.clientX,
    lastY: e.clientY,
    moved: false,
  };
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', (e) => {
  if (!cameraDrag || cameraDrag.id !== e.pointerId) return;
  const dx = e.clientX - cameraDrag.lastX,
    dy = e.clientY - cameraDrag.lastY;
  if (Math.hypot(e.clientX - cameraDrag.x, e.clientY - cameraDrag.y) > 5) cameraDrag.moved = true;
  if (cameraDrag.moved) {
    angle += dx * 0.008;
    tilt = Math.max(0.27, Math.min(0.62, tilt + dy * 0.0015));
    buildTerrain();
    updatePositions();
  }
  cameraDrag.lastX = e.clientX;
  cameraDrag.lastY = e.clientY;
});
canvas.addEventListener('pointerup', (e) => {
  if (cameraDrag && cameraDrag.id === e.pointerId) {
    if (cameraDrag.moved) {
      canvas.dataset.cameraDragged = '1';
      setTimeout(() => delete canvas.dataset.cameraDragged, 0);
    }
    cameraDrag = null;
  }
});
canvas.addEventListener(
  'wheel',
  (e) => {
    e.preventDefault();
    magnify(e.deltaY > 0 ? 0.94 : 1.06);
  },
  { passive: false },
);
canvas.addEventListener('click', (e) => {
  if (canvas.dataset.cameraDragged) return;
  if (placingPhoto === null) return;
  const point = field.ground(e);
  if (!point) return;
  const { x, z } = point;
  if (Math.abs(x) > 5.4 || Math.abs(z) > 5.4) {
    notify('Choisissez un point à l’intérieur de la parcelle.');
    return;
  }
  const p = terrainPhotos.find((p) => p.id === placingPhoto);
  if (p) {
    p.x = x;
    p.z = z;
    p.captured = false;
  }
  placingPhoto = null;
  canvas.style.cursor = '';
  $('resetMission').onclick();
  updatePositions();
  $('legendHelp').textContent = 'Cliquer sur une photo pour l’examiner';
  notify('Photo déplacée · le parcours du drone est recalculé.');
});
canvas.addEventListener('pointercancel', () => (cameraDrag = null));
new ResizeObserver(resize).observe(canvas.parentElement);
resize();
rebuildPhotoPins();
requestAnimationFrame(render);
