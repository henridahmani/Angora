'use strict';

/* ------------------------------------------------------------------ outils */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const state = {
  meta: null,
  providers: [],
  settings: {},
  notifications: [],
  unread: 0,
  projects: [],
  view: 'catalog',
  category: 'all',
  search: '',
  chat: { providerId: null, messages: [], images: [], busy: false },
  council: { selected: new Set(), running: false, initialized: false },
  lastNotificationId: null,
  loupe: false,
};

const CATEGORY_ICON = { text: 'i-chat', image: 'i-image', video: 'i-video', audio: 'i-audio', code: 'i-code' };
const CATEGORY_LABEL = { text: 'Texte', image: 'Image', video: 'Vidéo', audio: 'Audio', code: 'Code' };

function esc(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  let data = {};
  try {
    data = await response.json();
  } catch {
    /* réponse vide ou non JSON */
  }
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : `Erreur ${response.status}`;
    throw new Error(detail);
  }
  return data;
}

function toast(message, kind = '') {
  const box = document.createElement('div');
  box.className = `toast ${kind}`.trim();
  box.textContent = message;
  $('#toasts').append(box);
  setTimeout(() => box.remove(), 6000);
}

function relTime(iso) {
  if (!iso) return '';
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return '';
  const diff = Math.max(0, Date.now() - then) / 1000;
  if (diff < 60) return "à l'instant";
  if (diff < 3600) return `il y a ${Math.round(diff / 60)} min`;
  if (diff < 86400) return `il y a ${Math.round(diff / 3600)} h`;
  return `il y a ${Math.round(diff / 86400)} j`;
}

const providerById = (id) => state.providers.find((p) => p.id === id);
function monogram(name) {
  const words = String(name || '')
    .replace(/\(.*?\)/g, ' ')
    .split(/[\s/·-]+/)
    .filter(Boolean);
  const letters = words.slice(0, 2).map((word) => word[0]);
  return (letters.join('') || '?').toUpperCase();
}

const providerBadge = (provider) => monogram(provider?.name);

/* ------------------------------------------------------------- préférences */

function stored(key, fallback) {
  try {
    const value = localStorage.getItem(key);
    return value === null ? fallback : value;
  } catch {
    return fallback;
  }
}

function store(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* navigation privée : on continue sans persistance */
  }
}

function applyTheme() {
  const choice = stored('agora.theme', 'auto');
  const resolved =
    choice === 'auto'
      ? window.matchMedia('(prefers-color-scheme: light)').matches
        ? 'light'
        : 'dark'
      : choice;
  document.documentElement.dataset.theme = resolved;
  const button = $('#theme-btn');
  const use = button.querySelector('use');
  if (use) use.setAttribute('href', `icons.svg#${resolved === 'light' ? 'i-sun' : 'i-moon'}`);
  button.title = resolved === 'light' ? 'Passer en mode sombre' : 'Passer en mode clair';
  button.setAttribute('aria-pressed', String(resolved === 'light'));
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', resolved === 'light' ? '#f6f5fb' : '#0a0b11');
}

function applyZoom() {
  const zoom = Math.min(1.7, Math.max(0.85, Number(stored('agora.zoom', '1')) || 1));
  document.documentElement.style.fontSize = `${(16 * zoom).toFixed(2)}px`;
  const output = $('#zoom-value');
  if (output) output.textContent = `${Math.round(zoom * 100)} %`;
}

function setZoom(delta) {
  const current = Number(stored('agora.zoom', '1')) || 1;
  const next = Math.min(1.7, Math.max(0.85, Math.round((current + delta) * 100) / 100));
  store('agora.zoom', String(next));
  applyZoom();
}

/* ------------------------------------------------------------------ loupe */

let loupeStage = null;
let loupeFrame = 0;

function buildLoupeStage() {
  if (!state.loupe) return;
  const lens = $('#loupe');
  const stage = document.createElement('div');
  stage.className = 'loupe-stage';
  const clone = document.body.cloneNode(true);
  clone.removeAttribute('id');
  clone.setAttribute('aria-hidden', 'true');
  clone.querySelectorAll('script, #loupe, .modal, .panel, .toasts').forEach((node) => node.remove());
  clone.querySelectorAll('[id]').forEach((node) => node.removeAttribute('id'));
  clone.style.width = `${document.documentElement.clientWidth}px`;
  stage.appendChild(clone);
  lens.replaceChildren(stage);
  loupeStage = stage;
}

function setLoupe(on) {
  state.loupe = on;
  store('agora.loupe', on ? '1' : '0');
  const lens = $('#loupe');
  lens.hidden = !on;
  $('#loupe-btn').setAttribute('aria-pressed', String(on));
  document.body.classList.toggle('loupe-on', on);
  if (on) {
    buildLoupeStage();
    toast('Mode loupe activé : passe la souris sur le texte.', 'ok');
  } else {
    lens.replaceChildren();
    loupeStage = null;
  }
}

function trackLoupe(event) {
  if (!state.loupe) return;
  if (loupeFrame) return;
  const { clientX, clientY } = event;
  loupeFrame = requestAnimationFrame(() => {
    loupeFrame = 0;
    const lens = $('#loupe');
    const radius = lens.offsetWidth / 2 || 128;
    const scale = 2;
    lens.style.left = `${clientX - radius}px`;
    lens.style.top = `${clientY - radius}px`;
    lens.style.transform = 'none';
    if (loupeStage) {
      const x = (clientX + window.scrollX) * scale;
      const y = (clientY + window.scrollY) * scale;
      loupeStage.style.transform = `translate(${radius - x}px, ${radius - y}px) scale(${scale})`;
    }
  });
}

/* ---------------------------------------------------------------- navigation */

const NAV_ITEMS = [
  { id: 'catalog', icon: 'i-grid', label: 'Catalogue' },
  { id: 'council', icon: 'i-council', label: 'Conseil' },
  { id: 'projects', icon: 'i-folder', label: 'Projets' },
  { id: 'news', icon: 'i-radar', label: 'Nouveautés' },
  { id: 'settings', icon: 'i-sliders', label: 'Réglages' },
];

const icon = (name, extra = '') => `<svg class="ico ${extra}"><use href="icons.svg#${name}"></use></svg>`;

function renderNav() {
  const counts = {
    catalog: state.providers.length,
    projects: state.projects.length,
  };
  $('#nav-main').innerHTML = NAV_ITEMS.map(
    (item) => `
    <button class="nav-item ${state.view === item.id ? 'active' : ''}" data-nav="${item.id}">
      ${icon(item.icon)}
      <span>${item.label}</span>
      ${counts[item.id] ? `<span class="nav-count">${counts[item.id]}</span>` : ''}
    </button>`,
  ).join('');

  const chips = [{ id: 'all', label: 'Tout' }];
  (state.meta?.categories || []).forEach((category) => chips.push(category));
  chips.push({ id: 'local', label: 'Local (hors ligne)' });
  if (state.providers.some((p) => p.custom)) chips.push({ id: 'custom', label: 'Mes IA ajoutées' });

  $('#nav-categories').innerHTML = chips
    .map(
      (chip) => `
      <button class="chip ${state.category === chip.id ? 'active' : ''}" data-category="${chip.id}">
        ${esc(chip.label)}
      </button>`,
    )
    .join('');
}

function go(view, arg = '') {
  const target = view === 'chat' && arg ? `chat/${arg}` : view;
  if (location.hash.replace('#', '') === target) {
    applyRoute();
  } else {
    location.hash = target;
  }
}

function applyRoute() {
  const raw = location.hash.replace(/^#/, '');
  const [view, arg] = raw.split('/');
  const known = NAV_ITEMS.map((item) => item.id).concat('chat');
  state.view = known.includes(view) ? view : 'catalog';
  if (state.view === 'chat' && !arg && !state.chat.providerId) state.view = 'catalog';

  $$('.view').forEach((node) => {
    node.hidden = node.id !== `view-${state.view}`;
  });
  renderNav();

  if (state.view === 'chat') {
    openProvider(arg || state.chat.providerId, { navigate: false });
  } else if (state.view === 'catalog') {
    renderCatalog();
  } else if (state.view === 'council') {
    renderCouncil();
  } else if (state.view === 'projects') {
    renderProjects();
  } else if (state.view === 'news') {
    renderNews();
  } else if (state.view === 'settings') {
    renderSettings();
  }

  $('#sidebar').classList.remove('open');
  $('#menu-btn').setAttribute('aria-expanded', 'false');
  if (state.loupe) buildLoupeStage();
  window.scrollTo(0, 0);
}

/* ---------------------------------------------------------------- catalogue */

function providerStatus(provider) {
  if (provider.capability === 'link') return { cls: 'link', label: 'Site officiel' };
  if (provider.has_key) return { cls: 'ok', label: 'Connecté' };
  if (provider.auth !== 'required') {
    return { cls: 'ok', label: provider.offline ? 'Prêt, chez toi' : 'Prêt' };
  }
  return { cls: 'warn', label: 'Clé requise' };
}

function matchesFilters(provider) {
  if (state.category === 'local' && !provider.offline) return false;
  if (state.category === 'custom' && !provider.custom) return false;
  if (!['all', 'local', 'custom'].includes(state.category) && provider.category !== state.category) {
    return false;
  }
  if (state.search) {
    const haystack = `${provider.name} ${provider.description} ${provider.model} ${provider.category}`
      .toLowerCase();
    if (!haystack.includes(state.search)) return false;
  }
  return true;
}

function renderCatalog() {
  const providers = state.providers.filter(matchesFilters);
  $('#catalog-title').textContent =
    state.category === 'all'
      ? 'Toutes les IA'
      : state.category === 'local'
        ? 'Les IA 100 % locales'
        : state.category === 'custom'
          ? 'Mes IA ajoutées'
          : CATEGORY_LABEL[state.category] || 'Catalogue';

  $('#catalog-sub').textContent = `${providers.length} outil${providers.length > 1 ? 's' : ''} disponible${providers.length > 1 ? 's' : ''} · clique sur une carte pour commencer.`;
  $('#catalog-empty').hidden = providers.length > 0;

  $('#provider-grid').innerHTML = providers
    .map((provider) => {
      const status = providerStatus(provider);
      const primary =
        provider.capability === 'chat'
          ? 'Discuter'
          : provider.capability === 'image'
            ? 'Créer une image'
            : 'Ouvrir le site';
      const secondary =
        provider.capability === 'link'
          ? ''
          : `<button class="btn ghost small" data-act="connect">${provider.has_key ? 'Réglages' : 'Connecter'}</button>`;
      return `
      <article class="card" data-provider="${esc(provider.id)}">
        <div class="card-top">
          <span class="avatar" data-cat="${esc(provider.category)}" aria-hidden="true">${providerBadge(provider)}</span>
          <div>
            <h3>${esc(provider.name)}</h3>
            <p class="cat">${esc(CATEGORY_LABEL[provider.category] || provider.category)}${provider.custom ? ' · ajoutée' : ''}</p>
          </div>
          <span class="status ${status.cls}">${status.label}</span>
        </div>
        <p class="desc">${esc(provider.description)}</p>
        <div class="card-actions">
          <button class="btn primary small" data-act="use">${primary}</button>
          ${secondary}
        </div>
      </article>`;
    })
    .join('');
}

function openProvider(providerId, { navigate = true } = {}) {
  const provider = providerById(providerId);
  if (!provider) {
    toast("Cette IA n'existe plus.", 'ko');
    return;
  }
  state.chat.providerId = providerId;
  state.chat.messages = loadHistory(providerId);
  state.chat.images = [];

  $('#chat-avatar').textContent = providerBadge(provider);
  $('#chat-avatar').dataset.cat = provider.category;
  $('#chat-name').textContent = provider.name;
  $('#chat-model').textContent = provider.capability === 'chat'
    ? `${provider.model || 'modèle libre'} · ${provider.offline ? 'local' : 'en ligne'}`
    : provider.capability === 'image'
      ? `Génération d'images · ${provider.model || ''}`
      : provider.website;
  $('#image-size').hidden = provider.capability !== 'image';
  $('#image-gallery').hidden = provider.capability !== 'image';
  $('#chat-log').hidden = provider.capability === 'image';
  $('#chat-input').placeholder =
    provider.capability === 'image'
      ? 'Décris l’image que tu veux… (Entrée pour lancer)'
      : 'Écris ton message… (Entrée pour envoyer, Maj+Entrée pour une ligne)';
  $('#send-btn').textContent = provider.capability === 'image' ? 'Générer' : 'Envoyer';
  $('#chat-hint').textContent =
    provider.capability === 'link'
      ? 'Cette IA s’ouvre sur son site officiel : aucun échange direct depuis Agora.'
      : provider.has_key || provider.auth !== 'required'
        ? provider.offline
          ? 'Fonctionne sans internet : tout reste sur ta machine.'
          : 'Ta clé reste stockée localement, jamais envoyée à Agora.'
        : 'Il manque une clé API : clique sur « Réglages » pour la coller.';

  renderChat();
  if (navigate) go('chat', providerId);
}

function renderChat() {
  const provider = providerById(state.chat.providerId);
  if (!provider) return;

  if (state.chat.messages.length === 0) {
    $('#chat-log').innerHTML = `
      <div class="empty">
        ${provider.capability === 'image'
          ? `Décris une scène et ${esc(provider.name)} la dessinera.`
          : `Dis bonjour à ${esc(provider.name)}.<br><span class="hint">Astuce : sélectionne plusieurs IA dans « Conseil » pour croiser les réponses.</span>`}
      </div>`;
  } else {
    $('#chat-log').innerHTML = state.chat.messages
      .map((message) => {
        const isUser = message.role === 'user';
        const isError = message.role === 'error';
        return `
        <div class="msg ${isUser ? 'user' : isError ? 'error' : 'assistant'}">
          ${isUser ? '' : `<span class="avatar" aria-hidden="true">${isError ? '!' : providerBadge(provider)}</span>`}
          <div class="msg-body">${esc(message.content)}</div>
        </div>`;
      })
      .join('');
  }
  if (state.chat.busy) {
    $('#chat-log').insertAdjacentHTML(
      'beforeend',
      `<div class="msg assistant"><span class="avatar" aria-hidden="true">${providerBadge(provider)}</span>
        <div class="msg-body"><span class="typing"><i></i><i></i><i></i></span></div></div>`,
    );
  }
  const log = $('#chat-log');
  log.scrollTop = log.scrollHeight;

  $('#image-gallery').innerHTML = state.chat.images
    .map(
      (image) => `
      <figure>
        <img src="${esc(image.url)}" alt="${esc(image.prompt)}" loading="lazy">
        <figcaption>${esc(image.prompt)}</figcaption>
      </figure>`,
    )
    .join('');
}

function loadHistory(providerId) {
  try {
    const saved = JSON.parse(stored(`agora.chat.${providerId}`, '[]'));
    return Array.isArray(saved) ? saved.slice(-40) : [];
  } catch {
    return [];
  }
}

function saveHistory() {
  if (!state.chat.providerId) return;
  const keep = state.chat.messages.filter((message) => message.role !== 'error').slice(-40);
  store(`agora.chat.${state.chat.providerId}`, JSON.stringify(keep));
}

function setBusy(busy) {
  state.chat.busy = busy;
  $('#send-btn').disabled = busy;
  $('#chat-input').disabled = busy;
  renderChat();
}

async function submitComposer() {
  const provider = providerById(state.chat.providerId);
  const input = $('#chat-input');
  const text = input.value.trim();
  if (!provider || !text || state.chat.busy) return;

  input.value = '';
  input.style.height = 'auto';

  if (provider.capability === 'image') {
    setBusy(true);
    try {
      const data = await api('/api/images', {
        method: 'POST',
        body: JSON.stringify({ provider_id: provider.id, prompt: text, size: $('#image-size').value }),
      });
      data.images.forEach((url) => state.chat.images.unshift({ url, prompt: text }));
      toast('Image générée.', 'ok');
    } catch (error) {
      toast(error.message, 'ko');
    } finally {
      setBusy(false);
    }
    return;
  }

  if (provider.capability === 'link') {
    window.open(provider.website, '_blank', 'noopener');
    return;
  }

  state.chat.messages.push({ role: 'user', content: text });
  setBusy(true);
  const started = performance.now();
  try {
    const data = await api('/api/chat', {
      method: 'POST',
      body: JSON.stringify({
        provider_id: provider.id,
        messages: state.chat.messages.map(({ role, content }) => ({ role, content })),
      }),
    });
    const seconds = ((performance.now() - started) / 1000).toFixed(1);
    state.chat.messages.push({ role: 'assistant', content: data.text, meta: seconds });
  } catch (error) {
    state.chat.messages.push({ role: 'error', content: error.message });
  } finally {
    setBusy(false);
    saveHistory();
  }
}

/* ------------------------------------------------------------------ conseil */

function chatProviders() {
  return state.providers.filter((p) => p.capability === 'chat');
}

function defaultCouncilSelection() {
  const ready = chatProviders().filter((p) => p.has_key || p.auth !== 'required');
  return new Set(ready.slice(0, 3).map((p) => p.id));
}

function renderCouncil() {
  $('#council-picker').innerHTML = chatProviders()
    .map((provider) => {
      const on = state.council.selected.has(provider.id);
      const missing = !provider.has_key && provider.auth === 'required';
      return `
      <button class="pick ${on ? 'on' : ''} ${missing ? 'missing' : ''}" data-pick="${esc(provider.id)}"
        title="${missing ? 'Clé API manquante — tu peux quand même l’ajouter au conseil' : 'Participant'}">
        <span class="dot"></span>${esc(provider.name)}
      </button>`;
    })
    .join('');

  const selected = [...state.council.selected].map(providerById).filter(Boolean);
  const previous = $('#synthesizer').value;
  $('#synthesizer').innerHTML =
    '<option value="">Automatique (première IA disponible)</option>' +
    selected
      .map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`)
      .join('');
  if (previous && selected.some((p) => p.id === previous)) $('#synthesizer').value = previous;
}

function togglePick(providerId) {
  if (state.council.selected.has(providerId)) state.council.selected.delete(providerId);
  else state.council.selected.add(providerId);
  renderCouncil();
}

function councilAnswerCard(answer) {
  return `
    <article class="card answer ${answer.error ? 'failed' : ''}">
      <h4><span class="badge" aria-hidden="true">${monogram(answer.name)}</span> ${esc(answer.name)}</h4>
      <div class="body">${esc(answer.error || answer.text)}</div>
      <p class="timing">${answer.error ? 'échec' : `${answer.elapsed} s`}</p>
    </article>`;
}

function renderCouncilProject(project) {
  const container = $('#council-results');
  const answers = project.answers || [];
  container.innerHTML = `
    <div class="answer-grid">${answers.map(councilAnswerCard).join('')}</div>
    <section class="synthesis">
      <h3>🧪 Synthèse <span class="tag">${esc(project.synthesis_provider || 'Agora')}</span></h3>
      <div class="body">${esc(project.synthesis)}</div>
      ${project.synthesis_error ? `<p class="warn">Synthèse IA impossible (${esc(project.synthesis_error)}) : voici une synthèse automatique.</p>` : ''}
      <p class="hint">Conseil terminé en ${project.duration ?? '?'} s · conservé dans tes projets.</p>
      <div class="actions">
        <a class="btn ghost small" href="/api/projects/${esc(project.id)}/export">${icon('i-download')} Exporter en Markdown</a>
        <button class="btn ghost small" data-act="view-project" data-project="${esc(project.id)}">${icon('i-folder')} Voir le projet</button>
        <button class="btn ghost small" data-act="new-council">${icon('i-refresh')} Nouveau conseil</button>
      </div>
    </section>`;
}

async function runCouncil() {
  if (state.council.running) return;
  const prompt = $('#council-prompt').value.trim();
  const ids = [...state.council.selected];
  if (!prompt) {
    toast('Écris d’abord une question.', 'ko');
    $('#council-prompt').focus();
    return;
  }
  if (ids.length === 0) {
    toast('Choisis au moins une IA.', 'ko');
    return;
  }
  state.council.running = true;
  const button = $('#council-run');
  button.disabled = true;
  button.textContent = 'Le conseil délibère…';
  $('#council-results').innerHTML = `
    <div class="scan-status"><span class="typing"><i></i><i></i><i></i></span>
      <strong>${ids.length} IA consultée${ids.length > 1 ? 's' : ''}…</strong>
      <span class="muted">Les réponses arrivent ensemble, puis la synthèse.</span></div>`;
  try {
    const payload = {
      prompt,
      provider_ids: ids,
      rounds: $('#rounds-2').checked ? 2 : 1,
    };
    const synthesizer = $('#synthesizer').value;
    if (synthesizer) payload.synthesizer_id = synthesizer;
    const data = await api('/api/council', { method: 'POST', body: JSON.stringify(payload) });
    renderCouncilProject(data.project);
    state.projects = (await api('/api/projects')).projects;
    renderNav();
    toast('Conseil terminé et archivé.', 'ok');
  } catch (error) {
    $('#council-results').innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    toast(error.message, 'ko');
  } finally {
    state.council.running = false;
    button.disabled = false;
    button.textContent = 'Lancer le conseil';
    if (state.loupe) buildLoupeStage();
  }
}

/* ------------------------------------------------------------------ projets */

function renderProjects() {
  $('#projects-empty').hidden = state.projects.length > 0;
  $('#projects-list').innerHTML = state.projects
    .map(
      (project) => `
      <article class="card project-card">
        <h3>${esc(project.title)}</h3>
        <p class="excerpt">${esc(project.prompt)}</p>
        <div class="tags">
          ${(project.participants || []).slice(0, 4).map((name) => `<span class="tag">${esc(name)}</span>`).join('')}
          <span class="tag">${relTime(project.created_at)}</span>
        </div>
        <div class="card-actions">
          <button class="btn primary small" data-act="view-project" data-project="${esc(project.id)}">Ouvrir</button>
          <a class="btn ghost small" href="/api/projects/${esc(project.id)}/export">${icon('i-download')} Markdown</a>
          <button class="btn ghost small danger" data-act="delete-project" data-project="${esc(project.id)}">Supprimer</button>
        </div>
      </article>`,
    )
    .join('');
}

async function openProject(projectId) {
  try {
    const { project } = await api(`/api/projects/${projectId}`);
    openModal(
      project.title || 'Conseil',
      `<div class="project-view">
        <p class="muted">${relTime(project.created_at)} · ${project.answers?.length || 0} IA · ${project.duration ?? '?'} s</p>
        <h4>Question</h4>
        <div class="prompt">${esc(project.prompt)}</div>
        <h4>Réponses</h4>
        ${(project.answers || [])
          .map(
            (answer) => `<div class="answer card"><h4>${esc(answer.name)}</h4>
              <div class="text">${esc(answer.error || answer.text)}</div></div>`,
          )
          .join('')}
        <h4>Synthèse · ${esc(project.synthesis_provider || 'Agora')}</h4>
        <div class="text">${esc(project.synthesis)}</div>
        <div class="modal-actions">
          <a class="btn primary small" href="/api/projects/${esc(project.id)}/export">${icon('i-download')} Exporter en Markdown</a>
        </div>
      </div>`,
    );
  } catch (error) {
    toast(error.message, 'ko');
  }
}

async function deleteProject(projectId) {
  if (!window.confirm('Supprimer ce projet ? Cette action est définitive.')) return;
  try {
    await api(`/api/projects/${projectId}`, { method: 'DELETE' });
    state.projects = (await api('/api/projects')).projects;
    renderProjects();
    renderNav();
    toast('Projet supprimé.', 'ok');
  } catch (error) {
    toast(error.message, 'ko');
  }
}

/* ---------------------------------------------------------------- nouveautés */

function renderNews() {
  const scan = state.lastScan;
  const settings = state.settings;
  const items = scan?.items || [];
  const when = scan?.finished_at ? relTime(scan.finished_at) : 'jamais';
  const auto = settings.scan_enabled
    ? `toutes les ${settings.scan_hours} h`
    : 'désactivée';

  $('#news-body').innerHTML = `
    <div class="scan-status">
      <strong>Dernière veille : ${esc(when)}</strong>
      <span class="muted">Automatique : ${esc(auto)}</span>
      ${scan ? `<span class="muted">· ${scan.found ?? 0} résultats, ${scan.new_count ?? 0} nouveauté(s)</span>` : ''}
      <div style="margin-left:auto;display:flex;gap:.4rem;flex-wrap:wrap">
        <button class="btn ghost small" data-act="scan-settings">${icon('i-sliders')} Réglages de la veille</button>
      </div>
    </div>
    ${
      scan?.errors?.length
        ? `<div class="callout">Certaines sources n’ont pas répondu : ${esc(scan.errors.join(' · '))}. Les résultats partiels restent valables.</div>`
        : ''
    }
    <div class="news-grid" id="news-grid">
      ${
        items.length
          ? items
              .map(
                (item) => `
          <a class="news-item" href="${esc(item.url)}" target="_blank" rel="noopener">
            <span class="avatar" data-cat="${esc(item.category)}" aria-hidden="true">${icon(CATEGORY_ICON[item.category] || 'i-radar')}</span>
            <div>
              <span class="src">${esc(item.source)} · ${esc(CATEGORY_LABEL[item.category] || item.category)}</span>
              <strong>${esc(item.title)}</strong>
              <p>${esc(item.description)}</p>
            </div>
            <span class="when">${esc(item.meta || '')}</span>
          </a>`,
              )
              .join('')
          : `<div class="empty">Aucune nouveauté pour l’instant.<br>
              Lance un scan : Agora interroge GitHub et Hugging Face, puis te notifie à chaque découverte.</div>`
      }
    </div>`;
  if (state.loupe) buildLoupeStage();
}

async function scanNow() {
  const button = $('#scan-btn');
  button.disabled = true;
  button.textContent = 'Scan en cours…';
  toast('Recherche des nouvelles IA open source…');
  try {
    const data = await api('/api/updates/scan', { method: 'POST' });
    state.lastScan = data.scan;
    renderNews();
    await refreshNotifications({ announce: false });
    const count = data.scan.new_count;
    toast(count > 0 ? `${count} nouveauté(s) trouvée(s).` : 'Aucun nouveau projet depuis le dernier scan.', 'ok');
  } catch (error) {
    toast(error.message, 'ko');
  } finally {
    button.disabled = false;
    button.textContent = 'Scanner maintenant';
    if (state.loupe) buildLoupeStage();
  }
}

/* ------------------------------------------------------------------ réglages */

function renderSettings() {
  const zoom = Math.round((Number(stored('agora.zoom', '1')) || 1) * 100);
  const theme = stored('agora.theme', 'auto');
  const settings = state.settings;
  $('#settings-body').innerHTML = `
    <div class="setting-row">
      <div><h3>Thème</h3><p>Clair, sombre, ou selon ton système.</p></div>
      <div class="control">
        <select id="setting-theme">
          <option value="auto" ${theme === 'auto' ? 'selected' : ''}>Automatique</option>
          <option value="light" ${theme === 'light' ? 'selected' : ''}>Clair</option>
          <option value="dark" ${theme === 'dark' ? 'selected' : ''}>Sombre</option>
        </select>
      </div>
    </div>
    <div class="setting-row">
      <div><h3>Taille du texte</h3><p>Agrandis toute l’interface, pas seulement les messages.</p></div>
      <div class="control">
        <input type="range" id="setting-zoom" min="85" max="170" step="5" value="${zoom}">
        <span id="zoom-value">${zoom} %</span>
      </div>
    </div>
    <div class="setting-row">
      <div><h3>Mode loupe</h3><p>Une lentille grossissante suit la souris (Ctrl+L).</p></div>
      <div class="control">
        <label class="switch"><input type="checkbox" id="setting-loupe" ${state.loupe ? 'checked' : ''}><span></span></label>
      </div>
    </div>
    <div class="setting-row">
      <div><h3>Veille automatique</h3><p>Agora cherche les nouvelles IA open source en tâche de fond.</p></div>
      <div class="control">
        <label class="switch"><input type="checkbox" id="setting-scan" ${settings.scan_enabled ? 'checked' : ''}><span></span></label>
        <select id="setting-hours">
          ${[6, 12, 24, 48, 72]
            .map((hours) => `<option value="${hours}" ${Number(settings.scan_hours) === hours ? 'selected' : ''}>${hours} h</option>`)
            .join('')}
        </select>
      </div>
    </div>
    <div class="setting-row">
      <div><h3>Notifications</h3><p>${state.unread} non lue(s) · ${state.notifications.length} au total.</p></div>
      <div class="control">
        <button class="btn ghost small" data-act="notif-read-all">Tout marquer lu</button>
        <button class="btn ghost small danger" data-act="notif-clear">Effacer</button>
      </div>
    </div>
    <div class="setting-row">
      <div><h3>Historique local des conversations</h3><p>Efface les discussions gardées dans ce navigateur.</p></div>
      <div class="control"><button class="btn ghost small" data-act="clear-history">Effacer l’historique</button></div>
    </div>
    <div class="setting-row">
      <div><h3>Données & clés</h3><p>${esc(state.meta?.data_dir || '')}</p></div>
      <div class="control"><span class="tag">mode 600</span></div>
    </div>
    <div class="setting-row">
      <div class="about-brand">
        <img class="about-logo" src="icon.svg" alt="" width="44" height="44">
        <div><h3>À propos</h3><p>Agora ${esc(state.meta?.version || '')} · open source MIT · aucune télémétrie.</p></div>
      </div>
      <div class="control"><a class="btn ghost small" href="https://github.com/henridahmani/Angora" target="_blank" rel="noopener">Code source</a></div>
    </div>`;

  $('#setting-theme').addEventListener('change', (event) => {
    store('agora.theme', event.target.value);
    applyTheme();
  });
  $('#setting-zoom').addEventListener('input', (event) => {
    store('agora.zoom', String(Number(event.target.value) / 100));
    applyZoom();
  });
  $('#setting-loupe').addEventListener('change', (event) => setLoupe(event.target.checked));
  $('#setting-scan').addEventListener('change', () => saveScanSettings());
  $('#setting-hours').addEventListener('change', () => saveScanSettings());
  if (state.loupe) buildLoupeStage();
}

async function saveScanSettings() {
  const patch = {
    scan_enabled: $('#setting-scan').checked,
    scan_hours: Number($('#setting-hours').value),
  };
  try {
    const data = await api('/api/settings', { method: 'PUT', body: JSON.stringify(patch) });
    state.settings = data.settings;
    toast('Veille mise à jour.', 'ok');
  } catch (error) {
    toast(error.message, 'ko');
  }
}

/* -------------------------------------------------------------- notifications */

function renderNotifications() {
  const badge = $('#bell-count');
  badge.hidden = state.unread === 0;
  badge.textContent = state.unread > 99 ? '99+' : String(state.unread);

  $('#notif-list').innerHTML = state.notifications.length
    ? state.notifications
        .map(
          (notification) => `
        <button class="notif ${notification.read ? '' : 'unread'}" data-notif="${esc(notification.id)}"
          data-url="${esc(notification.url || '')}">
          <strong>${esc(notification.title)}</strong>
          <p>${esc(notification.body || '')}</p>
          <span class="when">${relTime(notification.created_at)}</span>
        </button>`,
        )
        .join('')
    : '<p class="empty">Aucune notification. La veille t’écrira ici dès qu’elle trouve quelque chose.</p>';
}

async function refreshNotifications({ announce = true } = {}) {
  try {
    const data = await api('/api/notifications?limit=40');
    const newest = data.notifications[0];
    if (announce && newest && state.lastNotificationId && newest.id !== state.lastNotificationId) {
      if (!newest.read) toast(newest.title, 'ok');
    }
    state.notifications = data.notifications;
    state.unread = data.unread;
    if (newest) state.lastNotificationId = newest.id;
    renderNotifications();
  } catch {
    /* serveur momentanément indisponible */
  }
}

async function openNotification(notificationId, url) {
  try {
    await api(`/api/notifications/${notificationId}/read`, { method: 'POST' });
    await refreshNotifications({ announce: false });
  } catch {
    /* ignore */
  }
  if (url) window.open(url, '_blank', 'noopener');
}

/* -------------------------------------------------------------------- modal */

function openModal(title, html) {
  $('#modal-title').textContent = title;
  $('#modal-body').innerHTML = html;
  $('#modal').hidden = false;
  document.body.style.overflow = 'hidden';
  const focusable = $('#modal-body input, #modal-body textarea, #modal-body select, #modal-body button');
  focusable?.focus();
}

function closeModal() {
  $('#modal').hidden = true;
  $('#modal-body').innerHTML = '';
  document.body.style.overflow = '';
}

function connectModal(providerId) {
  const provider = providerById(providerId);
  if (!provider) return;
  const needsKey = provider.auth !== 'none';
  openModal(
    `Connecter ${provider.name}`,
    `
    <p class="callout">
      Ta clé est enregistrée dans <strong>${esc(state.meta?.data_dir || 'ton dossier local')}</strong>,
      avec des droits restreints. Elle n’est jamais envoyée à Agora : uniquement au service choisi.
    </p>
    ${provider.description ? `<p class="muted" style="margin-bottom:.9rem">${esc(provider.description)}</p>` : ''}
    <form id="connect-form">
      ${provider.needs_base_url || provider.custom
        ? `<div class="field"><label for="f-url">URL de l’API</label>
             <input id="f-url" type="url" value="${esc(provider.base_url)}" placeholder="https://…/v1" required>
             <p class="help">Serveur compatible OpenAI : l’URL se termine souvent par /v1.</p></div>`
        : ''}
      <div class="field"><label for="f-model">Modèle</label>
        <input id="f-model" value="${esc(provider.model)}" placeholder="gpt-4o-mini, llama3.2…">
        <p class="help">Change-le librement selon ce que ton compte autorise.</p></div>
      ${
        needsKey
          ? `<div class="field"><label for="f-key">Clé API</label>
               <input id="f-key" type="password" autocomplete="off"
                 placeholder="${provider.has_key ? `clé enregistrée (${esc(provider.key_hint)}) — laisse vide pour garder` : 'colle ta clé ici'}">
               <p class="help">${provider.key_source === 'env' ? 'Une variable d’environnement est déjà utilisée en priorité.' : 'Stockée hors de portée du navigateur.'}</p></div>`
          : `<p class="callout">Ce moteur tourne sur ta machine : aucune clé nécessaire.</p>`
      }
      <div class="modal-actions">
        <button class="btn primary" type="submit">Enregistrer</button>
        <button class="btn ghost" type="button" id="connect-test">Tester</button>
        ${provider.signup_url ? `<a class="btn ghost" href="${esc(provider.signup_url)}" target="_blank" rel="noopener">Obtenir une clé</a>` : ''}
        <span class="spacer"></span>
        ${provider.custom ? `<button class="btn ghost danger" type="button" id="connect-delete">Supprimer</button>` : ''}
      </div>
    </form>
    <p class="test-result" id="test-result"></p>`,
  );

  const form = $('#connect-form');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const save = form.querySelector('button[type="submit"]');
    save.disabled = true;
    try {
      const payload = { id: provider.id, model: $('#f-model').value.trim() };
      const urlField = $('#f-url');
      if (urlField) payload.base_url = urlField.value.trim();
      await api('/api/providers', { method: 'POST', body: JSON.stringify(payload) });
      const keyField = $('#f-key');
      if (keyField && keyField.value.trim()) {
        await api(`/api/providers/${provider.id}/key`, {
          method: 'PUT',
          body: JSON.stringify({ api_key: keyField.value.trim() }),
        });
      }
      await refreshProviders();
      closeModal();
      toast(`${provider.name} est prêt.`, 'ok');
      if (state.view === 'chat') openProvider(provider.id, { navigate: false });
    } catch (error) {
      toast(error.message, 'ko');
    } finally {
      save.disabled = false;
    }
  });

  $('#connect-test').addEventListener('click', async () => {
    const output = $('#test-result');
    output.className = 'test-result';
    output.textContent = 'Test en cours…';
    try {
      const keyField = $('#f-key');
      if (keyField && keyField.value.trim()) {
        await api(`/api/providers/${provider.id}/key`, {
          method: 'PUT',
          body: JSON.stringify({ api_key: keyField.value.trim() }),
        });
      }
      const data = await api(`/api/providers/${provider.id}/test`, { method: 'POST' });
      output.className = 'test-result ok';
      output.textContent = `✅ ${data.message}`;
      await refreshProviders();
    } catch (error) {
      output.className = 'test-result ko';
      output.textContent = `❌ ${error.message}`;
    }
  });

  const deleteButton = $('#connect-delete');
  if (deleteButton) {
    deleteButton.addEventListener('click', async () => {
      if (!window.confirm(`Supprimer ${provider.name} d’Agora ?`)) return;
      try {
        await api(`/api/providers/${provider.id}`, { method: 'DELETE' });
        await refreshProviders();
        closeModal();
        toast('Fournisseur supprimé.', 'ok');
      } catch (error) {
        toast(error.message, 'ko');
      }
    });
  }
}

function addProviderModal() {
  openModal(
    'Ajouter une IA',
    `
    <p class="callout">Fonctionne avec tout service « compatible OpenAI » : ton propre serveur,
    un relais d’entreprise, un modèle hébergé…</p>
    <form id="add-form">
      <div class="field"><label for="a-name">Nom affiché</label>
        <input id="a-name" required placeholder="Mon IA maison"></div>
      <div class="field"><label for="a-url">URL de l’API</label>
        <input id="a-url" type="url" required placeholder="http://localhost:8000/v1"></div>
      <div class="field"><label for="a-model">Modèle</label>
        <input id="a-model" placeholder="mon-modele"></div>
      <div class="field"><label for="a-category">Thème</label>
        <select id="a-category">
          ${(state.meta?.categories || []).map((c) => `<option value="${c.id}">${esc(c.label)}</option>`).join('')}
        </select></div>
      <div class="field"><label for="a-capability">Type</label>
        <select id="a-capability">
          <option value="chat">Conversation texte</option>
          <option value="image">Génération d’images</option>
        </select></div>
      <div class="field"><label for="a-protocol">Protocole</label>
        <select id="a-protocol">
          <option value="openai">OpenAI compatible (/chat/completions)</option>
          <option value="ollama">Ollama (/api/chat)</option>
          <option value="anthropic">Anthropic</option>
          <option value="gemini">Google Gemini</option>
          <option value="openai_images">OpenAI images</option>
          <option value="a1111">Stable Diffusion WebUI</option>
          <option value="pollinations">Pollinations</option>
        </select></div>
      <div class="field"><label for="a-key">Clé API (optionnelle)</label>
        <input id="a-key" type="password" autocomplete="off" placeholder="laisse vide si pas de clé"></div>
      <div class="modal-actions">
        <button class="btn primary" type="submit">Ajouter</button>
        <button class="btn ghost" type="button" data-close>Annuler</button>
      </div>
    </form>`,
  );

  $('#add-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const name = $('#a-name').value.trim();
    const id = name
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 40);
    try {
      const payload = {
        id,
        name,
        base_url: $('#a-url').value.trim(),
        model: $('#a-model').value.trim() || 'local-model',
        category: $('#a-category').value,
        capability: $('#a-capability').value,
        protocol: $('#a-protocol').value,
      };
      await api('/api/providers', { method: 'POST', body: JSON.stringify(payload) });
      const key = $('#a-key').value.trim();
      if (key) {
        await api(`/api/providers/${id}/key`, { method: 'PUT', body: JSON.stringify({ api_key: key }) });
      }
      await refreshProviders();
      closeModal();
      toast(`${name} ajoutée au catalogue.`, 'ok');
    } catch (error) {
      toast(error.message, 'ko');
    }
  });
}

/* -------------------------------------------------------------------- données */

async function refreshProviders() {
  const data = await api('/api/providers');
  state.providers = data.providers;
  renderNav();
  if (state.view === 'catalog') renderCatalog();
  if (state.view === 'council') renderCouncil();
}

async function refreshAll() {
  const [meta, providers, settings, notifications, projects, updates] = await Promise.all([
    api('/api/meta'),
    api('/api/providers'),
    api('/api/settings'),
    api('/api/notifications?limit=40'),
    api('/api/projects'),
    api('/api/updates'),
  ]);
  state.meta = meta;
  state.providers = providers.providers;
  state.settings = settings.settings;
  state.notifications = notifications.notifications;
  state.unread = notifications.unread;
  state.lastNotificationId = notifications.notifications[0]?.id || null;
  state.projects = projects.projects;
  state.lastScan = updates.last_scan;
  $('#data-dir').textContent = meta.data_dir;
  if (!state.council.initialized) {
    state.council.selected = defaultCouncilSelection();
    state.council.initialized = true;
  }
  renderNotifications();
}

async function poll() {
  try {
    await refreshNotifications({ announce: true });
  } catch {
    /* hors ligne : on réessaiera */
  }
}

/* -------------------------------------------------------------------- events */

function bindEvents() {
  document.addEventListener('click', async (event) => {
    const nav = event.target.closest('[data-nav]');
    if (nav) {
      event.preventDefault();
      go(nav.dataset.nav);
      return;
    }
    const category = event.target.closest('[data-category]');
    if (category) {
      state.category = category.dataset.category;
      renderNav();
      if (state.view !== 'catalog') go('catalog');
      else renderCatalog();
      return;
    }
    const card = event.target.closest('[data-provider]');
    if (card) {
      const action = event.target.closest('[data-act]')?.dataset.act || 'use';
      const providerId = card.dataset.provider;
      if (action === 'connect') connectModal(providerId);
      else {
        const provider = providerById(providerId);
        if (provider?.capability === 'link') window.open(provider.website, '_blank', 'noopener');
        else openProvider(providerId);
      }
      return;
    }
    const pick = event.target.closest('[data-pick]');
    if (pick) {
      togglePick(pick.dataset.pick);
      return;
    }
    const action = event.target.closest('[data-act]');
    if (action) {
      const act = action.dataset.act;
      if (act === 'view-project') openProject(action.dataset.project);
      else if (act === 'delete-project') deleteProject(action.dataset.project);
      else if (act === 'notif-read-all') {
        await api('/api/notifications/read-all', { method: 'POST' }).catch(() => {});
        await refreshNotifications({ announce: false });
        renderSettings();
      } else if (act === 'notif-clear') {
        await api('/api/notifications', { method: 'DELETE' }).catch(() => {});
        await refreshNotifications({ announce: false });
        renderSettings();
      } else if (act === 'clear-history') {
        Object.keys(localStorage)
          .filter((key) => key.startsWith('agora.chat.'))
          .forEach((key) => localStorage.removeItem(key));
        state.chat.messages = [];
        toast('Historique local effacé.', 'ok');
      } else if (act === 'scan-settings') {
        go('settings');
      } else if (act === 'new-council') {
        go('council');
      }
      return;
    }
    const notif = event.target.closest('[data-notif]');
    if (notif) {
      await openNotification(notif.dataset.notif, notif.dataset.url);
      return;
    }
    if (event.target.closest('[data-close]')) closeModal();
  });

  $('#theme-btn').addEventListener('click', () => {
    const current = document.documentElement.dataset.theme;
    store('agora.theme', current === 'light' ? 'dark' : 'light');
    applyTheme();
    if (state.view === 'settings') renderSettings();
  });
  $('#loupe-btn').addEventListener('click', () => setLoupe(!state.loupe));
  $('#zoom-in').addEventListener('click', () => setZoom(0.05));
  $('#zoom-out').addEventListener('click', () => setZoom(-0.05));
  $('#menu-btn').addEventListener('click', () => {
    const sidebar = $('#sidebar');
    sidebar.classList.toggle('open');
    $('#menu-btn').setAttribute('aria-expanded', String(sidebar.classList.contains('open')));
  });

  $('#search').addEventListener('input', (event) => {
    state.search = event.target.value.trim().toLowerCase();
    if (state.view !== 'catalog') go('catalog');
    else renderCatalog();
  });

  $('#bell-btn').addEventListener('click', () => {
    const panel = $('#notif-panel');
    panel.hidden = !panel.hidden;
    $('#bell-btn').setAttribute('aria-expanded', String(!panel.hidden));
    if (!panel.hidden) refreshNotifications({ announce: false });
  });
  $('#notif-close').addEventListener('click', () => {
    $('#notif-panel').hidden = true;
    $('#bell-btn').setAttribute('aria-expanded', 'false');
  });
  $('#notif-read-all').addEventListener('click', async () => {
    await api('/api/notifications/read-all', { method: 'POST' }).catch(() => {});
    await refreshNotifications({ announce: false });
  });

  $('#add-provider').addEventListener('click', addProviderModal);
  $('#hero-council').addEventListener('click', () => go('council'));
  $('#hero-scan').addEventListener('click', () => {
    go('news');
    scanNow();
  });
  $('#scan-btn').addEventListener('click', scanNow);
  $('#projects-refresh').addEventListener('click', async () => {
    state.projects = (await api('/api/projects')).projects;
    renderProjects();
    renderNav();
  });

  $('#council-run').addEventListener('click', runCouncil);
  $('#pick-all').addEventListener('click', () => {
    state.council.selected = new Set(chatProviders().map((p) => p.id));
    renderCouncil();
  });
  $('#pick-none').addEventListener('click', () => {
    state.council.selected = new Set();
    renderCouncil();
  });

  $('#chat-back').addEventListener('click', () => go('catalog'));
  $('#chat-connect').addEventListener('click', () => connectModal(state.chat.providerId));
  $('#chat-clear').addEventListener('click', () => {
    state.chat.messages = [];
    state.chat.images = [];
    saveHistory();
    renderChat();
  });
  $('#composer').addEventListener('submit', (event) => {
    event.preventDefault();
    submitComposer();
  });
  $('#chat-input').addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submitComposer();
    }
  });
  $('#chat-input').addEventListener('input', (event) => {
    const field = event.target;
    field.style.height = 'auto';
    field.style.height = `${Math.min(field.scrollHeight, 190)}px`;
  });

  document.addEventListener('mousemove', trackLoupe, { passive: true });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      if (!$('#modal').hidden) closeModal();
      if (state.loupe) setLoupe(false);
      $('#notif-panel').hidden = true;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'l') {
      event.preventDefault();
      setLoupe(!state.loupe);
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      $('#search').focus();
    }
  });

  window.addEventListener('hashchange', applyRoute);
  window.addEventListener('resize', () => {
    if (state.loupe) buildLoupeStage();
  });
  window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => {
    if (stored('agora.theme', 'auto') === 'auto') applyTheme();
  });
  window.addEventListener('online', () => {
    $('#offline-banner').hidden = true;
    toast('De retour en ligne.', 'ok');
  });
  window.addEventListener('offline', () => {
    $('#offline-banner').hidden = false;
  });
}

/* ---------------------------------------------------------------------- boot */

async function boot() {
  applyTheme();
  applyZoom();
  state.loupe = stored('agora.loupe', '0') === '1';
  if (state.loupe) {
    $('#loupe').hidden = false;
    $('#loupe-btn').setAttribute('aria-pressed', 'true');
    buildLoupeStage();
  }
  $('#offline-banner').hidden = navigator.onLine;
  bindEvents();

  try {
    await refreshAll();
  } catch (error) {
    toast(`Agora ne joint pas son serveur : ${error.message}`, 'ko');
  }
  applyRoute();
  if ('serviceWorker' in navigator && location.protocol !== 'file:') {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  }
  setInterval(poll, 60000);
}

document.addEventListener('DOMContentLoaded', boot);
