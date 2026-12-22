import {
  applyTexts, browserLanguages, language as currentLanguage, setLanguage, t,
} from '/shared/i18n.js';
import {
  renderGrid, renderTabs, screenIndex, screenView, showBackground,
} from '/shared/panel-view.js';

const SAVE_DELAY_MS = 400;
const PANEL_STORE = 'gameRemote.editor.panel';
const DRAFT_PREFIX = 'gameRemote.editor.pending.';
const IMAGE_MAX_SIDE = 512; // pictures are shrunk to this before upload
const BACKGROUND_MAX_SIDE = 1920; // a background fills the whole phone screen
const MAX_SCREENS = 8; // the PC accepts no more
const MAX_SPAN = 4; // cells a button takes across or down, like on the PC
const MAX_PHRASES = 24; // phrases one voice command stands for, like on the PC
const GLOW = '#46d7ff'; // the glow a game gets when it is switched on
const COLORS = ['#2b5fd9', '#7a4fd1', '#2f9e62', '#1f8a8a', '#c9822b', '#c44f6a', '#8a8f9c'];

const el = Object.fromEntries([
  'save-state', 'fake', 'offline', 'game-list', 'panel-errors', 'add-game', 'connect', 'phones',
  'show-qr', 'connect-body', 'qr', 'no-address', 'address', 'address-row', 'no-game', 'game-card',
  'game-name', 'game-about', 'open-catalogue', 'catalogue-dialog', 'catalogue-state',
  'catalogue-list', 'catalogue-page', 'catalogue-close', 'columns', 'columns-less',
  'columns-more', 'delete-game', 'buttons-card',
  'set-choice', 'set-status', 'activate-set',
  'conflict-dialog', 'conflict-text', 'conflict-replace',
  'recover-dialog', 'recover-text',
  'button-list', 'add-button', 'button-card', 'button-label', 'combo', 'record', 'combo-error',
  'manual', 'manual-key', 'button-type', 'type-hint', 'colors', 'duplicate-button',
  'delete-button', 'preview-card', 'rotate', 'phone', 'phone-name', 'preview', 'preview-empty',
  'recent', 'release', 'version', 'open-folder', 'quit', 'cover-thumb', 'cover-choose',
  'cover-remove', 'image-thumb', 'image-choose', 'image-remove', 'file', 'language',
  'device-list', 'copy-link', 'background-thumb', 'background-choose', 'background-remove',
  'shape', 'window-name', 'window-choose', 'window-remove', 'window-list',
  'window-hint', 'add-screen', 'screen-tabs', 'screen-row', 'screen-name', 'delete-screen',
  'screens-hint', 'preview-screens', 'button-screen', 'button-screen-field',
  'import-set', 'export-set', 'set-file', 'export-dialog', 'export-language',
  'same-dialog', 'same-text', 'update', 'update-text', 'check-updates',
  'toggle-on', 'toggle-on-field', 'steps-field', 'step-list', 'add-step',
  'macro-window-hint', 'macros-dialog', 'macros-text', 'reopen-hint',
  'autostart', 'autostart-field', 'tile-thumb', 'tile-choose', 'tile-remove', 'sign-color',
  'sign-glow', 'sign-glow-on', 'sign-thumb', 'sign-choose', 'sign-own', 'sign-remove',
  'sign-dialog', 'sign-search', 'sign-groups', 'sign-none', 'sign-cancel', 'color-hint',
  'button-size', 'voice-command', 'voice-error', 'voice-advice', 'voice-reply',
  'voice-reply-label', 'voice-reply-off', 'voice-reply-off-field', 'voice-window-hint',
  'voice-turn-fields', 'voice-turn-on', 'voice-turn-off',
  'voice-on', 'voice-body', 'voice-state', 'voice-model', 'voice-model-text', 'voice-fetch',
  'voice-key', 'voice-microphone', 'voice-answer', 'voice-speaker', 'voice-last',
  'voice-check-start', 'voice-check-off', 'voice-check-box', 'voice-check-how',
  'voice-check-list', 'voice-check-count', 'voice-check-stop',
].map((id) => [id, document.getElementById(id)]));

const store = {
  get(name) { try { return localStorage.getItem(name); } catch { return null; } },
  set(name, value) { try { localStorage.setItem(name, value); } catch { /* private mode */ } },
};

// ---- state -----------------------------------------------------------------

let panels = []; // as the PC stores them, plus buttons that have no keys yet
let panelErrors = {};
let alternatives = new Map(); // panel id -> active id, only for games with several sets
let versions = {}; // panel id -> file name -> the time of the picture on the PC
let panelVersions = new Map(); // version of the snapshot each draft started from
let revision = 0; // the last state of the panel files this page knows
let currentId = store.get(PANEL_STORE);
let selectedId = null; // the button being edited
let stepIndex = 0; // the step of its macro whose keys are shown and recorded
let screen = 0; // the screen of the current game that the list and the preview show
let voiceAdvice = {}; // panel id -> button id -> what is wrong with its voice command
let keyLabels = new Map(); // key code -> short label
let modifiers = [];
let wide = false;
let showQrAnyway = false;
let phones = 0;
let devices = []; // phones and tablets paired with this PC
let renaming = null; // id of the device whose name is being typed
let links = []; // addresses for the QR code, with the one-time code inside
let pairing = 0; // changes when the code does
let windowChoice = null; // open windows offered for the current game, or null
let elevatedWindow = null; // id of the game that was just bound to an elevated program
let capture = null; // { down: Set, all: [] } while a combo is being recorded
let saveTimer = 0;
let saving = null; // the save that runs now, as a promise
let savingCheck = false; // the box of the update check is being saved
let savingAutostart = false; // and the box of the start with Windows
const dirty = new Set(); // ids of panels with changes not yet on the PC
const pending = new Map(); // panel id -> unique id of this tab's in-flight PUT
// Panel id -> what the PC has, as the text of forFile. A draft kept in the
// browser carries it: the version of a set is new every time the program reads
// the file, so after a restart only the text tells that nobody changed the file.
const bases = new Map();
const draftKeys = new Map();

function newSaveId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, '0')).join('');
}

// The name of each kind of button; its hint has the same key with "Hint".
const TYPE_TEXTS = {
  tap: 'editor.typeTap', hold: 'editor.typeHold', toggle: 'editor.typeToggle', macro: 'editor.typeMacro',
};
const MAX_STEPS = 20; // of a macro, like on the PC
const MAX_STEP_MS = 5000; // the longest pause or hold of one step
const MAX_MACRO_MS = 30000; // the longest a whole macro holds and waits

const currentPanel = () => panels.find((panel) => panel.id === currentId) || null;
const selectedButton = () => currentPanel()?.buttons.find((b) => b.id === selectedId) || null;
const currentScreen = () => (currentPanel() ? screenIndex(currentPanel(), screen) : 0);
const screenButtons = (panel) => screenView(panel, currentScreen()).buttons;
// A screen whose name was wiped keeps a name: the file needs one.
const screenNames = (panel) => panel.screens.map(
  (name, index) => name.trim() || t('editor.screenDefault', { n: index + 1 }),
);

async function api(path, options = {}) {
  const init = { ...options };
  if (init.body !== undefined) {
    init.body = JSON.stringify(init.body);
    init.headers = { ...init.headers, 'Content-Type': 'application/json' };
  }
  const response = await fetch(path, init);
  let data = null;
  try { data = await response.json(); } catch { /* no body */ }
  if (!response.ok) {
    const error = new Error(data?.error || `${path}: ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return data;
}

function comboLabel(keys) {
  if (!keys) return '';
  return keys.split('+').map((code) => keyLabels.get(code) || code).join('+');
}

function newButtonId(panel) {
  for (;;) {
    const id = `b${Math.random().toString(36).slice(2, 8)}`;
    if (!panel.buttons.some((button) => button.id === id)) return id;
  }
}

// ---- small DOM helpers -----------------------------------------------------

function node(tag, className, text) {
  const result = document.createElement(tag);
  if (className) result.className = className;
  if (text !== undefined) result.textContent = text;
  return result;
}

function setSaveState(state, detail = '') {
  el['save-state'].className = state === 'error' ? 'error' : 'hint';
  el['save-state'].textContent = state ? t(`editor.save.${state}`) + (detail ? ` ${detail}` : '') : '';
}

// A focused field must follow a newly loaded snapshot too. Assigning only
// when the text changed preserves the caret during local edits and redraws.
function showField(id, value) {
  if (el[id].value !== value) el[id].value = value;
}

// ---- loading and saving ----------------------------------------------------

// What is wrong with the way a voice command is written, as the PC judges it
// too: 'brackets' (a "[" is not closed, or stands inside another), 'many' (it
// stands for more phrases than the PC takes), or nothing.
function voiceTrouble(text) {
  if (!/^(?:[^[\]]|\[[^[\]]*\])*$/.test(text)) return 'brackets';
  // A ";" outside the brackets divides phrases; every "[a;b]" multiplies them.
  const count = text.split(/;(?![^[]*\])/).reduce((sum, phrase) => (
    sum + (phrase.match(/\[[^[\]]*\]/g) || []).reduce((ways, part) => ways * part.split(';').length, 1)
  ), 0);
  return count > MAX_PHRASES ? 'many' : '';
}
// A voice command the PC takes: written right, and with a word to say.
const saidRight = (text) => !voiceTrouble(text) && /[\p{L}\p{N}]/u.test(text);

function takeChoices(data) {
  alternatives = new Map(Object.entries(data.alternatives || {}));
  // A partial response cannot acknowledge edits in another tab we never saw.
  if (data.panels || data.previous_revision === revision) revision = data.revision;
}

function matchPanel(id) {
  return { 'If-Match': `"${panelVersions.get(id)}"` };
}

function takePanels(data, failed = []) {
  // A game whose changes did not reach the PC keeps what the page has.
  const unsaved = new Map(panels.filter((panel) => dirty.has(panel.id) || failed.includes(panel.id))
    .map((panel) => [panel.id, panel]));
  panels = data.panels.map((panel) => unsaved.get(panel.id) || panel);
  for (const panel of data.panels) {
    if (!unsaved.has(panel.id)) bases.set(panel.id, JSON.stringify(forFile(panel)));
  }
  const nextVersions = new Map(Object.entries(data.panel_versions));
  for (const [id, draft] of unsaved) {
    if (!nextVersions.has(id)) panels.push(draft);
    nextVersions.set(id, panelVersions.get(id));
  }
  panelVersions = nextVersions;
  panelErrors = data.errors;
  takeChoices(data);
  versions = data.versions || {};
  voiceAdvice = data.voice || {};
  if (!currentPanel()) currentId = panels[0]?.id || null;
  if ((selectedButton()?.screen || 0) !== currentScreen()) selectedId = null;
  renderAll();
}

async function loadPanels() {
  const before = revision;
  const data = await api('/api/panels');
  if (revision === before && !saving) takePanels(data);
}

function changed() {
  const panel = currentPanel();
  if (!panel) return;
  dirty.add(panel.id);
  setSaveState('pending');
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, SAVE_DELAY_MS);
}

// A button has something to press: keys of its own, or a macro one step with keys.
function ready(button) {
  if (button.type === 'macro') return (button.steps || []).some((step) => step.keys);
  return Boolean(button.keys);
}

// What the keys are recorded into: the button, or the chosen step of its macro.
function keysTarget(button = selectedButton()) {
  if (!button) return null;
  return button.type === 'macro' ? button.steps[stepIndex] || null : button;
}

function stepsForFile(button) {
  return button.steps.filter((step) => step.keys).map((step) => ({
    keys: step.keys,
    ...(step.hold ? { hold: step.hold } : {}),
    ...(step.wait ? { wait: step.wait } : {}),
  }));
}

// What goes into the file: a button without keys is not a button yet. The
// number of the file's format is not the page's to say: the PC writes it.
function forFile(panel) {
  return {
    name: panel.name.trim(),
    // A field of spaces only is no description. The PC makes one paragraph of the rest.
    about: (panel.about || '').trim() || null,
    columns: panel.columns,
    window: panel.window || null,
    cover: panel.cover || null,
    background: panel.background || null,
    tile: panel.tile || null,
    sign_color: panel.sign_color || null,
    sign_glow: panel.sign_glow || null,
    shape: panel.shape || 'fill',
    screens: screenNames(panel),
    buttons: panel.buttons.filter(ready).map((button) => ({
      id: button.id,
      label: button.label,
      // A macro has steps where another button has keys.
      ...(button.type === 'macro' ? { steps: stepsForFile(button) } : { keys: button.keys }),
      type: button.type,
      // Only a toggle starts on, and the file says so only when it does.
      ...(button.type === 'toggle' && button.on ? { on: true } : {}),
      color: button.color || null,
      image: button.image || null,
      sign: button.sign || null,
      screen: button.screen || 0,
      width: button.width || 1,
      height: button.height || 1,
      // A command that is written wrong is kept back until it is right.
      voice: saidRight(button.voice || '') ? button.voice.trim() : null,
      // What a toggle is told to be: only a toggle has these two.
      voice_on: button.type === 'toggle' && saidRight(button.voice_on || '') ? button.voice_on.trim() : null,
      voice_off: button.type === 'toggle' && saidRight(button.voice_off || '') ? button.voice_off.trim() : null,
      reply: (button.reply || '').trim() || null,
      reply_off: (button.type === 'toggle' && (button.reply_off || '').trim()) || null,
    })),
  };
}

// Writes every changed game to the PC. A call during a save waits for that
// save, which takes the games changed meanwhile too: whoever awaits this can
// rely on the PC having what the page shows, unless a game is still in `dirty`.
function save() {
  clearTimeout(saveTimer);
  saving ||= writeChanges().finally(() => { saving = null; });
  return saving;
}

async function resolveConflict(panel, failed) {
  const data = await api('/api/panels');
  const version = data.panel_versions[panel.id];
  const dialog = el['conflict-dialog'];
  el['conflict-text'].textContent = t('editor.conflict', { name: panel.name, id: panel.id });
  el['conflict-replace'].hidden = !version;
  dialog.returnValue = 'keep';
  const closed = new Promise((resolve) => dialog.addEventListener('close', resolve, { once: true }));
  dialog.showModal();
  await closed;
  if (dialog.returnValue === 'reload') {
    dirty.delete(panel.id);
    forgetDraft(panel.id);
    takePanels(data, failed);
    return true;
  }
  if (dialog.returnValue === 'replace' && version) {
    // Only override the version that was current when the dialog opened.
    panelVersions.set(panel.id, version);
    dirty.add(panel.id);
    return true;
  }
  return false;
}

async function writeChanges() {
  // Panels that did not reach the PC stay marked as changed: the next change
  // or closing the tab tries again, and until then the page does not replace
  // the edit with the older file.
  const failed = [];
  let problem = '';
  try {
    while (dirty.size) {
      const id = dirty.values().next().value;
      dirty.delete(id);
      const panel = panels.find((candidate) => candidate.id === id);
      if (!panel) continue;
      if (!panel.name.trim()) {
        failed.push(id);
        problem = t('editor.needName');
        continue;
      }
      try {
        const saveId = newSaveId();
        pending.set(id, saveId);
        const body = forFile(panel);
        const result = await api(`/api/panels/${id}`, {
          method: 'PUT', headers: { ...matchPanel(id), 'X-Save-Id': saveId }, body,
        });
        panelVersions.set(id, result.version);
        bases.set(id, JSON.stringify(body));
        if (!dirty.has(id)) forgetDraft(id);
        takeChoices(result);
        renderGames();
        fillSetChoice();
        voiceAdvice[id] = result.voice || {};
      } catch (error) {
        if (error.status === 412 || error.status === 404) {
          // Keep the draft and its original version on cancellation or network failure.
          try {
            if (await resolveConflict(panel, failed)) continue;
          } catch { /* the PC could not be reached */ }
          dirty.delete(id);
          problem = t('editor.draftKept');
        } else problem = error.message;
        failed.push(id);
      } finally {
        pending.delete(id);
      }
    }
  } finally {
    for (const id of failed) dirty.add(id);
  }
  setSaveState(problem ? 'error' : 'saved', problem);
  fillVoiceAdvice(); // the PC said what it thinks of the commands as they are now
}

// ---- games -----------------------------------------------------------------

function renderGames() {
  el['game-list'].replaceChildren(...panels.map((panel) => {
    const button = node('button');
    button.type = 'button';
    button.dataset.panel = panel.id;
    button.setAttribute('aria-current', String(panel.id === currentId));
    if (panel.cover) {
      const cover = node('span', 'cover');
      cover.style.backgroundImage = imageUrl(panel, panel.cover);
      button.append(cover);
    }
    const name = node('span', 'name', panel.name || t('editor.unnamed'));
    if (alternatives.has(panel.id)) {
      const active = alternatives.get(panel.id) === panel.id;
      const state = t(active ? 'editor.activeSet' : 'editor.inactiveSet');
      name.append(node('small', active ? 'set-state active' : 'set-state', `${state} · ${panel.id}`));
    }
    button.append(name, node('span', 'count', String(panel.buttons.length)));
    button.addEventListener('click', () => selectPanel(panel.id));
    const li = node('li');
    li.append(button);
    return li;
  }));
  el['panel-errors'].replaceChildren(...Object.entries(panelErrors).map(([id, error]) => {
    const li = node('li');
    li.append(node('span', '', `${id} — ${t('editor.panelError')}`), node('small', '', error));
    return li;
  }));
}

function fillSetChoice() {
  const panel = currentPanel();
  const id = alternatives.get(panel?.id);
  el['set-choice'].hidden = !id;
  if (!id) return;
  const active = panels.find((p) => p.id === id);
  el['activate-set'].hidden = panel === active;
  let status;
  if (!active) status = t('editor.setUnavailable', { id });
  else if (panel === active) status = t('editor.setInUse', { game: panel.window || panel.name });
  else status = t('editor.setOnStandby', { name: active.name, id: active.id });
  // Why these sets are one game: two different games whose program has the
  // same file name are taken for one too, and the player has to know it.
  const why = t(panel.window ? 'editor.sameWindow' : 'editor.sameTitle', { window: panel.window });
  el['set-status'].textContent = `${status} ${why}`;
}

async function activateSet() {
  const id = currentId;
  el['activate-set'].disabled = true;
  try {
    await save();
    if (dirty.size || currentId !== id || !alternatives.has(id)) return;
    const data = await api(`/api/panels/${id}/activate`, { method: 'POST', headers: matchPanel(id) });
    // Keep unfinished buttons and edits made while the request was in flight.
    takeChoices(data);
    renderGames();
    fillSetChoice();
  } catch (error) {
    if (error.status === 412 || error.status === 404) {
      await loadPanels();
      throw new Error(t('editor.activationConflict'));
    }
    if (error.status === 500) throw new Error(t('editor.activateFailed'));
    throw error;
  } finally {
    el['activate-set'].disabled = false;
  }
}

function selectPanel(id) {
  if (id === currentId) return;
  stopCapture();
  windowChoice = null;
  currentId = id;
  selectedId = null;
  screen = 0;
  store.set(PANEL_STORE, id || '');
  renderAll();
}

async function addGame() {
  await save();
  const data = await api('/api/panels', { method: 'POST', body: { name: t('editor.newGame') } });
  currentId = data.id;
  selectedId = null;
  screen = 0;
  store.set(PANEL_STORE, currentId);
  takePanels(data);
  el['game-name'].focus();
  el['game-name'].select();
}

async function deleteGame() {
  const panel = currentPanel();
  if (!panel) return;
  if (saving) await saving;
  if (currentPanel() !== panel) return;
  const headers = matchPanel(panel.id);
  if (!window.confirm(t('editor.confirmDeleteGame', { name: panel.name }))) return;
  const hadDraft = dirty.delete(panel.id);
  try {
    await api(`/api/panels/${panel.id}`, { method: 'DELETE', headers });
  } catch (error) {
    if (hadDraft) dirty.add(panel.id);
    if (error.status !== 412 && error.status !== 404) throw error;
    await loadPanels();
    throw new Error(t('editor.deleteConflict'));
  }
  forgetDraft(panel.id);
  currentId = null;
  screen = 0;
  await loadPanels();
  setSaveState('saved');
}

// ---- sets: a game as a file to share ----------------------------------------

// A set is marked with the language of its texts. Only the author knows it:
// the page asks, and offers its own language as a guess.
function askExportLanguage() {
  if (!currentPanel()) return;
  el['export-language'].value = currentLanguage();
  el['export-dialog'].returnValue = '';
  el['export-dialog'].showModal();
  el['export-language'].select();
}

// Runs when that question is answered. The zip holds the game as the PC has
// it, so a game that could not be saved is not exported: the page says why.
async function exportSet() {
  const panel = currentPanel();
  if (!panel || el['export-dialog'].returnValue !== 'ok') return;
  await save();
  if (dirty.has(panel.id)) return;
  const link = node('a');
  link.href = `/api/panels/${panel.id}/export?language=${el['export-language'].value.toLowerCase()}`;
  link.download = '';
  link.click();
}

// The languages to look for in a set, best first: the one chosen on the PC for
// every device, then those of this browser. The interface itself has fewer.
function wantedLanguages() {
  const chosen = el.language.value === 'auto' ? [] : [el.language.value];
  return [...new Set([...chosen, ...browserLanguages()])]
    .filter((code) => /^[a-z]{2}$/.test(code)).slice(0, 10);
}

// The set becomes a game, in the first of these languages the set has. When a
// game of that name is on the PC already, the PC changes nothing and says so:
// the page asks, and the answer sends the same set again (see the wiring).
// A set with macros is asked about in the same way, before that.
let importAnswers = { sameName: 'ask', macros: 'ask' };
// What is being imported: a file the user chose, or a set of the catalogue.
// ``send`` gives it to the PC with the answers; ``busy`` shows that it is on its way.
let importing = null;

// What the PC says when the catalogue gave nothing, in the words of the page.
const CATALOGUE_PROBLEMS = {
  offline: 'editor.catalogueOffline',
  test_mode: 'editor.catalogueTestMode',
  bad_list: 'editor.catalogueBad',
  newer_list: 'editor.catalogueNewer',
  changed: 'editor.catalogueChanged',
  unknown_set: 'editor.catalogueChanged', // it left the catalogue since the list was shown
};

async function importSet(answers = {}) {
  if (!importing) return;
  importAnswers = { ...importAnswers, ...answers };
  const query = `languages=${wantedLanguages().join(',')}&same_name=${importAnswers.sameName}`
    + `&macros=${importAnswers.macros}`
    + (importAnswers.sameName === 'replace' ? `&target=${encodeURIComponent(importAnswers.target)}` : '');
  let response;
  let data = null;
  // At once, before anything is waited for: a second click finds the button off.
  importing.busy(true);
  try {
    await save();
    response = await importing.send(query);
    try { data = await response.json(); } catch { /* no body */ }
  } finally {
    importing.busy(false);
  }
  if (response.status === 409 && data?.error === 'macros') {
    const text = data.window ? 'editor.macrosAsk' : 'editor.macrosAskNoWindow';
    el['macros-text'].textContent = t(text, { count: data.count, window: data.window });
    el['macros-dialog'].returnValue = '';
    el['macros-dialog'].showModal();
    return;
  }
  if (response.status === 409 && data?.error === 'same_name') {
    importAnswers.target = data.target;
    el['same-text'].textContent = t('editor.sameName', { name: data.name, id: data.id });
    el['same-dialog'].returnValue = '';
    el['same-dialog'].showModal();
    return;
  }
  if (data?.error === 'target_changed') throw new Error(t('editor.targetChanged'));
  if (data?.error === 'newer_version') throw new Error(t('editor.newerSet'));
  if (CATALOGUE_PROBLEMS[data?.error]) throw new Error(t(CATALOGUE_PROBLEMS[data.error]));
  if (!response.ok) throw new Error(`${t('editor.importError')} ${data?.error || response.status}`);
  if (el['catalogue-dialog'].open) el['catalogue-dialog'].close();
  dirty.delete(data.id); // a game that was replaced is what the set says now
  forgetDraft(data.id);
  currentId = data.id;
  selectedId = null;
  screen = 0;
  store.set(PANEL_STORE, currentId);
  takePanels(data);
  if (!dirty.size) setSaveState('saved'); // else the reason of the failed save stays
}

// ---- the catalogue of sets -----------------------------------------------
// The PC asks GitHub for the list when the window is opened, and for a set
// when its button is pressed: never by itself.

let catalogueSets = [];

function catalogueSays(text, problem = false) {
  el['catalogue-state'].textContent = text;
  el['catalogue-state'].className = problem ? 'error-text' : 'hint';
  el['catalogue-state'].hidden = !text;
}

// The texts of a set in the language the PC would install it in.
function setTexts(one) {
  const code = [...wantedLanguages(), 'en', one.language].find((language) => one.texts[language]);
  return one.texts[code];
}

function installFromCatalogue(one, name) {
  importAnswers = { sameName: 'ask', macros: 'ask' }; // another set: nothing is answered yet
  let pressed = null;
  importing = {
    // The sum of the set that is shown here: the PC installs that one or none.
    send: (query) => fetch(`/api/catalogue/${one.name}?sha256=${one.sha256}&${query}`, { method: 'POST' }),
    busy: (on) => {
      const buttons = [...el['catalogue-list'].querySelectorAll('button')];
      // A button that is turned off loses the focus of the keyboard, so the
      // one that was pressed gets it back when it is turned on again.
      if (on) pressed = buttons.find((button) => button === document.activeElement) || pressed;
      for (const button of buttons) button.disabled = on;
      catalogueSays(on ? t('editor.catalogueInstalling', { name }) : '');
      if (!on && pressed?.isConnected) pressed.focus();
    },
  };
  return importSet();
}

function renderCatalogue() {
  el['catalogue-list'].replaceChildren(...catalogueSets.map((one) => {
    const texts = setTexts(one);
    // What comes from the internet is shown as text and as a picture, nothing else.
    const cover = node(one.cover ? 'img' : 'span', 'cover');
    if (one.cover) {
      cover.src = one.cover;
      cover.alt = '';
    }
    const about = node('div');
    const languages = [one.language, ...Object.keys(one.texts).filter((code) => code !== one.language)];
    about.append(node('strong', '', texts.name), node('p', '', texts.about), node('p', 'hint', t(
      'editor.catalogueMeta',
      { languages: languages.join(', ').toUpperCase(), buttons: one.buttons, size: Math.ceil(one.size / 1024) },
    )));
    if (one.macros) {
      about.append(node('p', 'hint warning', t('editor.catalogueMacros', { count: one.macros, window: one.window })));
    }
    // As the PC tells a game of the same name: whatever the case of the letters.
    const called = (name) => name.trim().toLowerCase();
    if (panels.some((panel) => called(panel.name) === called(texts.name))) {
      about.append(node('p', 'hint', t('editor.catalogueHere')));
    }
    let action;
    if (one.readable) {
      action = node('button', '', t('editor.catalogueInstall'));
      action.type = 'button';
      action.addEventListener('click', reportImport(() => installFromCatalogue(one, texts.name)));
    } else {
      action = node('p', 'hint warning needs', t('editor.catalogueNeeds', { version: one.needs }));
    }
    const item = node('li');
    item.dataset.set = one.name;
    item.append(cover, about, action);
    return item;
  }));
}

async function openCatalogue() {
  catalogueSets = [];
  renderCatalogue();
  el['catalogue-page'].hidden = true;
  catalogueSays(t('editor.catalogueAsking'));
  if (!el['catalogue-dialog'].open) el['catalogue-dialog'].showModal();
  try {
    catalogueSets = (await api('/api/catalogue', { method: 'POST' })).sets;
  } catch (error) {
    const reason = CATALOGUE_PROBLEMS[error.message];
    catalogueSays(reason ? t(reason) : error.message, true);
    el['catalogue-page'].hidden = false; // the way through a file stays
    return;
  }
  catalogueSays(catalogueSets.length ? '' : t('editor.catalogueEmpty'));
  renderCatalogue();
}

function fillGameForm() {
  const panel = currentPanel();
  for (const id of ['game-card', 'buttons-card', 'preview-card']) el[id].hidden = !panel;
  el['no-game'].hidden = Boolean(panel);
  if (!panel) return;
  showField('game-name', panel.name);
  fillSetChoice();
  showField('game-about', panel.about || '');
  el.columns.textContent = String(panel.columns);
  el['columns-less'].disabled = panel.columns <= 1;
  el['columns-more'].disabled = panel.columns >= 8;
  showThumb(el['cover-thumb'], el['cover-remove'], panel, panel.cover);
  showThumb(el['background-thumb'], el['background-remove'], panel, panel.background);
  showThumb(el['tile-thumb'], el['tile-remove'], panel, panel.tile);
  // Without a colour of their own the signs are white, without a glow they have none.
  el['sign-color'].value = panel.sign_color || '#ffffff';
  el['sign-glow-on'].checked = Boolean(panel.sign_glow);
  el['sign-glow'].disabled = !panel.sign_glow;
  // Not the colour of the game that was shown before: switching the glow on takes this one.
  el['sign-glow'].value = panel.sign_glow || GLOW;
  el['sign-glow'].setAttribute('aria-label', t('editor.signGlow'));
  for (const choice of el.shape.children) {
    choice.setAttribute('aria-pressed', String(choice.dataset.shape === (panel.shape || 'fill')));
  }
  fillWindow(panel);
}

// ---- the game's window -----------------------------------------------------

// A panel bound to a program presses keys only while that program's window is
// active, so a press never lands in a chat or a browser by mistake.
function fillWindow(panel) {
  el['window-name'].textContent = panel.window || t('editor.anyWindow');
  el['window-name'].classList.toggle('any', !panel.window);
  el['window-remove'].hidden = !panel.window;
  const elevated = panel.window && elevatedWindow === panel.id;
  el['window-hint'].classList.toggle('warn', Boolean(elevated));
  el['window-hint'].textContent = t(
    elevated ? 'reason.elevated' : panel.window ? 'editor.windowBound' : 'editor.windowAny',
  );
  el['window-list'].hidden = !windowChoice;
  if (!windowChoice) return;
  const items = windowChoice.windows.map((found) => {
    const button = node('button');
    button.type = 'button';
    button.dataset.exe = found.exe;
    button.append(node('span', '', found.title), node('small', '', found.exe));
    if (found.elevated) button.append(node('small', 'warn', t('editor.windowElevated')));
    button.addEventListener('click', () => setWindow(found.exe, found.elevated));
    const li = node('li');
    li.append(button);
    return li;
  });
  if (!items.length) {
    items.push(node('li', 'empty', t(windowChoice.supported ? 'editor.noWindows' : 'editor.windowsOnly')));
  }
  el['window-list'].replaceChildren(...items);
}

async function chooseWindow() {
  windowChoice = windowChoice ? null : await api('/api/windows');
  fillWindow(currentPanel());
}

function setWindow(exe, elevated = false) {
  const panel = currentPanel();
  panel.window = exe;
  elevatedWindow = exe && elevated ? panel.id : null;
  windowChoice = null;
  fillWindow(panel);
  fillButtonForm(); // a macro says whether its game has a window
  changed();
}

function changeColumns(step) {
  const panel = currentPanel();
  panel.columns = Math.min(8, Math.max(1, panel.columns + step));
  fillGameForm();
  renderPreview();
  changed();
}

// ---- screens of the game ---------------------------------------------------

// The buttons of one game can be grouped into screens; the phone switches
// between them with the same tabs. A game without screens has them all on one.
function renderScreens() {
  const panel = currentPanel();
  if (!panel) return;
  const names = screenNames(panel);
  el['add-screen'].disabled = names.length >= MAX_SCREENS;
  for (const id of ['screen-tabs', 'screen-row', 'screens-hint']) el[id].hidden = !names.length;
  renderTabs(el['screen-tabs'], names, currentScreen(), showScreen);
  if (names.length) showField('screen-name', panel.screens[currentScreen()]);
}

function showScreen(index) {
  if (index === currentScreen()) return;
  stopCapture();
  screen = index;
  selectedId = null;
  renderAll();
}

function addScreen() {
  const panel = currentPanel();
  const name = () => t('editor.screenDefault', { n: panel.screens.length + 1 });
  // The buttons made so far are a screen too, so it gets a name as well.
  if (!panel.screens.length) panel.screens.push(name());
  panel.screens.push(name());
  showScreen(panel.screens.length - 1);
  changed();
  el['screen-name'].focus();
  el['screen-name'].select();
}

function deleteScreen() {
  const panel = currentPanel();
  const index = currentScreen();
  const count = screenButtons(panel).length;
  const question = t('editor.confirmDeleteScreen', { name: screenNames(panel)[index], count });
  if (count && !window.confirm(question)) return;
  stopCapture();
  panel.buttons = panel.buttons.filter((button) => (button.screen || 0) !== index);
  for (const button of panel.buttons) if (button.screen > index) button.screen -= 1;
  panel.screens.splice(index, 1);
  if (panel.screens.length < 2) panel.screens = []; // one screen is a game without screens
  screen = Math.max(0, index - 1);
  selectedId = null;
  renderAll();
  changed();
}

// ---- list of buttons -------------------------------------------------------

let dragged = null;

function renderButtons() {
  const panel = currentPanel();
  if (!panel) return;
  const shown = screenButtons(panel);
  el['button-list'].replaceChildren(...shown.map((button, index) => {
    const li = node('li');
    li.dataset.button = button.id;
    li.draggable = true;
    li.setAttribute('aria-current', String(button.id === selectedId));
    const swatch = node('span', 'swatch');
    if (button.color) swatch.style.setProperty('--color', button.color);
    const name = node('span', button.label ? 'name' : 'name unnamed', button.label || t('editor.noLabel'));
    const keys = node('span', ready(button) ? 'keys' : 'keys missing', keysText(button));
    const kind = node('span', 'kind', t(TYPE_TEXTS[button.type] || TYPE_TEXTS.tap));
    const move = node('span', 'move');
    for (const [step, sign, key] of [[-1, '↑', 'editor.moveUp'], [1, '↓', 'editor.moveDown']]) {
      const arrow = node('button', '', sign);
      arrow.type = 'button';
      arrow.title = t(key);
      arrow.setAttribute('aria-label', t(key));
      arrow.disabled = index + step < 0 || index + step >= shown.length;
      arrow.addEventListener('click', (event) => {
        event.stopPropagation();
        moveButton(index, index + step);
      });
      move.append(arrow);
    }
    li.append(swatch, name, keys, kind, move);
    li.addEventListener('click', () => selectButton(button.id));
    li.addEventListener('dragstart', (event) => {
      dragged = index;
      li.classList.add('dragging');
      event.dataTransfer.effectAllowed = 'move';
      event.dataTransfer.setData('text/plain', button.id);
    });
    li.addEventListener('dragend', () => {
      dragged = null;
      for (const item of el['button-list'].children) item.classList.remove('dragging', 'drop-target');
    });
    li.addEventListener('dragover', (event) => {
      if (dragged === null) return;
      event.preventDefault();
      li.classList.add('drop-target');
    });
    li.addEventListener('dragleave', () => li.classList.remove('drop-target'));
    li.addEventListener('drop', (event) => {
      event.preventDefault();
      if (dragged !== null) moveButton(dragged, index);
    });
    return li;
  }));
}

// `from` and `to` count the buttons of the screen that is shown.
function moveButton(from, to) {
  const panel = currentPanel();
  const shown = screenButtons(panel);
  if (from === to || to < 0 || to >= shown.length) return;
  panel.buttons.splice(panel.buttons.indexOf(shown[from]), 1);
  const target = panel.buttons.indexOf(shown[to]);
  panel.buttons.splice(from < to ? target + 1 : target, 0, shown[from]);
  renderButtons();
  renderPreview();
  changed();
}

// The keys of a button in one line of the list.
function keysText(button) {
  if (!ready(button)) return t('editor.noKeys');
  if (button.type !== 'macro') return comboLabel(button.keys);
  return t('editor.stepsCount', { count: button.steps.filter((step) => step.keys).length });
}

function selectButton(id) {
  if (id !== selectedId) {
    stopCapture();
    stepIndex = 0;
  }
  selectedId = id;
  renderButtons();
  fillButtonForm();
  renderPreview();
}

function addButton() {
  const panel = currentPanel();
  const button = {
    id: newButtonId(panel), label: '', keys: '', type: 'tap', color: null, image: null,
    screen: currentScreen(),
  };
  panel.buttons.push(button);
  selectButton(button.id);
  renderGames();
  el['button-label'].focus();
  // Nothing to save yet: the button gets into the file once it has keys.
}

function duplicateButton() {
  const panel = currentPanel();
  const button = selectedButton();
  const copy = {
    ...button, id: newButtonId(panel), steps: (button.steps || []).map((step) => ({ ...step })),
  };
  panel.buttons.splice(panel.buttons.indexOf(button) + 1, 0, copy);
  selectButton(copy.id);
  renderGames();
  changed();
}

function deleteButton() {
  const panel = currentPanel();
  const index = panel.buttons.indexOf(selectedButton());
  if (index < 0) return;
  stopCapture();
  panel.buttons.splice(index, 1);
  selectedId = null;
  renderAll();
  changed();
}

// ---- one button ------------------------------------------------------------

function fillButtonForm() {
  const button = selectedButton();
  el['button-card'].hidden = !button;
  if (!button) return;
  showField('button-label', button.label);
  renderSteps(button);
  showCombo();
  for (const choice of el['button-type'].children) {
    choice.setAttribute('aria-pressed', String(choice.dataset.type === button.type));
  }
  el['type-hint'].textContent = t(`${TYPE_TEXTS[button.type] || TYPE_TEXTS.tap}Hint`);
  el['toggle-on-field'].hidden = button.type !== 'toggle';
  el['toggle-on'].checked = Boolean(button.on);
  for (const swatch of el.colors.querySelectorAll('button')) {
    swatch.setAttribute('aria-pressed', String((swatch.dataset.color || null) === (button.color || null)));
  }
  el.colors.querySelector('input').value = button.color || '#2b3040';
  // The tile of the game lies over the colour of a button that has no picture.
  el['color-hint'].hidden = !currentPanel().tile || Boolean(button.image);
  showThumb(el['image-thumb'], el['image-remove'], currentPanel(), button.image);
  el['sign-thumb'].classList.toggle('set', Boolean(button.sign));
  el['sign-thumb'].firstElementChild.style.setProperty(
    '--sign', button.sign ? `url("${signPath(currentPanel(), button.sign)}")` : 'none',
  );
  el['sign-remove'].hidden = !button.sign;
  fillManual(keysTarget(button));
  const names = screenNames(currentPanel());
  el['button-screen-field'].hidden = names.length < 2;
  el['button-screen'].replaceChildren(...names.map((name, index) => {
    const option = node('option', '', name);
    option.value = String(index);
    return option;
  }));
  el['button-screen'].value = String(button.screen || 0);
  for (const choice of el['button-size'].querySelectorAll('button')) {
    const cells = button[choice.parentElement.dataset.side] || 1;
    choice.setAttribute('aria-pressed', String(Number(choice.textContent) === cells));
  }
  fillVoice(button);
}

// The voice of a button: the command that presses it and what the program
// answers. An empty field shows what is said without it: the label. A toggle
// has two commands more, which tell it what to be.
const VOICE_FIELDS = [
  ['voice-command', 'voice'], ['voice-turn-on', 'voice_on'], ['voice-turn-off', 'voice_off'],
  ['voice-reply', 'reply'], ['voice-reply-off', 'reply_off'],
];

function fillVoice(button) {
  const toggle = button.type === 'toggle';
  for (const [id, field] of VOICE_FIELDS) {
    showField(id, button[field] || '');
    if (id === 'voice-command') el[id].placeholder = button.label.toLowerCase();
    else if (field.startsWith('reply')) el[id].placeholder = button.label;
  }
  el['voice-turn-fields'].hidden = !toggle;
  el['voice-reply-label'].textContent = t(toggle ? 'editor.voiceReplyOn' : 'editor.voiceReply');
  el['voice-reply-off-field'].hidden = !toggle;
  el['voice-window-hint'].hidden = Boolean(currentPanel().window);
  // The first command that is written wrong; of a toggle, which has three, it is named.
  const [wrongId, trouble] = VOICE_FIELDS.slice(0, toggle ? 3 : 1)
    .map(([id, field]) => [id, (button[field] || '').trim() ? voiceTrouble(button[field]) : ''])
    .find((one) => one[1]) || [];
  const wrong = t(trouble === 'many' ? 'editor.voiceMany' : 'editor.voiceBrackets');
  el['voice-error'].hidden = !trouble;
  el['voice-error'].textContent = trouble && toggle
    ? `${el[wrongId].closest('label').querySelector('span').textContent}: ${wrong}` : wrong;
  fillVoiceAdvice();
  if (checking && !checkingThis()) stopCheck(); // another button was chosen
  showVoiceCheck();
}

// ---- the check of a voice command --------------------------------------------
// The command of the chosen button is said several times, and the page shows
// how the PC heard each try. Nothing is pressed meanwhile. The PC ends the
// check by itself when this page stops asking about it.

const QUIET = 0.03; // a try no louder than this was hardly said into the microphone
let voiceHears = false; // whether the PC hears commands now
let checking = null; // { panel, button }: whose command is checked
let checkTimer = null;
let triesShown = ''; // the tries as they were drawn last

const checkingThis = () => Boolean(checking) && checking.panel === currentId && checking.button === selectedId;

function showVoiceCheck() {
  const on = checkingThis();
  el['voice-check-start'].hidden = on;
  el['voice-check-start'].disabled = !voiceHears;
  el['voice-check-off'].hidden = on || voiceHears;
  el['voice-check-box'].hidden = !on;
}

async function startCheck() {
  await stopCheck();
  const button = { panel: currentId, button: selectedId };
  await api('/api/voice/check', { method: 'POST', body: button });
  checking = button;
  triesShown = '';
  showTries({ state: 'ready', tries: [] });
  showVoiceCheck();
  clearInterval(checkTimer); // one that a second click started
  checkTimer = setInterval(() => askCheck().catch(() => {}), 400);
}

async function stopCheck() {
  if (!checking) return;
  clearInterval(checkTimer);
  checking = null;
  showVoiceCheck();
  await api('/api/voice/check', { method: 'DELETE' }).catch(() => {});
}

async function askCheck() {
  if (!checkingThis()) { await stopCheck(); return; }
  const status = await api('/api/voice/check');
  // The PC ended the check itself: this page was not seen for a while, or
  // nothing was said for long. Commands press keys again, and the page says so.
  if (!status.button) { await stopCheck(); return; }
  if (checkingThis()) showTries(status);
}

function showTries({ state, tries }) {
  const key = el['voice-key'].selectedOptions[0]?.textContent || '';
  el['voice-check-how'].textContent = state === 'listening'
    ? t('voiceState.listening') : t('editor.voiceCheckHow', { key });
  // Drawn anew, a button under the mouse would go: so only when a try came
  // or a command changed, which changes what can be added to it.
  const drawn = JSON.stringify([tries, addTargets().map(([id]) => commandIn(id))]);
  if (drawn === triesShown) return;
  triesShown = drawn;
  const heardAs = (one) => one.button?.[1] === selectedId;
  el['voice-check-list'].replaceChildren(...tries.map((one) => {
    const other = one.button && !heardAs(one) && currentPanel().buttons.find((b) => b.id === one.button[1]);
    let verdict = t('voiceCheck.none');
    if (heardAs(one)) verdict = t('voiceCheck.mine');
    else if (other) verdict = t('voiceCheck.other', { name: other.label || other.id });
    const li = node('li', heardAs(one) ? 'heard' : 'missed');
    li.append(node('strong', '', verdict));
    // Of a toggle with a command for on or for off: which of its commands it was.
    if (heardAs(one) && one.does) li.append(node('span', '', t(`voiceCheck.does.${one.does}`, { text: one.phrase })));
    if (one.alone) li.append(node('span', '', t('voiceCheck.alone', { text: one.alone })));
    if (one.loudness < QUIET) li.append(node('span', 'warning', t('voiceCheck.quiet')));
    const play = node('button', '', t('voiceCheck.play'));
    play.type = 'button';
    play.addEventListener('click', () => { new Audio(`/api/voice/check/${one.id}.wav`).play().catch(() => {}); });
    li.append(play);
    // The words as the model hears them become one more way to say a command.
    const adds = heardAs(one) ? [] : addTargets().filter(([id]) => canAddTo(id, one.alone)).map(([id, text]) => {
      const add = node('button', '', t(text, { text: one.alone }));
      add.type = 'button';
      add.addEventListener('click', () => {
        for (const each of adds) each.disabled = true; // one command has it, and no other
        // Another try that sounded the same may have added it a moment ago.
        if (canAddTo(id, one.alone)) addTo(id, one.alone);
      });
      return add;
    });
    li.append(...adds);
    return li;
  }));
  el['voice-check-count'].textContent = tries.length
    ? t('editor.voiceCheckCount', { heard: tries.filter(heardAs).length, all: tries.length }) : '';
}

// The command of the chosen button as it is said now: what is written, or
// else the words of the label. Only the words: in a command ";" and "[" are
// marks, and in a label they are not.
const commandNow = () => el['voice-command'].value.trim()
  || (selectedButton()?.label.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).join(' ');

// The commands of the chosen button a way to say it can be added to: a
// toggle has three, and the user knows which of them was being said.
const ADD_TO = [
  ['voice-command', 'voiceCheck.add'], ['voice-turn-on', 'voiceCheck.addOn'], ['voice-turn-off', 'voiceCheck.addOff'],
];
const addTargets = () => ADD_TO.slice(0, selectedButton()?.type === 'toggle' ? 3 : 1);
const commandIn = (id) => (id === 'voice-command' ? commandNow() : el[id].value.trim());

function canAddTo(id, heard) {
  const has = (command) => command.split(/[;[\]]/).some((part) => part.trim() === heard);
  return Boolean(heard) && !addTargets().some(([each]) => has(commandIn(each)))
    && commandIn(id).length + heard.length < el[id].maxLength;
}

function addTo(id, heard) {
  const command = commandIn(id);
  el[id].value = command ? `${command};${heard}` : heard;
  el[id].dispatchEvent(new Event('input')); // saved like a command that was typed
}

function fillVoiceAdvice() {
  const notes = voiceAdvice[currentId]?.[selectedId] || [];
  el['voice-advice'].replaceChildren(...notes.map(([what, name]) => node('li', '', t(`voice.${what}`, { name }))));
}

// The steps of a macro. A click on a step shows its keys in the field below,
// where they are recorded like the keys of any button.
function renderSteps(button) {
  const macro = button.type === 'macro';
  el['steps-field'].hidden = !macro;
  if (!macro) return;
  stepIndex = Math.min(stepIndex, button.steps.length - 1);
  el['macro-window-hint'].hidden = Boolean(currentPanel().window);
  el['add-step'].disabled = button.steps.length >= MAX_STEPS;
  el['step-list'].replaceChildren(...button.steps.map((step, index) => {
    const li = node('li');
    li.setAttribute('aria-current', String(index === stepIndex));
    li.append(node('span', step.keys ? 'keys' : 'keys missing', step.keys ? comboLabel(step.keys) : t('editor.noKeys')));
    for (const [field, text] of [['hold', 'editor.stepHold'], ['wait', 'editor.stepWait']]) {
      const label = node('label', '', t(text));
      const input = node('input');
      input.type = 'number';
      input.min = '0';
      input.max = String(MAX_STEP_MS);
      input.step = '50';
      input.dataset.field = field;
      input.value = step[field] ? String(step[field]) : '';
      input.placeholder = '0';
      input.addEventListener('click', (event) => event.stopPropagation());
      input.addEventListener('input', () => {
        // No more than the PC takes: for one step, and for the macro as a whole.
        const others = button.steps.reduce((sum, each) => sum + (each.hold || 0) + (each.wait || 0), 0)
          - (step[field] || 0);
        const most = Math.max(0, Math.min(MAX_STEP_MS, MAX_MACRO_MS - others));
        const value = Math.min(most, Math.max(0, Math.round(Number(input.value) || 0)));
        step[field] = value || (field === 'hold' ? null : 0);
        if (ready(button)) changed();
      });
      // The field shows what was taken, once the typing is over.
      input.addEventListener('change', () => { input.value = step[field] ? String(step[field]) : ''; });
      label.append(input);
      li.append(label);
    }
    const moves = [[-1, '↑', 'editor.moveUp'], [1, '↓', 'editor.moveDown'], [0, '×', 'editor.removeStep']];
    for (const [shift, sign, key] of moves) {
      const act = node('button', '', sign);
      act.type = 'button';
      act.title = t(key);
      act.setAttribute('aria-label', t(key));
      act.disabled = shift ? index + shift < 0 || index + shift >= button.steps.length : button.steps.length < 2;
      act.addEventListener('click', (event) => {
        event.stopPropagation();
        stopCapture();
        button.steps.splice(index, 1);
        if (shift) button.steps.splice(index + shift, 0, step);
        stepIndex = shift ? index + shift : Math.min(index, button.steps.length - 1);
        stepsChanged(button);
      });
      li.append(act);
    }
    li.addEventListener('click', () => {
      if (index === stepIndex) return;
      stopCapture();
      stepIndex = index;
      fillButtonForm();
    });
    return li;
  }));
}

function stepsChanged(button) {
  fillButtonForm();
  renderButtons();
  renderPreview();
  renderGames();
  if (ready(button)) changed();
}

function addStep() {
  const button = selectedButton();
  if (!button || button.steps.length >= MAX_STEPS) return;
  stopCapture();
  button.steps.push({ keys: '', hold: null, wait: 0 });
  stepIndex = button.steps.length - 1;
  fillButtonForm();
}

function showCombo() {
  const button = selectedButton();
  if (!button) return;
  const target = keysTarget(button);
  el.combo.classList.toggle('recording', Boolean(capture));
  el.record.textContent = t(capture ? 'editor.cancel' : 'editor.record');
  if (capture) {
    el.combo.classList.remove('missing');
    el.combo.textContent = capture.all.length ? comboLabel(capture.all.join('+')) : t('editor.pressKeys');
    return;
  }
  el.combo.classList.toggle('missing', !target?.keys);
  el.combo.textContent = target?.keys ? comboLabel(target.keys) : t('editor.noKeys');
}

function setKeys(codes) {
  const button = selectedButton();
  const unknown = codes.find((code) => !keyLabels.has(code));
  if (unknown) {
    el['combo-error'].textContent = t('editor.unknownKey', { key: unknown });
    el['combo-error'].hidden = false;
    return;
  }
  el['combo-error'].hidden = true;
  // Modifiers first, in a fixed order, like the PC stores them.
  const ordered = [
    ...modifiers.filter((code) => codes.includes(code)),
    ...codes.filter((code) => !modifiers.includes(code)),
  ];
  const wasNew = !ready(button);
  keysTarget(button).keys = ordered.join('+');
  fillButtonForm();
  renderButtons();
  renderPreview();
  if (wasNew) renderGames();
  changed();
}

// Recording: every key pressed until all of them are released again.
function startCapture() {
  capture = { down: new Set(), all: [] };
  el['combo-error'].hidden = true;
  el.record.blur();
  showCombo();
}

function stopCapture() {
  if (!capture) return;
  capture = null;
  showCombo();
}

window.addEventListener('keydown', (event) => {
  if (!capture) return;
  event.preventDefault();
  event.stopPropagation();
  if (event.repeat || !event.code) return;
  capture.down.add(event.code);
  if (!capture.all.includes(event.code)) capture.all.push(event.code);
  showCombo();
}, true);

window.addEventListener('keyup', (event) => {
  if (!capture) return;
  event.preventDefault();
  event.stopPropagation();
  // A release of a key that went down before the recording began is not part of it.
  capture.down.delete(event.code);
  if (capture.down.size === 0 && capture.all.length) {
    const codes = capture.all;
    capture = null;
    setKeys(codes);
    showCombo();
  }
}, true);

window.addEventListener('blur', stopCapture);
// Whoever goes to a field means to type there: the keys are text, not a
// shortcut. This covers the fields of a dialog too.
document.addEventListener('focusin', (event) => {
  if (event.target.matches('input, select, textarea')) stopCapture();
});

function fillManual(target) {
  const codes = target?.keys ? target.keys.split('+') : [];
  for (const box of el.manual.querySelectorAll('input[data-mod]')) {
    const right = box.dataset.mod.replace('Left', 'Right');
    box.checked = codes.includes(box.dataset.mod) || codes.includes(right);
  }
  el['manual-key'].value = codes.find((code) => !modifiers.includes(code)) || '';
}

function manualChanged() {
  const codes = [...el.manual.querySelectorAll('input[data-mod]:checked')].map((box) => box.dataset.mod);
  if (el['manual-key'].value) codes.push(el['manual-key'].value);
  if (codes.length) setKeys(codes);
}

function setColor(color) {
  selectedButton().color = color;
  fillButtonForm();
  renderButtons();
  renderPreview();
  changed();
}

function buildColors() {
  const none = node('button');
  none.type = 'button';
  none.title = t('editor.noColor');
  none.setAttribute('aria-label', t('editor.noColor'));
  none.addEventListener('click', () => setColor(null));
  const swatches = COLORS.map((color) => {
    const swatch = node('button');
    swatch.type = 'button';
    swatch.dataset.color = color;
    swatch.style.setProperty('--color', color);
    swatch.setAttribute('aria-label', color);
    swatch.addEventListener('click', () => setColor(color));
    return swatch;
  });
  const custom = document.createElement('input');
  custom.type = 'color';
  custom.title = t('editor.customColor');
  custom.setAttribute('aria-label', t('editor.customColor'));
  custom.addEventListener('input', () => setColor(custom.value));
  el.colors.replaceChildren(none, ...swatches, custom);
}

// ---- pictures --------------------------------------------------------------

// The address carries the time of the file, as the PC told it: a picture that
// was replaced by one of the same name is fetched again.
const filePath = (panel, name) => {
  const version = versions[panel.id]?.[name];
  return `/panel-files/${panel.id}/${encodeURIComponent(name)}${version ? `?v=${version}` : ''}`;
};
const imageUrl = (panel, name) => `url("${filePath(panel, name)}")`;
// The sign of a button: of the library, or a file of the panel (it has a dot).
const signPath = (panel, sign) => (
  sign.includes('.') ? filePath(panel, sign) : `/shared/signs/${sign}.svg`
);

function showThumb(thumb, removeButton, panel, name) {
  thumb.style.backgroundImage = name ? imageUrl(panel, name) : '';
  thumb.classList.toggle('set', Boolean(name));
  removeButton.hidden = !name;
}

// A photo from a camera is far bigger than a button on a phone screen, so the
// page shrinks the picture and sends the small copy.
// `shape`: the picture becomes a sign, of which only the shape is taken.
async function shrink(file, maxSide = IMAGE_MAX_SIDE, shape = false) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    throw new Error(t('editor.imageError'));
  }
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const context = canvas.getContext('2d');
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  if (shape) {
    // Where the shape is: what is not clear. A picture without a clear
    // background has no shape (it would be a filled square), and one that is
    // clear all over has none either.
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
    let [left, top, right, bottom, clear] = [canvas.width, canvas.height, -1, -1, false];
    for (let y = 0; y < canvas.height; y += 1) {
      for (let x = 0; x < canvas.width; x += 1) {
        const alpha = data[(y * canvas.width + x) * 4 + 3];
        if (alpha < 128) clear = true;
        if (alpha > 8) {
          [left, top, right, bottom] = [Math.min(left, x), Math.min(top, y), Math.max(right, x), Math.max(bottom, y)];
        }
      }
    }
    if (!clear) throw new Error(t('editor.signOpaque'));
    if (right < 0) throw new Error(t('editor.signEmpty'));
    // The shape is drawn anew from the picture itself, with the margin the
    // signs of the program have: a tenth of its size on every side. So a sign
    // of one's own is as large on a button as theirs, whatever was around it.
    const [x, y] = [left / scale, top / scale];
    const [width, height] = [(right - left + 1) / scale, (bottom - top + 1) / scale];
    const fit = Math.min(1, maxSide / 1.2 / Math.max(width, height));
    const margin = Math.round(Math.max(width, height) * fit / 10);
    canvas.width = Math.max(1, Math.round(width * fit)) + 2 * margin;
    canvas.height = Math.max(1, Math.round(height * fit)) + 2 * margin;
    context.drawImage(
      bitmap, x, y, width, height, margin, margin, canvas.width - 2 * margin, canvas.height - 2 * margin,
    );
  }
  for (const type of ['image/webp', 'image/png']) {
    const blob = await new Promise((resolve) => { canvas.toBlob(resolve, type, 0.85); });
    if (blob && blob.type === type) return blob;
  }
  throw new Error(t('editor.imageError'));
}

// What gets the picture: 'cover', 'background', 'tile', the id of a button
// (its picture) or 'sign:' and the id of a button (its sign).
let fileTarget = null;

function chooseFile(target) {
  fileTarget = target;
  el.file.value = '';
  el.file.click();
}

async function fileChosen() {
  const [file] = el.file.files;
  const panel = currentPanel();
  if (!file || !panel) return;
  const side = fileTarget === 'background' ? BACKGROUND_MAX_SIDE : IMAGE_MAX_SIDE;
  const blob = await shrink(file, side, fileTarget.startsWith('sign:'));
  const response = await fetch(`/api/panels/${panel.id}/images`, {
    method: 'POST',
    body: blob,
    headers: { 'Content-Type': blob.type },
  });
  if (!response.ok) throw new Error(t('editor.imageError'));
  const { name } = await response.json();
  setPicture(panel, fileTarget, name);
}

function setPicture(panel, target, name) {
  if (['cover', 'background', 'tile'].includes(target)) {
    panel[target] = name;
  } else {
    const [id, field] = target.startsWith('sign:') ? [target.slice(5), 'sign'] : [target, 'image'];
    const button = panel.buttons.find((candidate) => candidate.id === id);
    if (!button) return;
    button[field] = name;
    if (!ready(button)) { // a draft: nothing to save yet
      renderAll();
      return;
    }
  }
  renderAll();
  dirty.add(panel.id);
  setSaveState('pending');
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, SAVE_DELAY_MS);
}

// ---- signs -----------------------------------------------------------------

let signGroups = null; // the signs that ship with the program, group by group
// As a search compares words: without capitals, and "ё" typed as "е" is the same letter.
const plain = (text) => text.toLowerCase().replaceAll('ё', 'е');

async function openSigns() {
  signGroups ??= await api('/shared/signs/index.json');
  const lang = currentLanguage();
  const chosen = selectedButton()?.sign;
  el['sign-groups'].replaceChildren(...signGroups.map((group) => {
    const section = node('section');
    const grid = node('div', 'sign-grid');
    for (const [name, texts] of Object.entries(group.signs)) {
      const choice = node('button');
      choice.type = 'button';
      choice.dataset.sign = name;
      // Found by its name and by the name of its group, in either language.
      choice.dataset.words = plain([texts.ru, texts.en, name, group.ru, group.en].join(' '));
      choice.setAttribute('aria-pressed', String(name === chosen));
      const shape = node('span', 'sign-shape');
      shape.style.setProperty('--sign', `url("/shared/signs/${name}.svg")`);
      choice.append(shape, node('span', '', texts[lang] || texts.en));
      grid.append(choice);
    }
    section.append(node('h3', '', group[lang] || group.en), grid);
    return section;
  }));
  el['sign-search'].value = '';
  el['sign-search'].placeholder = t('editor.signSearch');
  el['sign-search'].setAttribute('aria-label', t('editor.signSearch'));
  filterSigns();
  el['sign-dialog'].showModal();
  // The sign the button has is in sight, wherever in the list it stands.
  el['sign-groups'].scrollTop = 0;
  el['sign-groups'].querySelector('[aria-pressed="true"]')?.scrollIntoView({ block: 'center' });
}

// Shows the signs that have every word of the search, and the groups that have such signs.
function filterSigns() {
  const words = plain(el['sign-search'].value).split(/\s+/).filter(Boolean);
  let found = 0;
  for (const section of el['sign-groups'].children) {
    let shown = 0;
    for (const choice of section.querySelectorAll('button')) {
      choice.hidden = !words.every((word) => choice.dataset.words.includes(word));
      if (!choice.hidden) shown += 1;
    }
    section.hidden = shown === 0;
    found += shown;
  }
  el['sign-none'].hidden = found > 0;
}

// ---- preview ---------------------------------------------------------------

function renderPreview() {
  const panel = currentPanel();
  if (!panel) return;
  el['phone-name'].textContent = panel.name || 'Game Remote';
  el.phone.classList.toggle('wide', wide);
  showBackground(el.phone, panel.background ? filePath(panel, panel.background) : null);
  const names = screenNames(panel);
  el['preview-screens'].hidden = names.length < 2;
  renderTabs(el['preview-screens'], names, currentScreen(), showScreen);
  const buttons = screenButtons(panel);
  const shown = {
    columns: panel.columns,
    shape: panel.shape,
    tile: panel.tile ? filePath(panel, panel.tile) : null,
    sign_color: panel.sign_color,
    sign_glow: panel.sign_glow,
    buttons: buttons.map((button) => ({
      ...button,
      image: button.image ? filePath(panel, button.image) : null,
      sign: button.sign ? signPath(panel, button.sign) : null,
    })),
  };
  el['preview-empty'].hidden = shown.buttons.length > 0;
  el.preview.hidden = shown.buttons.length === 0;
  const nodes = renderGrid(el.preview, shown, { wide });
  nodes.forEach((buttonNode, index) => {
    const button = buttons[index];
    buttonNode.classList.toggle('selected', button.id === selectedId);
    buttonNode.classList.toggle('draft', !ready(button)); // not on the phone yet
    buttonNode.addEventListener('click', () => selectButton(button.id));
  });
}

function renderAll() {
  renderGames();
  fillGameForm();
  renderScreens();
  renderButtons();
  fillButtonForm();
  renderPreview();
}

// ---- phone connection, status ----------------------------------------------

function showQr() {
  el.qr.src = `/api/qr/${el.address.value}.svg?code=${pairing}`;
  el.qr.hidden = false;
}

async function loadLinks() {
  const data = await api('/api/links');
  links = data.links;
  pairing = data.pairing;
  const chosen = el.address.value;
  el.address.replaceChildren(...links.map((link, index) => {
    const option = node('option', '', `${link.host} — ${t(link.kind === 'name' ? 'editor.addressName' : 'editor.addressIp')}`);
    option.value = String(index);
    return option;
  }));
  el['no-address'].hidden = links.length > 0;
  el['address-row'].hidden = links.length < 2;
  el['copy-link'].hidden = !links.length;
  if (!links.length) {
    el.qr.hidden = true;
    return;
  }
  if (chosen && Number(chosen) < links.length) el.address.value = chosen;
  showQr();
}

// A paired device comes back by itself, so with one in the list the QR code
// only takes space and folds away.
function renderConnect() {
  el.phones.textContent = phones ? t('editor.phones', { n: phones }) : t('editor.waiting');
  el.phones.classList.toggle('waiting', !phones);
  el['show-qr'].hidden = !devices.length;
  // Whoever closed the remote on a paired phone need not pair it again.
  el['reopen-hint'].hidden = !devices.length;
  el['show-qr'].textContent = t(showQrAnyway ? 'editor.hideQr' : 'editor.showQr');
  el['connect-body'].hidden = devices.length > 0 && !showQrAnyway;
  renderDevices();
}

function lastSeen(device) {
  if (device.online) return t('editor.deviceOnline');
  if (!device.last_seen) return '';
  const when = new Date(device.last_seen * 1000).toLocaleString(currentLanguage(), {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  });
  return t('editor.deviceSeen', { when });
}

function renderDevices() {
  if (renaming) return; // do not take the field away from under the user's hands
  el['device-list'].replaceChildren(...devices.map((device) => {
    const li = node('li', device.online ? 'online' : '');
    li.dataset.device = device.id;
    const name = node('button', 'device-name', device.name);
    name.type = 'button';
    name.title = t('editor.renameDevice');
    name.addEventListener('click', () => startRename(device, name));
    const remove = node('button', 'quiet danger remove', '✕');
    remove.type = 'button';
    remove.title = t('editor.removeDevice');
    remove.setAttribute('aria-label', t('editor.removeDevice'));
    remove.addEventListener('click', report(() => removeDevice(device)));
    li.append(node('span', 'dot'), name, remove, node('span', 'seen', lastSeen(device)));
    return li;
  }));
}

function startRename(device, nameButton) {
  renaming = device.id;
  const input = document.createElement('input');
  input.type = 'text';
  input.maxLength = 40;
  input.value = device.name;
  let done = false;
  const finish = report(async (keep) => {
    if (done) return;
    done = true;
    renaming = null;
    const name = input.value.trim();
    if (keep && name && name !== device.name) {
      devices = (await api(`/api/devices/${device.id}`, { method: 'PUT', body: { name } })).devices;
    }
    renderDevices();
  });
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') finish(true);
    if (event.key === 'Escape') finish(false);
  });
  input.addEventListener('blur', () => finish(true));
  nameButton.replaceWith(input);
  input.focus();
  input.select();
}

async function removeDevice(device) {
  if (!window.confirm(t('editor.confirmRemoveDevice', { name: device.name }))) return;
  devices = (await api(`/api/devices/${device.id}`, { method: 'DELETE' })).devices;
  renderConnect();
}

async function copyLink() {
  const link = links[Number(el.address.value)] || links[0];
  if (!link) return;
  await navigator.clipboard.writeText(link.url);
  el['copy-link'].textContent = t('editor.copied');
  setTimeout(() => { el['copy-link'].textContent = t('editor.copyLink'); }, 2000);
}

function renderStatus(status) {
  el.offline.hidden = true;
  el.fake.hidden = !status.fake_input;
  el.version.textContent = `Game Remote ${status.version}`;
  el.update.hidden = !status.update;
  el['update-text'].textContent = status.update ? t('editor.update', { version: status.update }) : '';
  // The box follows the PC: the setting may have been changed in another window.
  if (!savingCheck) el['check-updates'].checked = status.check_updates;
  showAutostart(status.autostart);
  phones = status.phones;
  devices = status.devices;
  renderConnect();
  // The code inside the QR link was used or grew old: draw the new one.
  if (status.pairing !== pairing) loadLinks().catch(() => {});

  el.recent.replaceChildren(...status.recent.slice(0, 6).map((press) => {
    const what = node('span', '', `${press.panel} · ${press.button}`);
    what.append(node('span', 'keys', press.voice ? `${press.keys} · ${t('editor.byVoice')}` : press.keys));
    const sent = t(press.light ? 'editor.lightOnly' : 'editor.sent');
    // A macro that began and was ended by the PC is not a press that was refused.
    const refused = t(press.stopped ? 'editor.stopped' : 'editor.rejected');
    const result = press.ok ? sent : `${refused}: ${t(`reason.${press.reason}`)}`;
    const li = node('li', press.ok ? '' : 'rejected');
    li.append(what, node('span', 'result', result));
    return li;
  }));
  if (!status.recent.length) el.recent.append(node('li', 'empty', t('editor.noRecent')));
  showVoice(status.voice);

  // The panel files changed without this page: someone edited them by hand.
  if (status.revision !== revision && !dirty.size && !saving) loadPanels().catch(() => {});
}

// ---- the voice --------------------------------------------------------------

// What the voice does now, as the PC tells it: whether it listens, how the
// model comes, and what was heard last.
function showVoice(voice) {
  const megabytes = (bytes) => Math.round(bytes / 1048576);
  const { state, model } = voice;
  voiceHears = ['ready', 'listening'].includes(state);
  showVoiceCheck();
  el['voice-body'].hidden = state === 'off';
  const calm = ['no_model', 'fetching', 'starting'].includes(state);
  el['voice-state'].className = calm ? 'waiting' : (['no_microphone', 'failed'].includes(state) ? 'bad' : '');
  el['voice-state'].textContent = t(`voiceState.${state}`, {
    detail: voice.detail, got: megabytes(model.fetched), size: megabytes(model.size),
  });
  el['voice-model'].hidden = !['no_model', 'fetching'].includes(state);
  el['voice-fetch'].disabled = state === 'fetching';
  const why = state === 'no_model' && voice.detail ? ` ${t('editor.voiceNoModel', { detail: voice.detail })}` : '';
  el['voice-model-text'].textContent = t('editor.voiceModel', { size: megabytes(model.size), from: model.from }) + why;
  const last = voice.last;
  el['voice-last'].hidden = !last;
  if (!last) return;
  const [panelId, buttonId] = last.button || [];
  const button = panels.find((panel) => panel.id === panelId)?.buttons.find((one) => one.id === buttonId);
  let outcome = t('editor.voiceNothing');
  if (!last.game) outcome = t('editor.voiceNoGame');
  else if (button) {
    const why = last.reason === 'stopped' ? t('editor.stopped') : last.reason && t(`reason.${last.reason}`);
    outcome = why ? `${button.label || button.id}: ${why}` : (button.label || button.id);
  }
  el['voice-last'].textContent = t('editor.voiceHeard', { text: last.text || '…', outcome });
}

// The choices of the voice: the key to hold while speaking, and the microphone.
async function loadVoice() {
  const [offered, chosen] = await Promise.all([api('/api/voice'), api('/api/settings')]);
  const option = (value, text) => { const one = node('option', '', text); one.value = value; return one; };
  // The device that is chosen stays in its list while it is turned off: it
  // is used again as soon as it is there.
  const devices = (there, ours) => [
    option('', t('editor.voiceMicrophoneDefault')),
    ...there.map((name) => option(name, name)),
    ...(ours && !there.includes(ours) ? [option(ours, t('editor.voiceAway', { name: ours }))] : []),
  ];
  el['voice-key'].replaceChildren(...offered.keys.map((key) => option(key, t(`voiceKey.${key}`))));
  el['voice-microphone'].replaceChildren(...devices(offered.microphones, chosen.voice_microphone));
  el['voice-speaker'].replaceChildren(...devices(offered.speakers, chosen.voice_speaker));
  el['voice-on'].checked = chosen.voice;
  el['voice-key'].value = chosen.voice_key;
  el['voice-microphone'].value = chosen.voice_microphone;
  el['voice-answer'].value = chosen.voice_reply;
  el['voice-speaker'].value = chosen.voice_speaker;
  showVoice(offered);
}

async function chooseVoice(body) {
  await api('/api/settings', { method: 'PUT', body });
  await refresh();
}

async function refresh() {
  try {
    renderStatus(await api('/api/status'));
  } catch {
    el.offline.hidden = false;
  }
}

// ---- wiring ----------------------------------------------------------------

// What an action could not do is said where the state of the save is, in its
// own words: "not saved" would be untrue, the edits are on the PC.
function report(action) {
  return (...args) => Promise.resolve(action(...args)).catch((error) => {
    el['save-state'].className = 'error';
    el['save-state'].textContent = error.message;
  });
}

// An import that failed says so where the user looks: in the window of the
// catalogue while it is open, else where a save says how it went.
function reportImport(action) {
  return (...args) => Promise.resolve(action(...args)).catch((error) => {
    if (el['catalogue-dialog'].open) {
      catalogueSays(error.message, true);
      return;
    }
    el['save-state'].className = 'error';
    el['save-state'].textContent = error.message;
  });
}

el['add-game'].addEventListener('click', report(addGame));
el['activate-set'].addEventListener('click', report(activateSet));
el['delete-game'].addEventListener('click', report(deleteGame));
el['export-set'].addEventListener('click', askExportLanguage);
el['export-dialog'].addEventListener('close', report(exportSet));
el['import-set'].addEventListener('click', () => {
  el['set-file'].value = '';
  el['set-file'].click();
});
el['set-file'].addEventListener('change', reportImport(() => {
  const [file] = el['set-file'].files;
  if (!file) return null;
  importAnswers = { sameName: 'ask', macros: 'ask' }; // a new file: nothing is answered yet
  importing = {
    send: (query) => fetch(`/api/sets?${query}`, {
      method: 'POST',
      body: file,
      headers: { 'Content-Type': 'application/zip' },
    }),
    busy: () => {},
  };
  return importSet();
}));
el['open-catalogue'].addEventListener('click', report(openCatalogue));
el['catalogue-close'].addEventListener('click', () => el['catalogue-dialog'].close());
el['same-dialog'].addEventListener('close', reportImport(() => {
  const answer = el['same-dialog'].returnValue;
  return answer === 'add' || answer === 'replace' ? importSet({ sameName: answer }) : null;
}));
el['macros-dialog'].addEventListener('close', reportImport(() => (
  el['macros-dialog'].returnValue === 'allow' ? importSet({ macros: 'allow' }) : null
)));
el['game-name'].addEventListener('input', () => {
  currentPanel().name = el['game-name'].value;
  renderGames();
  renderPreview();
  changed();
});
el['game-about'].addEventListener('input', () => {
  currentPanel().about = el['game-about'].value;
  changed();
});
// The PC keeps a description as one paragraph. When the typing is over the
// field shows it so, and not the breaks of lines that are not kept.
el['game-about'].addEventListener('change', () => {
  const panel = currentPanel();
  if (!panel) return;
  panel.about = el['game-about'].value.replace(/\s+/g, ' ').trim();
  el['game-about'].value = panel.about;
});
el['columns-less'].addEventListener('click', () => changeColumns(-1));
el['columns-more'].addEventListener('click', () => changeColumns(1));
el['add-button'].addEventListener('click', addButton);
el['add-screen'].addEventListener('click', addScreen);
el['delete-screen'].addEventListener('click', deleteScreen);
el['screen-name'].addEventListener('input', () => {
  currentPanel().screens[currentScreen()] = el['screen-name'].value;
  renderScreens();
  fillButtonForm();
  renderPreview();
  changed();
});
el['button-screen'].addEventListener('change', () => {
  const button = selectedButton();
  button.screen = Number(el['button-screen'].value);
  screen = button.screen; // follow the button to its new screen
  renderAll();
  if (ready(button)) changed();
});
// The cells a button takes, across and down: from one to MAX_SPAN of each.
for (const side of el['button-size'].querySelectorAll('.segmented')) {
  for (let cells = 1; cells <= MAX_SPAN; cells += 1) {
    const choice = node('button', '', String(cells));
    choice.type = 'button';
    choice.addEventListener('click', () => {
      const button = selectedButton();
      button[side.dataset.side] = cells;
      fillButtonForm();
      renderPreview();
      if (ready(button)) changed();
    });
    side.append(choice);
  }
}
el['button-label'].addEventListener('input', () => {
  const button = selectedButton();
  button.label = el['button-label'].value;
  renderButtons();
  renderPreview();
  if (ready(button)) changed();
});
el.record.addEventListener('click', () => (capture ? stopCapture() : startCapture()));
for (const choice of el['button-type'].children) {
  choice.addEventListener('click', () => {
    const button = selectedButton();
    const kind = choice.dataset.type;
    stopCapture();
    // The keys go along: they become the first step of a new macro, and a
    // macro that turns into another button leaves it the keys of its first step.
    if (kind === 'macro' && !(button.steps || []).length) {
      button.steps = [{ keys: button.keys || '', hold: null, wait: 0 }];
    }
    if (kind !== 'macro' && button.type === 'macro') {
      button.keys = button.steps.find((step) => step.keys)?.keys || button.keys || '';
    }
    button.type = kind;
    stepIndex = 0;
    fillButtonForm();
    renderButtons();
    renderPreview();
    if (ready(button)) changed();
  });
}
el['add-step'].addEventListener('click', addStep);
for (const [id, field] of VOICE_FIELDS) {
  el[id].addEventListener('input', () => {
    const button = selectedButton();
    button[field] = el[id].value;
    fillVoice(button);
    if (ready(button)) changed();
  });
}
el['toggle-on'].addEventListener('change', () => {
  const button = selectedButton();
  button.on = el['toggle-on'].checked;
  renderPreview();
  if (ready(button)) changed();
});
for (const box of el.manual.querySelectorAll('input[data-mod]')) box.addEventListener('change', manualChanged);
el['manual-key'].addEventListener('change', manualChanged);
el['duplicate-button'].addEventListener('click', duplicateButton);
el['delete-button'].addEventListener('click', deleteButton);
el['cover-choose'].addEventListener('click', () => chooseFile('cover'));
el['cover-remove'].addEventListener('click', () => setPicture(currentPanel(), 'cover', null));
el['background-choose'].addEventListener('click', () => chooseFile('background'));
el['background-remove'].addEventListener('click', () => setPicture(currentPanel(), 'background', null));
for (const choice of el.shape.children) {
  choice.addEventListener('click', () => {
    currentPanel().shape = choice.dataset.shape;
    fillGameForm();
    renderPreview();
    changed();
  });
}
el['image-choose'].addEventListener('click', () => chooseFile(selectedId));
el['image-remove'].addEventListener('click', () => setPicture(currentPanel(), selectedId, null));
el['tile-choose'].addEventListener('click', () => chooseFile('tile'));
el['tile-remove'].addEventListener('click', () => setPicture(currentPanel(), 'tile', null));
el['sign-color'].addEventListener('input', () => {
  currentPanel().sign_color = el['sign-color'].value === '#ffffff' ? null : el['sign-color'].value;
  renderPreview();
  changed();
});
const setGlow = () => {
  el['sign-glow'].disabled = !el['sign-glow-on'].checked;
  currentPanel().sign_glow = el['sign-glow-on'].checked ? el['sign-glow'].value : null;
  renderPreview();
  changed();
};
el['sign-glow-on'].addEventListener('change', setGlow);
el['sign-glow'].addEventListener('input', setGlow);
el['sign-choose'].addEventListener('click', report(openSigns));
el['sign-own'].addEventListener('click', () => chooseFile(`sign:${selectedId}`));
el['sign-remove'].addEventListener('click', () => setPicture(currentPanel(), `sign:${selectedId}`, null));
el['sign-search'].addEventListener('input', filterSigns);
el['sign-cancel'].addEventListener('click', () => el['sign-dialog'].close());
el['sign-groups'].addEventListener('click', (event) => {
  const choice = event.target.closest('button[data-sign]');
  if (!choice) return;
  el['sign-dialog'].close();
  setPicture(currentPanel(), `sign:${selectedId}`, choice.dataset.sign);
});
el.file.addEventListener('change', report(fileChosen));
el.language.addEventListener('change', report(async () => {
  const saved = await api('/api/settings', { method: 'PUT', body: { language: el.language.value } });
  useLanguage(saved.language);
}));
// null: this copy of the program cannot be started by Windows, so the box
// is not offered. Else the box shows what Windows has.
function showAutostart(on) {
  el['autostart-field'].hidden = on === null || on === undefined;
  if (!savingAutostart) el.autostart.checked = Boolean(on);
}

el.autostart.addEventListener('change', report(async () => {
  const body = { autostart: el.autostart.checked };
  savingAutostart = true; // an answer of the PC from before the click does not undo it
  try {
    el.autostart.checked = Boolean((await api('/api/settings', { method: 'PUT', body })).autostart);
  } catch (error) {
    el.autostart.checked = !body.autostart; // not taken: the box shows what Windows has
    throw error;
  } finally {
    savingAutostart = false;
  }
}));
el['check-updates'].addEventListener('change', report(async () => {
  const body = { check_updates: el['check-updates'].checked };
  savingCheck = true; // an answer of the PC from before the click does not undo it
  try {
    el['check-updates'].checked = (await api('/api/settings', { method: 'PUT', body })).check_updates;
  } catch (error) {
    el['check-updates'].checked = !body.check_updates; // not saved: the box shows what the PC has
    throw error;
  } finally {
    savingCheck = false;
  }
  refresh();
}));
el['window-choose'].addEventListener('click', report(chooseWindow));
el['window-remove'].addEventListener('click', () => setWindow(null));
el['copy-link'].addEventListener('click', report(copyLink));
el.rotate.addEventListener('click', () => { wide = !wide; renderPreview(); });
el.address.addEventListener('change', showQr);
el['show-qr'].addEventListener('click', () => { showQrAnyway = !showQrAnyway; renderConnect(); });
el['voice-check-start'].addEventListener('click', report(startCheck));
el['voice-check-stop'].addEventListener('click', report(stopCheck));
el['voice-on'].addEventListener('change', report(() => chooseVoice({ voice: el['voice-on'].checked })));
el['voice-key'].addEventListener('change', report(() => chooseVoice({ voice_key: el['voice-key'].value })));
el['voice-answer'].addEventListener('change', report(() => chooseVoice({ voice_reply: el['voice-answer'].value })));
el['voice-speaker'].addEventListener('change', report(() => chooseVoice({ voice_speaker: el['voice-speaker'].value })));
el['voice-microphone'].addEventListener('change', report(() => (
  chooseVoice({ voice_microphone: el['voice-microphone'].value })
)));
el['voice-fetch'].addEventListener('click', report(async () => {
  showVoice(await api('/api/voice/model', { method: 'POST' }));
}));
el['open-folder'].addEventListener('click', report(() => api('/api/open-panels-folder', { method: 'POST' })));
el.release.addEventListener('click', report(() => api('/api/release-keys', { method: 'POST' }).then(refresh)));
el.quit.addEventListener('click', () => api('/api/quit', { method: 'POST' }).then(refresh, refresh));
// Each tab owns its own drafts. A keepalive request can be refused, cancelled,
// or too large to send. Leave a copy until a save is confirmed or discarded.
function forgetDraft(id) {
  const key = draftKeys.get(id);
  if (!key) return;
  try { localStorage.removeItem(key); } catch { /* storage disabled */ }
  draftKeys.delete(id);
}

function keepDraft(panel) {
  const key = draftKeys.get(panel.id) || DRAFT_PREFIX + newSaveId();
  const draft = { panel, version: panelVersions.get(panel.id), base: bases.get(panel.id) };
  try {
    localStorage.setItem(key, JSON.stringify(draft));
    draftKeys.set(panel.id, key);
  } catch { /* still attempt the keepalive write */ }
}

async function recoverDrafts() {
  let keys;
  try { keys = Object.keys(localStorage).filter((key) => key.startsWith(DRAFT_PREFIX)); }
  catch { return; }
  for (const key of keys) {
    let draft;
    try { draft = JSON.parse(localStorage.getItem(key)); } catch { continue; }
    const panel = draft?.panel;
    if (!panel || typeof draft.version !== 'string' || dirty.has(panel.id)) continue;
    const index = panels.findIndex((p) => p.id === panel.id);
    if (index < 0) continue; // never recreate a removed game
    try {
      if (JSON.stringify(forFile(panels[index])) === JSON.stringify(forFile(panel))) {
        localStorage.removeItem(key); // the last write arrived after the tab closed
        continue;
      }
    } catch { continue; }
    const dialog = el['recover-dialog'];
    el['recover-text'].textContent = t('editor.recover', { name: panel.name, id: panel.id });
    dialog.returnValue = 'later';
    const closed = new Promise((resolve) => dialog.addEventListener('close', resolve, { once: true }));
    dialog.showModal();
    await closed;
    if (dialog.returnValue === 'discard') {
      try { localStorage.removeItem(key); } catch { /* storage disabled */ }
    } else if (dialog.returnValue === 'restore') {
      // Use the original version: an intervening edit still needs confirmation.
      // But a file that is still what the draft began from has no other edit to
      // ask about, though the program has given it a new version since.
      draftKeys.set(panel.id, key);
      const untouched = draft.base === JSON.stringify(forFile(panels[index]));
      if (!untouched) panelVersions.set(panel.id, draft.version);
      panels[index] = panel;
      selectPanel(panel.id);
      renderAll();
      dirty.add(panel.id);
      await save();
    }
  }
}

window.addEventListener('pagehide', () => {
  for (const id of new Set([...dirty, ...pending.keys()])) {
    const panel = panels.find((candidate) => candidate.id === id);
    if (!panel) continue;
    keepDraft(panel);
    if (!panel.name.trim()) continue;
    const headers = matchPanel(id);
    // Either this request wins the race, or it follows this tab's own PUT.
    // Any other tab's save invalidates both tags.
    if (pending.has(id)) headers['If-Match'] += `, "save-${pending.get(id)}"`;
    fetch(`/api/panels/${id}`, {
      method: 'PUT',
      keepalive: true,
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify(forFile(panel)),
    }).then((response) => {
      if (response.ok) forgetDraft(id);
    }).catch(() => {}); // offer the draft next time
  }
});

function useLanguage(language) {
  setLanguage(language);
  el.language.value = language;
  applyTexts();
  buildColors();
  if (panels.length || Object.keys(panelErrors).length) renderAll();
  renderConnect();
  loadLinks().catch(() => {});
  loadVoice().catch(() => {}); // its lists are made of words of the language
  refresh();
}

async function start() {
  try {
    const chosen = await api('/api/settings');
    setLanguage(chosen.language);
    el.language.value = chosen.language;
    el['check-updates'].checked = chosen.check_updates;
    showAutostart(chosen.autostart);
  } catch { /* keep the browser's language */ }
  applyTexts();
  loadVoice().catch(() => {});
  buildColors();
  const keys = await api('/api/keys');
  keyLabels = new Map(keys.keys.map((key) => [key.code, key.label]));
  modifiers = keys.modifiers;
  const empty = node('option', '', '—');
  empty.value = '';
  el['manual-key'].replaceChildren(empty, ...keys.keys.filter((key) => !key.modifier).map((key) => {
    const option = node('option', '', key.label);
    option.value = key.code;
    return option;
  }));
  await loadPanels();
  await recoverDrafts();
  loadLinks().catch(() => {});
  refresh();
  setInterval(refresh, 1500);
  setInterval(() => loadLinks().catch(() => {}), 15000);
}

start().catch(() => { el.offline.hidden = false; });
