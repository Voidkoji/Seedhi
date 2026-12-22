import icons from './icons.js';
import { openPdf, closePdf, extract, extractive, previewOf, paintPage } from './pdf.js';
const $ = (s) => document.querySelector(s),
  root = $('#root'),
  modal = $('#modal'),
  msg = $('#message');
const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const icon = (id, n = 18) =>
  '<svg aria-hidden="true" width="' +
  n +
  '" height="' +
  n +
  '" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" fill="none">' +
  icons[id] +
  '</svg>';
const btn = (id, label, ic = '', cls = 'primary', extra = '') =>
  '<button type="button" data-act="' +
  esc(id) +
  '" class="' +
  cls +
  '" ' +
  extra +
  '>' +
  (ic ? icon(ic) : '') +
  label +
  '</button>';
let identity,
  remember = true;
function makeId() {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return {
    session_id: crypto.randomUUID(),
    token: Array.from(bytes, (n) => n.toString(16).padStart(2, '0')).join(''),
  };
}
const storageKey = 'seedhi-dc-v1';
function resetIdentity(fresh = false) {
  try {
    identity = !fresh && JSON.parse(localStorage.getItem(storageKey));
    if (!identity?.session_id || !identity?.token) identity = makeId();
    localStorage.setItem(storageKey, JSON.stringify(identity));
  } catch {
    remember = false;
    identity = makeId();
  }
}
let state = {},
  page = 'home',
  busy = false,
  ai = false,
  speech = null,
  voiceOK = false,
  toastTimer;
let doc = null,
  rows = [],
  draftPages = null,
  from = 1,
  to = 1,
  scan = false,
  guide = null,
  view = 'notes',
  task = null,
  history = {},
  input = '',
  studyTab = 'upload';
const labels = {
  language_gap: 'Likely language gap',
  concept_gap: 'Possible concept gap',
  misconception: 'Possible misconception',
  uncertain: 'No label this time',
  mixed: 'Language and concept support',
  complete: 'Both ideas found',
};
// What a student can say about their own answer.
const ownWords = {
  language_gap: 'I knew the idea. The English was the problem.',
  concept_gap: 'I did not know the idea yet.',
  misconception: 'I had the wrong idea.',
  mixed: 'A bit of both.',
  complete: 'My answer already had both ideas.',
  uncertain: 'I am not sure.',
};
const headlines = {
  language_gap: 'The idea is clear in Hindi. The English needs work.',
  concept_gap: 'A key idea is still missing.',
  misconception: 'Something here does not match the lesson.',
  uncertain: 'Seedhi could not tell this time.',
  mixed: 'Part of this is the English, part is the idea.',
  complete: 'You explained both ideas.',
};
const tips = {
  language_gap: 'Your Hindi answer had the idea your English answer missed. Use the words below to say it in English.',
  concept_gap: 'The idea was missing in both answers. Read the hint, then try again.',
  misconception: 'One statement goes against the lesson. Read the hint, then try again.',
  uncertain: 'Look at what Seedhi found below, and tell us if it is right.',
  mixed: 'Your Hindi answer had one idea. Another idea is missing in both answers.',
  complete: 'Try the next question to use the same idea in a new situation.',
};
const correctedTips = {
  language_gap: 'You said the idea is clear but the English needs work. Use the words below to say it in English.',
  concept_gap: 'You said an idea is missing. Read the hint, then try again.',
  misconception: 'You said something does not match the lesson. Read the hint, then try again.',
  uncertain: 'You said it is unclear. Compare your answer with the ideas below.',
  mixed: 'You said it is partly the English and partly the idea. Start with the English words below.',
  complete: 'You said both ideas are there.',
};
// Why there is no label. The server sends the real reason with the result.
const withheld = {
  checks: 'Seedhi checks every answer twice. This time the two checks did not agree, so it gives no label. See what each check found below.',
  conflict: 'Your English and Hindi answers say different things, so Seedhi cannot tell which one you mean. Compare them with the lesson below.',
  unclear: 'The wording was not clear enough for a label, even after a second try. Compare your answer with the ideas below.',
  language: 'You answered the Hindi step in English, so Seedhi cannot compare your two languages. See which ideas it found below.',
  instruction: 'Part of your answer looked like an instruction to the checker, so Seedhi gives no label.',
  why: 'Your English answer had both ideas, but the reason did not come through in the extra question.',
};
const statuses = { present: 'Found', absent: 'Missing', contradicted: 'Does not match', ambiguous: 'Unclear' };
const stageNames = { english: 'English', focus: 'English, when asked', hindi: 'Hindi', rewrite: 'Rewrite' };
const dcLevels = ['Compare', 'Use Ohm’s law', 'Change the circuit'];
// Roman Hindi and Devanagari are different scripts for a screen reader.
const hindiTag = (text) => (/[\u0900-\u097F]/.test(text || '') ? 'hi' : 'hi-Latn');
const supportNames = {
  frame: 'English sentence frames',
  example: 'Worked examples',
  hindi: 'Explanations in Hindi',
  contrast: 'Comparing right and wrong ideas',
};
const engineNames = { gemini: 'AI check', local: 'Offline check' };
const AI_CONSENT = 'Use AI checks. I am 18 or older, and I agree that my answers are sent to Google Gemini.';
const THEMES = {
  paper: { name: 'Light', icon: 'Sun', color: '#f7f6f1' },
  midnight: { name: 'Dark', icon: 'Moon', color: '#0d1211' },
  sepia: { name: 'Sepia', icon: 'Coffee', color: '#f3ebdc' },
};
const themeKey = 'seedhi-theme';
const theme = () => (THEMES[document.documentElement.dataset.theme] ? document.documentElement.dataset.theme : 'paper');
function themeButton() {
  const t = THEMES[theme()];
  return btn('theme:next', '', t.icon, 'square themeBtn', 'aria-label="Theme: ' + t.name + '. Switch theme" title="Theme: ' + t.name + '"');
}
function setTheme(t, save = true) {
  if (!THEMES[t]) return;
  document.documentElement.dataset.theme = t;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', THEMES[t].color);
  if (save)
    try {
      localStorage.setItem(themeKey, t);
    } catch {
      /* The choice still applies to this page. */
    }
  for (const b of document.querySelectorAll('.themeBtn')) {
    b.innerHTML = icon(THEMES[t].icon);
    b.setAttribute('aria-label', 'Theme: ' + THEMES[t].name + '. Switch theme');
    b.title = 'Theme: ' + THEMES[t].name;
  }
  for (const b of document.querySelectorAll('[data-act^="theme:"].seg'))
    b.setAttribute('aria-pressed', String(b.dataset.act === 'theme:' + t));
}
try {
  const system = window.matchMedia('(prefers-color-scheme: dark)');
  system.addEventListener('change', (e) => {
    let saved = null;
    try {
      saved = localStorage.getItem(themeKey);
    } catch {
      /* Follow the system instead. */
    }
    if (!THEMES[saved]) setTheme(e.matches ? 'midnight' : 'paper', false);
  });
} catch {
  /* Older browsers keep the theme chosen at load. */
}
const aiKey = 'seedhi-ai';
function setAi(on) {
  ai = on;
  try {
    if (on) sessionStorage.setItem(aiKey, '1');
    else sessionStorage.removeItem(aiKey);
  } catch {
    /* The choice still applies until this page is closed. */
  }
}
const endpoint = document.querySelector('meta[name="api-base"]')?.content || '';
function notice(s) {
  const box = modal.open ? $('#modalMessage') : msg;
  box.textContent = s;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    box.hidden = true;
  }, 6500);
}
function popup(title, html) {
  modal.classList.remove('drawer', 'enlarge');
  modal.innerHTML =
    '<div class="row split"><h2 id="modalTitle">' +
    esc(title) +
    '</h2>' +
    btn('close', '', 'X', 'square', 'aria-label="Close"') +
    '</div>' +
    html +
    '<p id="modalMessage" role="alert" hidden></p>';
  if (!modal.open) modal.showModal();
}
function confirm(title, description, act, label) {
  popup(
    title,
    '<p>' +
      esc(description) +
      '</p><div class="actions">' +
      btn('close', 'Cancel', '', 'outline') +
      btn(act, label) +
      '</div>',
  );
}
async function api(path, body = null, method = body ? 'POST' : 'GET') {
  const headers = { 'X-Session-ID': identity.session_id, Authorization: 'Bearer ' + identity.token };
  if (body) headers['Content-Type'] = 'application/json';
  let res;
  try {
    res = await fetch(endpoint + '/api/' + path, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(75000),
      cache: 'no-store',
      redirect: 'error',
    });
  } catch {
    throw Error('Seedhi could not reach its server. Check the launcher and try again.');
  }
  if (path.endsWith('.csv') && res.ok) return res.blob();
  const d = await res.json().catch(() => ({}));
  if (!res.ok)
    throw Error(
      (d.error || 'Something went wrong. Refresh the page and try again.') +
        (d.retry_after ? ' You can try again in about ' + Math.max(1, Math.ceil(d.retry_after)) + ' seconds.' : ''),
    );
  return d;
}
async function reload() {
  state = await api('state');
}
function closeMic() {
  if (speech) {
    const old = speech;
    speech = null;
    old.abort();
    const button = $('[data-act="voice"]');
    if (button) button.innerHTML = icon('Mic') + 'Speak';
    if ($('#submit')) $('#submit').disabled = !input.trim();
    if ($('#micstatus')) $('#micstatus').textContent = '';
  }
}
const navItems = [
  ['home', 'Practice', 'BookOpen'],
  ['progress', 'My progress', 'ChartNoAxesColumn', 'Progress'],
  ['pilot', 'Pilot study', 'FlaskConical', 'Pilot'],
];
function here() {
  return task ? (task.period ? 'pilot' : 'home') : page;
}
function header() {
  const at = here();
  return `${btn('skipNav', 'Skip to the main content', '', 'skipNav')}<header><div class="wrap top"><button type="button" class="brand" data-act="nav:home" aria-label="Seedhi home"><img width="36" height="36" src="/mark.svg" alt="">seedhi<span>.</span></button>
 <nav class="topnav" aria-label="Main">${navItems.map(([id, name, ic]) => btn('nav:' + id, name, ic, 'nav ' + (at === id ? 'selected' : ''), at === id ? 'aria-current="page"' : '')).join('')}</nav>
 <div class="row controls">${themeButton()}${btn(
   'settings',
   '<span class="sessionIcon">' +
     icon('ShieldCheck', 17) +
     '<i class="' +
     (ai ? 'on' : '') +
     '"></i></span><span class="sessionText"><b>Anonymous</b> <small>' +
     (ai ? 'AI checks on' : 'Offline checks') +
     '</small></span>' +
     icon('ChevronDown', 15),
   '',
   'session',
   'aria-haspopup="dialog" aria-label="Anonymous ' + (ai ? 'AI checks on' : 'Offline checks') + '. Open settings"',
 )}</div></div></header>`;
}
function tabbar() {
  const at = here();
  return `<nav class="tabbar" aria-label="Main">${navItems.map(([id, name, ic, short]) => btn('nav:' + id, '<span>' + (short || name) + '</span>', ic, 'tab ' + (at === id ? 'selected' : ''), at === id ? 'aria-current="page"' : '')).join('')}</nav>`;
}
function heading(title, sub = '', action = '') {
  return (
    '<div class="heading"><div><h1 tabindex="-1">' +
    esc(title) +
    '</h1>' +
    (sub ? '<p>' + esc(sub) + '</p>' : '') +
    '</div>' +
    action +
    '</div>'
  );
}
const checkbox = (id, text, checked = false) =>
  '<label class="check"><input type="checkbox" id="' +
  id +
  '" ' +
  (checked ? 'checked' : '') +
  '>' +
  esc(text) +
  '</label>';
function privacy() {
  const google = !state.ai_enabled
    ? 'AI checks are not set up on this site, so nothing is sent to Google.'
    : 'If you turn on AI checks, your answer, the question and the lesson text are sent to Google Gemini. ' +
      (state.ai_paid
        ? 'This site uses a paid Gemini account. Google does not use your answers to improve its products, but keeps them for a limited time to look for misuse.'
        : 'This site uses the free Gemini service. Google may use your answers to improve its products, and people at Google may read them.') +
      ' Seedhi cannot delete what Google keeps.';
  return `<div class="privacy"><p><b>What Seedhi keeps.</b> Which ideas were found in your answers, and what you studied. Nothing with your name on it. It is deleted after 30 days without use. Guides made from a PDF are deleted after 24 hours, or 7 days if you choose.</p>
<p><b>What Seedhi does not keep.</b> What you type or say. The one exception is the pilot study: answers you choose to share are kept for 14 days so that a teacher can check Seedhi’s work.</p>
<p><b>What the team sees.</b> Totals for each question, such as how many answers got each label. Never whose they are.</p>
<p><b>AI checks.</b> ${esc(google)} Do not type your name or other personal details.</p>
<p><b>Speaking.</b> If you use the microphone, your browser may send the sound to its own speech service.</p></div>`;
}
function howOften() {
  const lines = Object.entries(state.accuracy || {}).map(
    ([k, t]) =>
      '<p><b>' +
      (k === 'gemini' ? 'AI check' : 'Offline check') +
      '.</b> On ' +
      t.answers +
      ' test answers it read ' +
      t.ideas_right +
      ' of ' +
      t.ideas +
      ' ideas correctly. It missed ' +
      t.missed +
      ' of the ' +
      t.shown +
      ' ideas that were there, and gave credit for ' +
      t.false_credit +
      ' ideas that were not.</p>',
  );
  return lines.length
    ? '<details><summary>How often is it wrong?</summary>' +
        lines.join('') +
        '<p>These test answers were written and labelled while Seedhi was being built, so expect more mistakes on real ones. Always compare with the lesson.</p></details>'
    : '';
}
function settings() {
  popup(
    'Your session',
    '<div class="sessionCard"><span class="tile">' +
      icon('ShieldCheck', 20) +
      '</span><div><b>Anonymous session</b><p>No name, email or phone number. Your progress is linked only to this browser.</p>' +
      (state.participant && state.pilot?.length ? '<p class="sub">Pilot code · ' + esc(state.participant) + '</p>' : '') +
      '</div></div><section class="setting"><h3>Appearance</h3><div class="segmented" role="group" aria-label="Theme">' +
      Object.entries(THEMES)
        .map(([k, t]) => btn('theme:' + k, t.name, t.icon, 'seg', 'aria-pressed="' + (k === theme()) + '"'))
        .join('') +
      '</div></section><section class="setting"><h3>Answer checks</h3>' +
      (state.ai_enabled
        ? '<p>AI checks understand English, Hindi and Hinglish. Offline checks follow fixed rules, so they can miss a good answer in unusual words.</p>' +
          '<div class="consent">' +
          checkbox('ai', AI_CONSENT, ai) +
          '</div>'
        : '<p>This site uses offline checks. They follow fixed rules, so they can miss a good answer in unusual words.</p>' +
          '<details><summary>For organisers: turn on AI checks</summary><p>Close Seedhi, open Start-with-AI.cmd and paste a Gemini key when asked. On a hosted site, set GEMINI_API_KEY on the server.</p></details>') +
      howOften() +
      '</section><section class="setting"><h3>Your data</h3><details><summary>What Seedhi keeps</summary>' +
      privacy() +
      '</details><div class="dataRow">' +
      (state.pilot?.length ? btn('csv', 'Download my data', 'FileText', 'link') : '') +
      btn('erase', 'Erase my data', 'Trash2', 'link danger') +
      '</div></section><div class="actions">' +
      btn('save', 'Done', 'Check') +
      '</div>',
  );
}
function acknowledge(act) {
  if (state.acknowledged) return false;
  const dc = /^start:(series|parallel)-/.test(act);
  const offer = state.ai_enabled && !ai && act.startsWith('start:') && !act.startsWith('start:pdf');
  popup(
    'Before you start',
    (dc && !state.pilot?.length
      ? '<div class="tip joinFirst"><b>Taking part in the pilot study?</b><p>Join it before you practise. After practice, this browser cannot take part.</p>' +
        btn('nav:pilot', 'Go to the pilot study', 'FlaskConical', 'link') +
        '</div>'
      : '') +
      '<ul class="plain"><li>Seedhi’s checks can be wrong. Compare with the lesson, and tell Seedhi when it is wrong.</li><li>Do not type your name or other personal details.</li></ul>' +
      (offer
        ? '<div class="consent optional">' +
          checkbox('aiAck', AI_CONSENT) +
          '<p class="sub">Optional. AI checks understand Hindi and Hinglish better. You can change this later in Settings.</p></div>'
        : '') +
      '<details><summary>What Seedhi keeps</summary>' +
      privacy() +
      '</details>' +
      checkbox('ack', 'I understand') +
      '<div class="actions">' +
      btn('ack:' + act, 'Continue', 'ArrowRight', 'primary', 'id="accept" disabled') +
      '</div>',
  );
  return true;
}
function aiPrompt(next, text, label) {
  popup(
    'Turn on AI checks?',
    '<p>' +
      esc(text) +
      '</p><div class="consent">' +
      checkbox('aiOn', AI_CONSENT) +
      '</div><details><summary>What Seedhi keeps</summary>' +
      privacy() +
      '</details><div class="actions">' +
      btn('close', 'Not now', '', 'link') +
      btn(next, label, 'ArrowRight', 'primary', 'id="aiGo" disabled') +
      '</div>',
  );
}
function reviewLine(l) {
  return l?.reviewed_by ? 'Checked by ' + l.reviewed_by : 'Teacher review pending';
}
function otherTopics() {
  return Object.keys(state.lessons || {}).filter((t) => !['series', 'parallel'].includes(t));
}
function landing() {
  const saved = guide || state.material,
    more = otherTopics();
  return `<section class="arrival">
<div class="intro"><div class="eyeline">${icon('Sun', 16)} English &amp; <span lang="hi">हिन्दी</span></div>
<h1 tabindex="-1">Is it the concept, <em>or the English?</em></h1>
<p>Explain an idea in your own words. Seedhi tells you which one is missing, then gives the help that fits.</p></div>
${saved ? '<div class="resume">' + btn(guide ? 'guide' : 'saved', 'Continue with ' + esc(saved.title), 'BookOpen', 'outline') + '</div>' : ''}
<div class="paths">
<section class="card pathCard" aria-labelledby="dcTitle">
<div class="pathHead"><span class="tile">${icon('CircuitBoard', 22)}</span><div><span class="eyebrow">Ready to use</span><h2 id="dcTitle">Basic Electronics: DC Circuits</h2></div></div>
<p>Six questions on series and parallel circuits, each tied to a line in an open textbook.</p>
<ul class="metaChips"><li>${icon('BookMarked', 14)}OpenStax §21.1</li><li>${icon('Languages', 14)}Hindi glossary</li><li>${icon('ShieldCheck', 14)}${esc(reviewLine(state.lessons?.series))}</li></ul>
<div class="pathActions">${btn('sample', 'Start with series circuits', 'ArrowRight')}${btn('start:parallel-1', 'Parallel circuits', '', 'link')}</div>
${more.length ? '<div class="moreUnits"><b>More units</b>' + more.map((t) => btn('start:' + t + '-1', esc(titleFor(t)) + (state.lessons[t].reviewed_by ? '' : ' <small>Draft</small>'), '', 'link')).join('') + '</div>' : ''}
${!state.pilot?.length ? `<p class="pathNote">${icon('FlaskConical', 14)}<span>In the pilot study? ${btn('nav:pilot', 'Join there first', '', 'link')}</span></p>` : ''}
</section>
<section class="card pathCard" aria-labelledby="pdfTitle">
<div class="pathHead"><span class="tile warm">${icon('FileUp', 22)}</span><div><span class="eyebrow">Your course</span><h2 id="pdfTitle">Your own course PDF</h2></div></div>
<p>Turn a chapter or lecture notes into concept checks and a study guide.</p>
<label class="upload drop" id="drop"><span class="dropIcon">${icon('CloudUpload', 22)}</span><span class="dropText"><strong>Drop a PDF here</strong><small>PDF only · Up to 16 MB</small></span><span class="pick">${icon('FileUp', 17)} Choose a PDF</span>
<input type="file" id="file" aria-label="Choose a course PDF" accept=".pdf,application/pdf"></label>
<p class="badgeLine"><span class="privacyBadge">${icon('LockKeyhole', 14)}Your file stays here. You choose what to share.</span>${state.ai_enabled ? '' : '<span class="sub">Offline: recall cards only</span>'}</p>
</section></div>
<section class="card flow" aria-labelledby="flowTitle">
<div class="flowHead"><div><span class="eyebrow">How Seedhi decides</span><h2 id="flowTitle">One answer, two kinds of help</h2></div>${btn('example', 'See both paths in action', 'Play', 'demo')}</div>
<ol class="flowSteps"><li><span class="num">1</span><div><b>Your answer in English</b><q>Both have the same current.</q><small>The reason is missing</small></div></li>
<li><span class="num">2</span><div><b>A direct question in English</b><q>Which path does the charge take?</q><small>A fair second chance</small></div></li>
<li><span class="num">3</span><div><b>The same question in Hindi</b><q lang="hi-Latn">Charge kis raaste se jaata hai?</q><small>Same two parts, other language</small></div></li></ol>
<div class="branches">
<div class="branch tone-language_gap"><div class="branchHead">${icon('Languages', 16)}<b>Found in Hindi</b><span>→ Language gap</span></div><q lang="hi-Latn">Ek hi raasta hai.</q><div class="mockFrame"><small>Sentence frame</small><p>The current is <i>___</i> because charge has <i>___</i>.</p></div></div>
<div class="branch tone-concept_gap"><div class="branchHead">${icon('Lightbulb', 16)}<b>Missing in both</b><span>→ Concept gap</span></div><q lang="hi-Latn">Dono mein current same hai.</q><div class="mockFrame"><small>Hint + worked example</small><p>Trace one charge. Can it bypass a resistor?</p></div></div>
</div></section></section>`;
}
function preview() {
  const scans = rows.filter((r) => r.image).length,
    count = rows.reduce((t, r) => t + r.text.length, 0);
  return `<section id="selection"><div class="line"></div><h2>Review your selection</h2>
 <div class="gauges">${[
   ['Pages', rows.length, 12],
   ['Characters', count, 50000],
   ['Scans', scans, 5],
 ]
   .map(
     ([label, n, max]) =>
       `<div>${label}<strong>${n.toLocaleString('en-US')} / ${max.toLocaleString('en-US')}</strong><meter aria-label="${label}" min="0" max="${max}" value="${n}"></meter></div>`,
   )
   .join('')}</div>
 <div class="pages strip" tabindex="0" aria-label="Selected page previews">${rows
   .map((r, i) => {
     const pic = previewOf(r);
     return btn(
       'inspect:' + i,
       `<span class="mini">${pic ? '<img alt="" src="' + pic.url + '">' : esc(r.text.slice(0, 100))}</span><b>Page ${r.page}</b><small>${r.image ? (r.text ? 'Text + scan' : 'Scan') : 'Text only'}</small>`,
       '',
       'thumb',
       `aria-pressed="${i === 0}"`,
     );
   })
   .join('')}</div>
 <div id="inspect">${inspection(0)}</div>
 ${scans ? '<p class="sub">Check every scan for identifying details. Image-only pages can contain unfiltered text.</p>' : ''}
 ${state.ai_enabled ? `<div class="consent">${checkbox('sharePdf', (state.adult ? 'I' : 'I am 18 or older, and I') + ' have permission to send the selected text' + (scans ? ' and ' + scans + ' scan' + (scans === 1 ? '' : 's') : '') + ' to Google Gemini for concept checks.')}</div>` : ''}
 <p id="mapError" role="alert" hidden></p>
 <div class="actions">${rows.some((x) => x.text) ? btn('offline', 'Extract locally', 'NotebookText', 'outline') : ''}
 ${state.ai_enabled ? btn('generate', 'Find concepts', 'Sparkles', 'primary', 'id="generate" disabled') : btn('settings', 'Set up Gemini', 'Settings2', 'link')}</div></section>`;
}
function inspection(i) {
  const r = rows[i],
    pic = previewOf(r);
  return `<details class="inspect" id="pageDetail"><summary>Inspect page ${r.page} · ${r.text.length.toLocaleString()} characters${pic?.masked ? ' · Margins filtered' : ''}</summary>
 <div class="inspectGrid">${r.image ? '<figure><img alt="Scan for sharing" src="data:image/jpeg;base64,' + esc(r.image) + '"><figcaption>Selected scan</figcaption></figure>' : pic ? '<figure><img alt="On-device preview" src="' + pic.url + '"><figcaption>Local preview only</figcaption></figure>' : ''}
 <div><b>${r.text ? 'Selected text' : 'Image only'}</b><p>${esc(r.text)}</p></div></div></details>`;
}
function progressPill(s) {
  const tone = ['Shown', 'Independent', 'Ready'].includes(s)
    ? 'good'
    : ['Review due', 'Revisit', 'Check again'].includes(s)
      ? 'due'
      : 'neutral';
  return `<span class="pill ${tone}">${esc(s)}</span>`;
}
function learning() {
  if (state.locked) return locked();
  const l = state.learner,
    n = l?.next,
    target = n && state.material?.sections[n.index],
    recent = state.history || [],
    best = l?.best_support && supportNames[l.best_support];
  const main = [];
  if (target)
    main.push(`<section class="card padded recommend"><div class="eyebrow">${icon('Compass')} Recommended next</div><h2>${esc(target.term)}</h2><p>${esc(n.reason)}</p>
 <div class="row">${btn('start:' + state.material.code + '-' + n.index, esc(n.title), 'ArrowRight') + btn('returnPath', 'See the learning path', 'BookOpen', 'link')}</div></section>`);
  if (l?.total)
    main.push(`<section class="card padded matrix"><h2>Ideas from your PDF</h2>
 <table><thead><tr><th>Idea</th><th>Understanding</th><th>English</th></tr></thead>
 <tbody>${l.concepts
   .map(
     (c) => `<tr><th scope="row">${esc(c.name)}
 ${c.due ? '<small>' + icon('Clock3', 14) + ' ' + (c.status === 'Review due' ? '<b>Review due</b>' : 'Review') + ' · ' + esc(new Date(c.due * 1000).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })) + '</small>' : '<small>' + esc(c.status) + '</small>'}
 ${c.corrected ? '<small>You corrected Seedhi</small>' : ''}${c.recurring ? '<small>Keep practising: ' + esc(c.focus) + '</small>' : ''}</th>
 <td data-label="Understanding">${progressPill(c.meaning)}</td><td data-label="English">${progressPill(c.english)}</td></tr>`,
   )
   .join('')}</tbody></table></section>`);
  if (recent.length)
    main.push('<section class="card padded"><h2>Recent answers</h2>' + pastPractice() + '</section>');
  if (!main.length)
    main.push(
      `<section class="card padded nextCheck"><h2>Nothing here yet</h2><p>Answer a question and your results will show up here.</p>${btn('nav:home', 'Go to practice', 'ArrowRight')}</section>`,
    );
  return (
    heading('My progress', 'Only you can see this.') +
    `<div class="grid"><div class="maincol">${main.join('')}</div><aside>
 ${best ? '<section class="card topics helps"><h3>' + icon('Lightbulb') + ' What helps you most</h3><p>So far you did best after <b>' + esc(best.toLowerCase()) + '</b>.</p></section>' : ''}
 <section class="card topics"><h3>Reading this page</h3><p><b>Understanding</b> means you showed the idea in English or Hindi.</p><p><b>English</b> shows whether you could write it in English on your own.</p>
 ${l?.total ? btn('clearMemory', 'Clear PDF progress', 'Trash2', 'link') : ''}</section>
 ${l?.total ? '<section class="explain"><h3>' + icon('Clock3') + ' Review after 2 days</h3><p>Once you explain an idea on your own, try it again two days later. Choose the 7-day guide to keep a chapter that long.</p></section>' : ''}</aside></div>`
  );
}
let materialKey = null,
  materialRows = [],
  selectedSource = null,
  returnCitation = null;
function rememberSource(sourceRows = rows) {
  materialKey = guide.code || guide;
  materialRows = sourceRows;
  selectedSource = null;
}
function forgetSource() {
  materialKey = null;
  materialRows = [];
  selectedSource = null;
}
function currentBook() {
  if (state.locked) return null;
  if (task)
    return task.question.topic === 'pdf' &&
      !task.period &&
      task.question.id.startsWith(state.material?.code + '-')
      ? state.material
      : null;
  return page === 'home' && studyTab === 'guide' ? guide : null;
}
function sourceButton(id, pageNumber) {
  return btn(
    'cite:' + id,
    'p. ' + pageNumber,
    'BookOpen',
    'citation',
    `aria-label="p. ${pageNumber}, show the passage"`,
  );
}
function textMatch(row, quote) {
  const text = (row?.text || '').replace(/\s+/g, ' '),
    q = (quote || '').replace(/\s+/g, ' ').trim(),
    pos = text.indexOf(q);
  if (!q) return esc(text);
  if (pos === -1) return '<mark>' + esc(quote) + '</mark>';
  return (
    (pos > 78 ? '…' : '') +
    esc(text.slice(Math.max(0, pos - 78), pos)) +
    '<mark>' +
    esc(text.slice(pos, pos + q.length)) +
    '</mark>' +
    esc(text.slice(pos + q.length, pos + q.length + 78)) +
    (text.length > pos + q.length + 78 ? '…' : '')
  );
}
function displaySource(r, focus = false) {
  const d = currentBook(),
    pane = $('#reader');
  if (!d || !r || !pane) return;
  const pages = materialKey === (d.code || d) ? materialRows : [];
  const pageRow = pages.find((x) => x.page === r.page);
  const quote = r.source_excerpt || r.excerpt || '';
  const hidden = task
    ? !task.diagnosis && !task.aided
    : !focus &&
      (view === 'quiz' || (view === 'path' && d.code && state.learner.next?.mode === 'recall'));
  const pic = previewOf(pageRow);
  const list = pages.length
    ? pages
    : d.sections.filter((s, i, all) => all.findIndex((x) => x.page === s.page) === i);
  const index = list.findIndex((x) => x.page === r.page);
  if (task && r.scan === undefined && task.evidence?.[0]?.scan) r = { ...r, scan: true };
  pane.scrollTop = 0;
  pane.innerHTML = `<div class="row split"><h2 class="paneTitle">${icon('PanelLeft', 17)} Source</h2><span class="pageNum">Page ${r.page}</span>${!hidden ? btn('fold', '', 'ChevronDown', 'fold', 'aria-label="Toggle source preview" aria-expanded="' + focus + '"') : ''}</div>
 ${
   hidden
     ? `<div class="blind">${icon('EyeOff', 24)}<b>Try from memory</b><p>${task ? 'The passage will appear with your feedback.' : 'Select a page citation to reveal the passage.'}</p>${task?.stage === 'english' ? btn('uncover', 'Use source as a hint', 'BookOpen', 'outline') : ''}</div>`
     : `<div class="readBody">${pic ? '<button class="zoom" data-act="zoom" aria-label="Enlarge page ' + r.page + '"><canvas role="img" aria-label="Page ' + r.page + '"></canvas></button>' : ''}
 ${r.scan ? '<small>AI transcription · Verify against the scan</small>' : ''}
 <div class="passage" tabindex="0">${textMatch(pageRow, quote)}</div>
 ${!pageRow ? '<small>Saved excerpt only. Page previews stay in the tab where you opened the PDF.</small>' : ''}
 <div class="row split readActions">${btn('leaf:' + (index - 1), '', 'ArrowLeft', 'square', 'aria-label="Previous page" ' + (index <= 0 ? 'disabled' : ''))}
 ${pic ? btn('zoom', 'Enlarge', 'Eye', 'link') : ''}
 ${btn('leaf:' + (index + 1), '', 'ArrowRight', 'square', 'aria-label="Next page" ' + (index < 0 || index >= list.length - 1 ? 'disabled' : ''))}</div>
 ${returnCitation ? btn('returnCitation', 'Back to citation', 'Undo2', 'link returnCitation') : ''}</div>`
 }`;
  selectedSource = { r, list, pageRow, quote };
  pane.classList.toggle('opened', focus);
  if (!hidden && pic)
    paintPage($('#reader canvas'), pageRow, quote).catch(() =>
      $('#reader canvas')?.parentElement.remove(),
    );
  if (focus)
    requestAnimationFrame(() => {
      pane.focus({ preventScroll: true });
      if (pane.getBoundingClientRect().top < 0 || window.innerWidth < 801)
        pane.scrollIntoView({ block: 'start' });
    });
}
function mountStudio() {
  returnCitation = null;
  selectedSource = null;
  const d = currentBook(),
    grid = $('main .grid');
  if (!d || !grid || !d.sections.length) return;
  grid.classList.add('studio');
  grid.insertAdjacentHTML(
    'afterbegin',
    '<section class="card reader" id="reader" tabindex="-1" aria-label="Course source"></section>',
  );
  const i = task ? Number(task.question.id.split('-').at(-1)) : d.code ? state.learner.next?.index : 0;
  displaySource(d.sections[i] || d.sections[0]);
}
function sentence() {
  if (!task.frame || !['mixed', 'language_gap'].includes(task.corrected || task.diagnosis)) return '';
  const faded =
    task.fade ||
    task.question.plan?.fade ||
    (task.question.topic !== 'pdf' &&
      (state.history || []).filter((e) => e.diagnosis === 'complete' && !e.aided && !e.corrected)
        .length >= 2);
  const parts = task.frame.split(/_+/);
  return `<details class="frame ${faded ? 'faded' : ''}" ${faded ? '' : 'open'}><summary><span class="frameTag">${icon('Sparkles', 14)}Suggestion</span>Sentence frame${faded ? ' · Use if needed' : ''}</summary><p class="sub">Fill the blanks in your own words, then insert the sentence into your answer.</p><div class="fill">${parts.map((s, i) => esc(s) + (i < parts.length - 1 ? `<input aria-label="Blank ${i + 1}" data-slot="${i}" placeholder="your words" autocomplete="off" maxlength="140" value="${esc(history.slots?.[i])}">` : '')).join('')}</div>
 ${parts.length > 1 ? btn('fill', 'Insert sentence', 'PenLine', 'outline') : ''}</details>`;
}
function stages() {
  const label = task.corrected || task.diagnosis;
  const idx = task.diagnosis || task.writing ? 2 : ['english', 'focus'].includes(task.stage) ? 0 : 1;
  const steps = [
    'English',
    ['clarify', 'why'].includes(task.stage) && !task.diagnosis ? 'Clarify' : 'Hindi check',
    label === 'complete' && !task.writing ? 'Evidence' : 'Evidence & rewrite',
  ];
  return `<ol class="stepper" aria-label="Practice steps" data-step="${idx}">${steps
    .map(
      (s, i) =>
        `<li class="${i === idx ? 'now' : i < idx ? 'past' : ''}" ${i === idx ? 'aria-current="step"' : ''}><span class="dot">${i < idx ? icon('Check', 13) : i + 1}</span><span>${s}</span></li>`,
    )
    .join('')}</ol>`;
}
function showCoach() {
  popup(
    'Ask your tutor',
    `<p>Ask about this step on page ${task.question.page}. Gemini will receive your question and idea checks.</p>
 ${history.tutor ? `<article id="reply" class="tip" tabindex="-1"><b>${esc(history.lastDoubt)}</b><p>${esc(history.tutor.explanation)}</p><strong>${esc(history.tutor.prompt)}</strong><blockquote>${esc(history.tutor.excerpt)}</blockquote>${sourceButton('reply', history.tutor.page)}</article>` : ''}
 <label>What’s unclear?<textarea id="doubt" maxlength="700" rows="4" placeholder="Can you explain the second step another way?">${esc(history.doubt || '')}</textarea></label>
 <div class="row split"><select aria-label="Teaching language" id="teachLanguage">${['Hinglish', 'English', 'Hindi'].map((s) => '<option ' + (s === history.language ? 'selected' : '') + '>' + s + '</option>').join('')}</select>${btn('teach', 'Ask tutor', 'Sparkles')}</div>`,
  );
  modal.classList.add('drawer');
  requestAnimationFrame(() => $('#doubt')?.focus());
}

function home() {
  if (state.locked) return locked();
  if (studyTab === 'guide' && guide) return guidePage();
  if (!doc) return landing();
  const file = `
 <div class="row split file"><div class="row">${icon('FileText')}<b>${esc(doc.title)}</b></div>${btn('removeFile', 'Change', '', 'link')}</div>
 <div class="scan-summary">${icon('Filter', 16)}<span>${doc.inspected} of ${doc.count} pages indexed locally. ${doc.filtered ? 'Filtered margin or credit text on ' + doc.filtered + ' pages.' : ''}</span></div>
 ${doc.groups.length > 1 ? '<label>Jump to a section<select id="rangeSelect"><option value="">Choose pages</option>' + doc.groups.map((g, i) => '<option value="' + i + '" ' + (g.first === from && g.last === to ? 'selected' : '') + '>pp. ' + g.first + '–' + g.last + ' · ' + esc(g.caption.slice(0, 56)) + '</option>').join('') + '</select></label>' : ''}
 <div class="range"><label>First page<input id="from" type="number" min="1" max="${doc.count}" value="${from}"></label><label>Last page<input id="to" type="number" min="1" max="${doc.count}" value="${to}"></label>${btn('read', 'Read pages', 'BookOpen', 'outline')}</div>
 ${state.ai_enabled ? '<label>Diagrams and scans<select id="scan"><option value="auto" ' + (scan === true ? 'selected' : '') + '>Auto · include diagrams</option><option value="all" ' + (scan === 'all' ? 'selected' : '') + '>Include every page image</option><option value="text" ' + (!scan ? 'selected' : '') + '>Text only</option></select></label>' : ''}
 <p class="sub">Choose up to 12 pages. Select Read pages after changing the range.</p>`;
  return (
    heading(
      'Choose what to practise',
      'Review the text and scans before sharing.',
      guide ? btn('guide', 'My guide', 'BookOpen', 'outline') : '',
    ) +
    `<div class="grid uploadGrid"><div class="maincol"><section class="card padded">${file}${rows.length ? preview() : '<p class="emptyRead" role="status">Read pages to preview this selection.</p>'}</section></div>
 <aside><section class="card topics"><h3>${icon('ShieldCheck')} What leaves this device?</h3><p>Seedhi filters recurring headers and credits locally. Check the preview for anything it missed.</p>
 <div class="line"></div><b>Extract locally</b><p>Make recall cards from text on this device. The file stays in your browser.</p>
 ${state.ai_enabled ? '<b>Find concepts</b><p>With your permission, Gemini uses the selected text and scans to prepare bilingual checks. Your original PDF stays here.</p>' : btn('settings', 'Set up bilingual checks', 'Settings2', 'link')}</section>
 <section class="explain"><h3>Choose a single topic</h3><p>Skip cover pages and indexes. A short passage with the main idea and an example is a good place to start.</p></section></aside></div>`
  );
}
function pathPage() {
  const saved = !!guide.code;
  const n = saved ? state.learner.next : null;
  const map = guide.sections
    .map((r, i) => {
      const parent = r.requires != null ? guide.sections[r.requires] : null;
      const img = r.scan && rows === draftPages && rows.find((x) => x.page === r.page)?.image;
      return `<div tabindex="-1" id="section${i}" class="step ${n?.index === i ? 'current' : ''}"><span class="stepNum">${i + 1}</span>
    <div class="stepCopy"><b>${esc(r.term)}</b><div class="sourceLinks">${sourceButton(i, r.page)}${parent ? btn('jump:' + r.requires, 'Builds on ' + esc(parent.term), 'Layers3', 'prereq') : ''}</div>
    ${saved ? progressPill(state.learner.map[i]) : ''}
    <details><summary>Check source${r.scan ? ' · check transcription' : ''}</summary><blockquote>${esc(r.excerpt)}</blockquote>
    ${img ? '<img class="scan-preview" alt="Original page" src="data:image/jpeg;base64,' + esc(img) + '">' : ''}</details></div>
    ${saved ? btn('start:' + guide.code + '-' + i, 'Practise', 'ChevronRight', 'link') : ''}</div>`;
    })
    .join('');
  const card = saved
    ? `<section class="card padded nextCheck"><div class="eyebrow">${icon('Compass')} ${esc(n.title)}</div><h2>${esc(guide.sections[n.index].term)}</h2><p>${esc(n.reason)}</p>
 <div class="actions">${state.resume ? btn('resumePdf', 'Resume last check', 'Play') : ''}${btn('start:' + guide.code + '-' + n.index, state.resume ? 'Start a fresh check' : n.previous ? 'Try the next check' : 'Start in English', 'ArrowRight', state.resume ? 'outline' : 'primary')}</div></section>`
    : `<section class="card padded nextCheck"><div class="eyebrow">${icon('Sparkles')} Your first check</div><h2>What can you explain already?</h2>
 <p>Try answering before opening the notes. You’ll see the reasoning and the evidence afterwards.</p>
 ${checkbox('review', 'These concepts match my material. Save this session for 24 hours.')}
 ${checkbox('keep', 'Keep the guide for 7 days instead so I can check my recall in 48 hours.')}
 <p class="sub">This replaces your previous guide. Your learning record stays until you clear it or after 30 inactive days.</p>
 <div class="actions">${btn('approve', 'Start my check', 'ArrowRight', 'primary', 'disabled id="approve"')}${btn('view:notes', 'Study first', 'BookOpen', 'link')}</div></section>`;
  return (
    heading(
      guide.title,
      saved
        ? 'Your learning path · ' + (state.extended ? '7-day guide' : '24-hour guide')
        : 'AI concept map · Check the sources before practising',
      btn('upload', 'Another PDF', 'FileUp', 'outline'),
    ) +
    `<div class="grid"><div class="maincol">${card}<section class="card padded"><h2>Concept map</h2><p class="sub">Follow the suggested order or choose a concept.</p>${map}</section></div>
 <aside><section class="card topics"><h3>Study tools</h3><p>Use the notes for a refresher. Check the source for each idea.</p>
 ${btn('view:notes', 'Study notes', 'NotebookText', 'link full')}${btn('view:terms', 'English terms', 'BookMarked', 'link full')}${btn('download', 'Download guide', 'FileText', 'link full')}
 ${saved ? btn('dropGuide', 'Remove this chapter', 'Trash2', 'link full') : ''}</section>
 <section class="explain"><h3>${saved ? 'Your learning record' : 'How to answer'}</h3><p>${saved ? 'See where you needed English support and which ideas you could explain on your own.' : 'Use your own words, even if your English feels rough. Give the result and the reason.'}</p>${saved ? btn('nav:progress', 'My progress', 'ChartNoAxesColumn', 'link') : ''}</section></aside></div>`
  );
}
function outcomeText(label) {
  const onward = 'Press “Finish this part” to continue the study.';
  if (task.retry_result === 'complete')
    return [
      'Your rewrite has both ideas.',
      task.period ? 'Well done. ' + onward : 'Well done. Next, try the same idea in a new situation.',
    ];
  if (task.period && label === 'complete' && !task.retry_result)
    return [task.prompted ? 'Both ideas are there. One came only when asked.' : headlines.complete, onward];
  if (task.retry_result === 'needs_work')
    return [
      'Your rewrite is closer.',
      task.focus?.length
        ? 'Still missing: ' + task.focus[0]
        : 'Something is still missing. Compare your rewrite with the ideas below.',
    ];
  if (task.retry_result === 'uncertain')
    return ['Seedhi could not check your rewrite clearly.', 'Compare your rewrite with the ideas below.'];
  if (task.corrected) return [headlines[label] || labels[label], correctedTips[label]];
  if (label === 'complete' && task.prompted)
    return [
      'Both ideas are there. One came only when asked.',
      'An exam question will not ask twice. Next time, give the reason in your first answer.',
    ];
  if (label === 'concept_gap' && task.skipped?.includes('hindi')) return [headlines[label], 'That is fine. Read the hint, then try again.'];
  return [headlines[label] || labels[label], (label === 'uncertain' && withheld[task.reason]) || tips[label]];
}
const toneIcons = {
  language_gap: 'Languages',
  concept_gap: 'Lightbulb',
  misconception: 'CircleAlert',
  mixed: 'Layers3',
  uncertain: 'CircleHelp',
  complete: 'CircleCheck',
};
function resultHead(label) {
  const [title, line] = outcomeText(label);
  const tone = task.retry_result === 'complete' ? 'complete' : label;
  return (
    '<div class="banner"><span class="toneIcon">' +
    icon(toneIcons[tone] || 'Info', 20) +
    '</span><div><p class="badge">' +
    esc(labels[label] || '') +
    '<span>' +
    esc(engineNames[task.engine] || 'Check') +
    ' · can be wrong</span></p><h2 id="resultTitle">' +
    esc(title) +
    '</h2></div></div>' +
    (task.corrected
      ? '<p class="sub">You changed Seedhi’s first label, “' + esc(labels[task.diagnosis]) + '”.</p>'
      : '') +
    '<p>' +
    esc(line) +
    '</p>'
  );
}
function wordsTip() {
  return (
    '<div class="tip"><b>Words to use in English</b><p class="terms">' +
    task.terms.map((t) => '<span>' + esc(t) + '</span>').join('') +
    '</p></div>'
  );
}
function hintTip() {
  return (
    '<div class="tip"><b>Hint</b><p>' +
    esc(task.hint) +
    '</p>' +
    (task.example ? '<details><summary>See a worked example</summary><p>' + esc(task.example) + '</p></details>' : '') +
    '</div>'
  );
}
function verdict() {
  if (task.decision)
    return (
      '<p class="verdictDone">' +
      icon('CircleCheck', 16) +
      (task.decision === 'confirm' ? 'Thanks for checking.' : 'Thanks. Your correction is saved.') +
      '</p>'
    );
  if (task.diagnosis === 'uncertain')
    return (
      '<div class="verdict"><span>Do you know which one it was?</span>' +
      btn('correct', 'Tell Seedhi', 'Pencil', 'outline') +
      '</div>'
    );
  return (
    '<div class="verdict"><span>Is this right?</span>' +
    btn('confirm', 'Looks right', 'ThumbsUp', 'outline') +
    btn('correct', 'Correct it', 'Pencil', 'outline') +
    '</div>'
  );
}
function writingCard(label) {
  return `<section class="card result writing tone-${label}" id="result" tabindex="-1" aria-labelledby="resultTitle"><div class="banner"><span class="toneIcon">${icon('PenLine', 20)}</span><div><p class="badge">Rewrite<span>Step 3 of 3</span></p><h2 id="resultTitle">Rewrite your answer in English</h2></div></div><p>Your first answer is in the box below. Change it so both ideas are there.</p>${['language_gap', 'mixed'].includes(label) ? wordsTip() : hintTip()}</section>`;
}
function adaptiveResult() {
  const label = task.corrected || task.diagnosis;
  if (task.writing) return writingCard(label);
  const lang = label === 'language_gap' || label === 'mixed';
  const next = task.next;
  const idx = task.evidence.findIndex(
    (x) => x.english_status === 'absent' && x.hindi_status === 'present',
  );
  const raw = idx >= 0 ? history.quotes?.hindi?.[idx] : null;
  const hindi = task.explain_language === 'hindi';
  const english = `<div class="tip"><b>Say this in English</b>
 ${raw ? '<blockquote lang="' + hindiTag(raw) + '">' + esc(raw) + '</blockquote>' : ''}
 <p>Use these words and the sentence frame in the next step.</p>
 <p class="terms">${task.terms.map((t) => '<span>' + esc(t) + '</span>').join('')}</p></div>`;
  const reason =
    '<p>' +
    esc(task.hint) +
    '</p>' +
    (task.contrast && label === 'misconception' ? '<p>' + esc(task.contrast) + '</p>' : '') +
    (task.explanation_cue && !task.corrected ? '<p>' + esc(task.explanation_cue) + '</p>' : '') +
    (task.explain
      ? '<details><summary>' +
        (hindi ? 'Explanation in Hindi' : 'Explanation') +
        '</summary><p' +
        (hindi ? ' lang="hi"' : '') +
        '>' +
        esc(task.explain) +
        '</p></details>'
      : '') +
    (task.example ? '<details><summary>See a worked example</summary><p>' + esc(task.example) + '</p></details>' : '');
  let help = '';
  if (!task.retry_result && label !== 'complete')
    help = lang
      ? english +
        (label === 'mixed'
          ? '<details class="more"><summary>Help with the missing idea</summary>' + reason + '</details>'
          : '')
      : '<div class="tip"><b>' +
        (label === 'uncertain' ? 'Check with the source' : 'Work through the reason') +
        '</b>' +
        reason +
        '</div>';
  const actions =
    task.stage === 'feedback' && label !== 'complete'
      ? '<div class="actions">' +
        btn('next', 'Skip to the next idea', '', 'link') +
        btn('rewrite', lang ? 'Rewrite in English' : 'Try again in English', 'PenLine') +
        '</div>'
      : '<div class="nextbox"><span class="eyebrow">' +
        icon('Compass') +
        ' Up next</span><h3>' +
        esc(next?.term || task.question.term) +
        '</h3><p>' +
        esc(next?.reason || 'Continue with your learning path.') +
        '</p>' +
        btn('next', esc(next?.title || 'Next check'), 'ArrowRight') +
        '</div>';
  return `<section class="card result tone-${task.retry_result === 'complete' ? 'complete' : label}" id="result" tabindex="-1" aria-labelledby="resultTitle">${resultHead(label)}${help}${verdict()}${actions}</section>`;
}
function guideAside() {
  const q = task.question,
    plan = q.plan;
  return `<section class="card topics"><h3>${esc(q.term)}</h3><p>From page ${q.page} of ${esc(state.material?.title)}</p>
 ${plan ? '<div class="line"></div><b>' + (plan.mode === 'prerequisite' ? 'Start with the foundation' : plan.mode === 'recall' ? '48-hour review' : 'Why this question?') + '</b><p>' + esc(plan.reason) + '</p>' + (plan.repeated ? '<p>You’ve needed help with this step more than once. Try another approach.</p>' : '') : ''}
 ${btn('back', 'View learning path', 'BookOpen', 'link')}</section>
 ${task.diagnosis ? '<section class="explain"><h3>Still stuck?</h3><p>Ask about this step in Hindi, English or Hinglish.</p>' + btn('drawer', history.tutor ? 'Open tutor reply' : 'Ask your tutor', 'MessageCircleQuestion', 'outline') + '</section>' : ''}`;
}

function guidePage() {
  if (!guide.local && view === 'path') return pathPage();
  const d = guide,
    approved = !!d.code,
    local = d.local;
  return (
    heading(
      d.title,
      local
        ? 'Offline notes and recall cards · No AI used'
        : approved
          ? 'Learning material · Check the source for each idea'
          : 'AI draft · Check each passage before practice',
      btn('upload', 'Another PDF', 'FileUp', 'outline'),
    ) +
    `<div class="grid"><div class="maincol"><div class="row tabs">${[
      ['notes', 'Notes'],
      ['terms', 'Key terms'],
      local ? ['quiz', 'Practice'] : ['path', 'My path'],
    ]
      .map(([k, n]) => btn('view:' + k, n, '', 'nav ' + (view === k ? 'selected' : '')))
      .join('')}</div>
 ${d.sections
   .map(
     (
       r,
       i,
     ) => `<section class="card padded" id="section${i}"><div class="row split">${sourceButton(i, r.page)}${r.scan ? 'Check transcription' : ''}</div>
 ${
   view === 'notes'
     ? '<h2>' +
       esc(r.heading) +
       '</h2><p>' +
       esc(r.explanation) +
       '</p>' +
       (r.hindi
         ? '<details><summary>Explain in Hindi · हिन्दी</summary><p lang="hi">' +
           esc(r.hindi) +
           '</p></details>'
         : '') +
       (!local
         ? '<details><summary>Worked example</summary><p>' + esc(r.example) + '</p></details>'
         : '')
     : view === 'terms'
       ? '<h2>' + esc(r.term) + '</h2><p>' + esc(r.definition) + '</p>'
       : '<h3>' +
         esc(r.question) +
         '</h3>' +
         (local
           ? '<label>Fill the blank<input autocomplete="off" data-card="' +
             i +
             '" maxlength="150"></label>' +
             btn('test:' + i, 'Check recall', 'Check', 'outline') +
             '<p id="test' +
             i +
             '" role="status"></p>'
           : approved
             ? btn('start:' + d.code + '-' + i, 'Answer in English', 'NotebookPen', 'outline')
             : '<p>Check these ideas before approval.</p>') +
         '<details><summary>' +
         (local ? 'Show answer' : 'Key ideas') +
         '</summary>' +
         r.ideas.map((idea) => '<p>' + esc(idea) + '</p>').join('') +
         '</details>'
 }
 ${!local ? '<details ' + (!approved ? 'open' : '') + '><summary>Source excerpt · page ' + r.page + '</summary><blockquote>' + esc(r.excerpt) + '</blockquote></details>' : ''}
 ${!local && !approved && r.scan && rows.find((row) => row.page === r.page)?.image && draftPages === rows ? '<details><summary>Compare with the original page</summary><img class="scan-preview" alt="Scanned page ' + r.page + '" src="data:image/jpeg;base64,' + esc(rows.find((row) => row.page === r.page)?.image) + '"></details>' : ''}
 ${!local && !approved && view !== 'quiz' ? '<details class="review"><summary>Preview the check</summary><b>' + esc(r.question) + '</b>' + r.ideas.map((x) => '<p>' + esc(x) + '</p>').join('') + '</details>' : ''}</section>`,
   )
   .join('')}
 </div><aside><section class="card topics"><h3>In this chapter</h3>
 ${d.sections.map((r, i) => btn('jump:' + i, '<span>' + esc(r.heading) + '</span><small>p. ' + r.page + '</small>', '', 'topic')).join('')}
 <div class="line"></div>${btn('download', 'Download guide (.txt)', 'FileText', 'link full')}${btn('print', 'Print this view', 'NotebookText', 'link full')}
 ${approved ? btn('dropGuide', 'Remove saved guide', 'Trash2', 'link full') : ''}</section>
 ${
   !local && !approved
     ? '<section class="explain"><h3>Ready to explain?</h3><p>Return to the concept map to try an English answer.</p>' +
       btn('view:path', 'My learning path', 'Compass') +
       '</section>'
     : '<section class="explain"><h3>' +
       (local ? 'Offline study guide' : 'Your practice') +
       '</h3><p>' +
       (local
         ? 'Offline mode picks important sentences and hides a word for you to recall. AI checks add explanations, worked examples and checks in Hindi.'
         : 'Start a question in Practice. Seedhi will ask for Hindi only when it needs more evidence.') +
       '</p>' +
       btn(local ? 'view:quiz' : 'view:path', 'Open practice', 'ListChecks', 'link') +
       '</section>'
 }
 </aside></div>`
  );
}
function lesson(topic) {
  const l = state.lessons?.[topic] || state.pilot.find((x) => x.topic === topic)?.lesson;
  if (!l) return '';
  return (
    '<h3>' +
    esc(l.title) +
    '</h3>' +
    l.lines.map((s, i) => '<p><b>' + (i + 1) + '.</b> ' + esc(s) + '</p>').join('') +
    citation(l) +
    (l.reviewed_by !== undefined ? '<p class="sub">' + esc(reviewLine(l)) + '</p>' : '')
  );
}
function citation(l) {
  return (
    '<blockquote>“' +
    esc(l.textbook) +
    '”</blockquote><a href="' +
    esc(l.url) +
    '" target="_blank" rel="noopener noreferrer">' +
    esc(l.credit) +
    '</a><p class="sub">' +
    esc(l.section) +
    '</p>'
  );
}
function locked() {
  return (
    heading('Practice is paused') +
    '<section class="card padded locked"><span class="bubble">' +
    icon('LockKeyhole', 20) +
    '</span><h2>You are in the pilot study</h2><p>You can practise freely again after your two closed-book questions.</p>' +
    btn('nav:pilot', 'Go to the pilot', 'ArrowRight') +
    '</section>'
  );
}
function when(t) {
  return new Date(t * 1000).toLocaleString(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  });
}
function pilotPage() {
  const rows = state.pilot;
  if (!rows.length)
    return (
      heading('Pilot study', 'DC circuits · two short sessions, 48 hours apart') +
      `<div class="grid"><section class="card padded pilotCard"><h2>How the pilot works</h2>
 <ol class="stepList"><li>You study two topics: series circuits and parallel circuits.</li><li>In both, you answer in English, get help and write your answer again. In one topic Seedhi finds your gap. In the other you get a lesson and a checklist. Seedhi picks the order.</li><li>After 48 hours, come back in this same browser and answer one question on each topic, without notes.</li></ol>
 <p>Your answers are anonymous. You can leave and erase your data at any time.</p>
 <details><summary>What Seedhi keeps</summary>${privacy()}</details>
 <div class="consent">${checkbox('enrollOk', 'I agree to take part in this anonymous study.')}${state.pilot_ai ? checkbox('adultPilot', 'I am 18 or older, and I agree that my answers in the Seedhi part are sent to Google Gemini for checking.') : ''}${checkbox('shareStudy', 'A teacher may read my answers from the Seedhi part to check its diagnosis. No name is attached, and they are deleted after 14 days. (Optional)')}</div>
 <div class="actions">${btn('enroll', 'Join the pilot', 'FlaskConical', 'primary', 'id="enroll" disabled')}</div></section>
 <aside><section class="explain"><h3>Just want to practise?</h3><p>Practising first means this browser cannot join the pilot. If you are taking part, join first.</p>${btn('sample', 'Practise instead', 'BookOpen', 'link')}</section></aside></div>`
    );
  const current = rows.find((x) => !x.finished),
    ready = rows.find((x) => x.finished && !x.recalled && x.due <= state.now);
  let body = '';
  if (current) {
    if (!current.started)
      body =
        '<p class="badge">Part ' +
        current.period +
        ' of 2</p><h2>' +
        titleFor(current.topic) +
        '</h2><p>' +
        (current.method === 'seedhi'
          ? 'Answer a question with Seedhi. If something is missing, it asks again in English and in Hindi. Then you write your answer again.'
          : 'Answer a question, read a short lesson with a checklist, then write your answer again. There is no diagnosis in this part.') +
        '</p><div class="actions">' +
        btn('begin:' + current.period, 'Start part ' + current.period, 'ArrowRight') +
        '</div>';
    else if (!current.active)
      body =
        '<p class="badge">Part ' +
        current.period +
        ' of 2 · Read the lesson</p>' +
        lesson(current.topic) +
        '<div class="actions">' +
        btn('finish:' + current.period, 'I have finished reading', 'Check') +
        '</div>';
    else
      body =
        '<p class="badge">Part ' +
        current.period +
        ' of 2</p><h2>Your question is waiting</h2><p>Your study time is running. Go back to the question to continue.</p><div class="actions">' +
        btn('resume', 'Go to the question', 'ArrowRight') +
        '</div>';
  } else if (ready) {
    body =
      '<p class="badge">Closed-book question</p><h2>' +
      titleFor(ready.topic) +
      '</h2><p class="prompt">' +
      esc(ready.recall_question) +
      '</p><label>Your answer in English<textarea id="recall" rows="5" maxlength="4000"></textarea></label><div class="consent">' +
      checkbox('closed', 'I answered without notes or help.') +
      checkbox(
        'shareRecall',
        'A teacher may read this answer to check the study. No name is attached, and it is deleted after 14 days. (Optional)',
      ) +
      '</div><div class="actions">' +
      btn('recall:' + ready.period, 'Submit answer', 'Check', 'primary', 'id="recallSubmit" disabled') +
      '</div><p class="sub">You can submit only once.</p>';
  } else if (state.locked) {
    const due = rows.filter((x) => x.finished && !x.recalled).map((x) => x.due);
    body =
      '<h2>Come back later</h2><p>' +
      (due.length
        ? 'Your next question opens on <b>' + esc(when(Math.min(...due))) + '</b>.'
        : 'Your next question opens 48 hours after you finish studying.') +
      ' Use this same browser.</p>' +
      btn('nav:pilot', 'Check again', 'RefreshCw', 'outline');
  } else
    body =
      '<h2>Thank you. The pilot is complete.</h2><p>Both answers are saved. You can now practise freely.</p>' +
      btn('nav:home', 'Go to practice', 'ArrowRight');
  return (
    heading('Pilot study', 'Your anonymous code: ' + state.participant) +
    '<div class="grid"><section class="card padded pilotCard">' +
    body +
    '</section><aside><section class="card topics"><h3>Your study plan</h3>' +
    rows
      .map(
        (x) =>
          '<div class="idea"><b>Part ' +
          x.period +
          ' · ' +
          titleFor(x.topic) +
          '</b><p>' +
          (x.method === 'seedhi' ? 'With Seedhi' : 'With a lesson and checklist') +
          ' · ' +
          (x.recalled
            ? 'Done'
            : x.finished
              ? 'Question opens ' + esc(when(x.due))
              : x.started
                ? 'In progress'
                : 'Not started') +
          '</p></div>',
      )
      .join('') +
    '</section><section class="card topics">' +
    btn('csv', 'Download my data', 'FileText', 'link full') +
    btn('erase', 'Leave and erase my data', 'Trash2', 'link full') +
    '</section></aside></div>'
  );
}
function titleFor(topic) {
  // During the pilot the lessons are not sent, so the two pilot topics keep their names here.
  return state.lessons?.[topic]?.title || { series: 'Series circuits', parallel: 'Parallel circuits' }[topic] || topic;
}
function pastPractice() {
  const rows = (state.history || [])
    .map((e) => ({
      e,
      q:
        state.questions?.find((x) => x.id === e.qid) ||
        (e.qid.startsWith(state.material?.code + '-') && state.material?.sections[+e.qid.split('-')[1]]),
    }))
    .filter((x) => x.q)
    .slice(0, 10);
  if (!rows.length) return '<p>Your answers will show up here.</p>';
  return (
    '<div class="historyList">' +
    rows
      .map(
        ({ e, q }) =>
          '<div class="history"><div><span class="badge">' +
          esc(new Date(e.updated * 1000).toLocaleDateString()) +
          ' · ' +
          esc(engineNames[e.engine] || e.engine) +
          '</span><h3>' +
          esc(q.question) +
          '</h3><p>' +
          esc(labels[e.corrected || e.diagnosis] || '') +
          (e.corrected ? ' · You corrected Seedhi' : '') +
          (e.retry_result === 'complete' ? ' · Rewritten in English' : '') +
          '</p></div>' +
          btn('start:' + e.qid, 'Try again', 'RotateCcw', 'link') +
          '</div>',
      )
      .join('') +
    '</div>'
  );
}
function glossary(entries, open = false) {
  return (
    '<details class="gloss" ' +
    (open ? 'open' : '') +
    '><summary>English words for this topic</summary>' +
    btn('hindiGloss', 'Show Hindi meanings', 'Languages', 'link glossToggle', 'aria-pressed="false"') +
    '<dl>' +
    entries
      .map(
        ([k, v]) =>
          '<dt>' + esc(k) + '</dt><dd>' + esc(v[0]) + '<span class="hiGloss" lang="hi">' + esc(v[1]) + '</span></dd>',
      )
      .join('') +
    '</dl></details>'
  );
}
function secondLine(r) {
  if (!r.second) return '';
  const diff = Object.entries(r.second).filter(([k, v]) => r[k + '_status'] && r[k + '_status'] !== v);
  if (!diff.length) return '<p class="second agree">' + icon('CheckCheck', 15) + 'Both checks agree on this idea</p>';
  return (
    '<p class="second differ">' +
    icon('CircleAlert', 15) +
    'The second check read this differently · ' +
    diff.map(([k, v]) => esc(stageNames[k]) + ': ' + esc(statuses[v])).join(' · ') +
    '</p>'
  );
}
function closedIdea(r) {
  const both = [r.english_status, r.hindi_status];
  if (both.includes('contradicted'))
    return both.includes('present') ? 'Your two answers disagree about this idea' : 'Something you wrote does not match this idea';
  if (r.hindi_status === 'present') return 'You said this in Hindi, not yet in English';
  return both.includes('ambiguous') ? 'This idea was not clear in your answers' : 'This idea is not in your answers yet';
}
function evidence() {
  const dc = task.question.topic !== 'pdf',
    closed = task.evidence.map((r) => task.stage !== 'done' && r.english_status !== 'present');
  const chip = (st, k, late) =>
    st
      ? '<span class="chipStatus ' +
        (st === 'present' ? 'yes' : st === 'contradicted' ? 'no' : st === 'ambiguous' ? 'maybe' : 'miss') +
        '"><small>' +
        stageNames[k] +
        '</small>' +
        statuses[st] +
        (late ? ' when asked' : '') +
        '</span>'
      : '';
  const quotes = (r, i) =>
    ['english', 'focus', 'hindi', 'rewrite']
      .filter((k) => history.quotes?.[k]?.[i])
      .map(
        (k) =>
          '<p class="quote"><small>' +
          stageNames[k] +
          '</small><q' +
          (k === 'hindi' ? ' lang="' + hindiTag(history.quotes[k][i]) + '"' : '') +
          '><mark>' +
          esc(history.quotes[k][i]) +
          '</mark></q></p>',
      )
      .join('');
  return (
    '<section class="card evidence" tabindex="-1" aria-label="What Seedhi found"><div class="evHead"><div><h3>What Seedhi found</h3><p class="sub">Each key idea, and where it appeared in your answers.' +
    (closed.includes(true) ? ' A missing idea stays closed, so that you can try first.' : '') +
    '</p>' +
    (task.checks === 1
      ? '<p class="oneCheck">' +
        icon('Info', 14) +
        (dc
          ? 'Checked once, by fixed rules. It can miss a good answer in unusual words.'
          : 'Checked once, by AI. Your own PDF has no second check, so compare it with the page.') +
        '</p>'
      : '') +
    '</div></div>' +
    (history.first
      ? '<details class="answers"><summary>See your answers</summary><h4>English</h4><p>' +
        esc(history.first) +
        '</p>' +
        (history.focus ? '<h4>English, when asked</h4><p>' + esc(history.focus) + '</p>' : '') +
        (history.second
          ? '<h4>Hindi or Hinglish</h4><p lang="' + hindiTag(history.second) + '">' + esc(history.second) + '</p>'
          : '') +
        '</details>'
      : '') +
    '<ol class="ideas">' +
    task.evidence
      .map(
        (r, i) =>
          '<li class="idea"><div class="ideaHead"><span class="ideaNum">' +
          (i + 1) +
          '</span><b>' +
          esc(closed[i] ? closedIdea(r) : r.idea) +
          '</b>' +
          (dc ? '' : sourceButton('idea' + i, r.page)) +
          '</div><div class="chips">' +
          chip(r.english_status, 'english', r.prompted) +
          // An idea already shown in English does not have to be repeated in Hindi.
          (r.english_status === 'present' && r.hindi_status === 'absent' ? '' : chip(r.hindi_status, 'hindi')) +
          chip(r.rewrite_status, 'rewrite') +
          '</div>' +
          quotes(r, i) +
          secondLine(r) +
          (closed[i] ? '<details class="peek"><summary>Show this idea</summary><p>' + esc(r.idea) + '</p></details>' : '') +
          '<details class="cite"><summary>' +
          icon('BookOpen', 14) +
          (dc ? 'From the lesson · ' + esc(r.section) : 'Page ' + r.page + (r.scan ? ' · Transcription' : '')) +
          '</summary><blockquote>' +
          esc(r.source_excerpt) +
          '</blockquote>' +
          (dc
            ? '<p>“' +
              esc(r.textbook_excerpt) +
              '”</p><a target="_blank" rel="noopener noreferrer" href="' +
              esc(r.source_url) +
              '">Open the textbook page</a>'
            : '') +
          '</details></li>',
      )
      .join('') +
    '</ol>' +
    (task.glossary ? glossary(Object.entries(task.glossary)) : '') +
    '</section>'
  );
}
function feedback() {
  if (task.question.topic === 'pdf') return adaptiveResult();
  const label = task.corrected || task.diagnosis;
  if (task.writing) return writingCard(label);
  const open = task.stage === 'feedback';
  let help = '';
  if (!task.retry_result && label !== 'complete')
    help =
      label === 'language_gap'
        ? wordsTip()
        : label === 'mixed'
          ? wordsTip() + '<details class="more"><summary>Hint for the missing idea</summary><p>' + esc(task.hint) + '</p></details>'
          : ['concept_gap', 'misconception'].includes(label)
            ? hintTip()
            : '';
  const again = ['language_gap', 'mixed'].includes(label) ? 'Rewrite in English' : 'Try again in English';
  const actions = task.period
    ? open
      ? btn('finish:' + task.period, 'Finish without rewriting', '', 'link') + btn('rewrite', again, 'PenLine')
      : btn('finish:' + task.period, 'Finish this part', 'Check')
    : open
      ? btn('next', 'Skip to the next question', '', 'link') + btn('rewrite', again, 'PenLine')
      : btn('back', 'Back to home', '', 'link') + btn('next', 'Next question', 'ArrowRight');
  return `<section class="card result tone-${task.retry_result === 'complete' ? 'complete' : label}" id="result" tabindex="-1" aria-labelledby="resultTitle">${resultHead(label)}${help}${verdict()}<div class="actions">${actions}</div></section>`;
}
function answerBox() {
  const k = task.writing ? 'rewrite' : task.stage,
    hi = ['hindi', 'why', 'clarify'].includes(k),
    asked = !['english', 'rewrite'].includes(k);
  const intro = {
    english: 'Your answer in English',
    focus: 'Say a little more, in English',
    hindi: 'Now the same question, in Hindi or Hinglish',
    why: 'One more question',
    clarify: 'One more try, in Hindi or Hinglish',
    rewrite: 'Your answer in English',
  }[k];
  const why = {
    focus: 'Something was missing. Here is the question again in two smaller parts.',
    hindi: 'If the missing part comes out in Hindi, the gap is the English. If not, it is the idea.',
    clarify: 'Seedhi is not sure yet, and it will not guess. A little more detail helps.',
  }[k];
  const skip = {
    focus: 'I can’t say it in English',
    hindi: 'I don’t know this yet',
    clarify: 'I can’t add more',
    why: 'Skip this question',
  }[k];
  const mac = /Mac|iPhone|iPad/.test(navigator.platform || '');
  const engine = task.control
    ? 'Saved without a diagnosis'
    : task.engine === 'local'
      ? 'Offline check'
      : 'AI check · sent to Google';
  const said = [history.first, k === 'focus' ? '' : history.focus].filter(Boolean);
  return `<section class="card answer"><div class="row split answerHead"><h3><label for="answer">${intro}</label></h3><span class="langBadge ${hi ? 'hi' : ''}">${icon('Languages', 15)}${hi ? '<span lang="hi">हिन्दी</span> · Hinglish' : 'English'}</span></div>
 <div id="answerHelp">${why ? '<p class="why">' + esc(why) + '</p>' : ''}
 ${asked ? '<p class="prompt"' + (hi ? ' lang="hi-Latn"' : '') + '>' + esc(task.prompt) + '</p>' : ''}</div>
 ${asked && said.length ? '<details><summary>Your English answer</summary>' + said.map((x) => '<p>' + esc(x) + '</p>').join('') + '</details>' : ''}
 ${task.writing && !task.control ? sentence() : ''}
 <div class="inputbox"><textarea id="answer" rows="5" maxlength="4000" aria-describedby="answerHelp" lang="${hi ? 'hi-IN' : 'en-IN'}" placeholder="${hi ? 'अपने शब्दों में लिखें, या Hinglish में…' : 'Type your answer here…'}">${esc(input)}</textarea><div class="row split toolbar">
 ${btn('voice', 'Speak', 'Mic', 'voice')}<span class="row meta"><span class="kbd" aria-hidden="true"><kbd>${mac ? '⌘' : 'Ctrl'}</kbd><kbd>↵</kbd> to check</span><span id="count">${input.length} / 4,000</span></span></div></div><div id="micstatus" role="status"></div>
 <div class="row split submit">${k === 'english' && !task.period ? btn('hint', 'Get a hint', 'Lightbulb', 'link') : skip ? btn('skipStep', skip, '', 'link skip') : '<span class="sub">' + engine + '</span>'}
 ${btn('answer', task.control ? 'Save my answer' : k === 'rewrite' ? 'Check my rewrite' : 'Check my answer', 'Check', 'primary', 'id="submit" ' + (!input.trim() ? 'disabled' : ''))}</div></section>`;
}
function checklist() {
  return `<div class="tip"><b>Check your own answer</b><ul class="plain"><li>Does it say what happens?</li><li>Does it say why?</li><li>Does it use the right technical words?</li></ul></div>`;
}
// The comparison part of the pilot: the same question and the same rewrite, with a lesson instead of a diagnosis.
function comparison() {
  if (task.stage === 'english') return answerBox();
  const done = task.stage === 'done';
  return `<section class="card padded" id="result" tabindex="-1" aria-labelledby="resultTitle"><p class="badge">Step 2 of 2</p><h2 id="resultTitle">${done ? 'Your second answer is saved.' : 'Read the lesson, then write your answer again'}</h2>${lesson(task.question.topic)}${checklist()}
 ${done ? '<div class="actions">' + btn('finish:' + task.period, 'Finish this part', 'Check') + '</div>' : ''}</section>
 ${done ? '' : answerBox() + '<div class="actions">' + btn('finish:' + task.period, 'Finish without rewriting', '', 'link') + '</div>'}`;
}
function workspace() {
  const q = task.question,
    isPDF = q.topic === 'pdf',
    done = !!task.diagnosis;
  const side = task.period
    ? ''
    : isPDF
      ? guideAside()
      : '<section class="card topics"><h3>All questions</h3>' +
        Object.keys(state.lessons)
          .map(
            (t) =>
              '<h4>' +
              titleFor(t) +
              '</h4>' +
              state.questions
                .filter((x) => x.topic === t)
                .map((r) =>
                  btn(
                    'start:' + r.id,
                    ['series', 'parallel'].includes(t) ? dcLevels[r.level - 1] : 'Question ' + r.level,
                    '',
                    'topic ' + (q.id === r.id ? 'chosen' : ''),
                    q.id === r.id ? 'aria-current="true"' : '',
                  ),
                )
                .join(''),
          )
          .join('') +
        '<div class="line"></div>' +
        btn('lesson', 'Lesson and English words', 'BookOpen', 'link') +
        '</section>';
  const parts = [];
  if (task.control) parts.push(comparison());
  else if (done) parts.push(feedback());
  if (!task.control && (!done || task.writing)) parts.push(answerBox());
  if (done) parts.push(evidence());
  return (
    heading(
      isPDF ? q.plan?.title || 'Concept check' : titleFor(q.topic),
      task.period
        ? 'Pilot study · Part ' + task.period + ' of 2'
        : isPDF
          ? state.material.title
          : ['series', 'parallel'].includes(q.topic)
            ? 'Basic Electronics · DC circuits'
            : reviewLine(state.lessons[q.topic]),
      task.period ? '' : btn('back', 'Back', 'ArrowLeft', 'outline'),
    ) +
    `<div class="grid"><div class="maincol">${task.control ? '' : stages()}<section class="question"><div class="row qmeta"><span>Question</span><i></i>2 key ideas</div><h2>${esc(q.question)}</h2><div class="row qbottom">${icon('BookOpen', 16)}${isPDF ? 'Your PDF · page ' + q.page : esc(titleFor(q.topic))}</div></section>
 ${parts.join('')}
 <div class="footnote">${icon('LockKeyhole', 14)}Private practice · No marks or rankings</div></div><aside>${side}
 ${!done ? '<section class="explain"><h3>How it works</h3><p>' + (task.control ? 'Answer in your own words. A short lesson opens after your answer.' : 'Answer in English first. If something is missing, Seedhi asks a direct question in English, then the same question in Hindi. That shows whether the gap is the idea or the English.') + '</p></section>' : ''}</aside></div>`
  );
}
function draw(focus) {
  closeMic();
  root.innerHTML =
    header() +
    '<main class="wrap" id="main" tabindex="-1">' +
    (!remember
      ? '<p>Session storage is unavailable. Use a normal browser profile for the 48-hour pilot.</p>'
      : '') +
    (task ? workspace() : page === 'home' ? home() : page === 'progress' ? learning() : pilotPage()) +
    '</main>' +
    tabbar();
  mountStudio();
  document.title =
    'Seedhi · ' +
    (task ? 'Practice' : page === 'home' ? 'Practice' : page === 'pilot' ? 'Pilot study' : 'My progress');
  if (focus)
    requestAnimationFrame(() => {
      const target = $(focus);
      if (target) {
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: 'nearest' });
      }
    });
  else {
    window.scrollTo(0, 0);
    // After the first page, move the reading position to the new heading.
    if (drawn) requestAnimationFrame(() => $('main h1')?.focus({ preventScroll: true }));
  }
  drawn = true;
  followPlace();
}
// The phone's Back button moves inside Seedhi instead of leaving it.
let drawn = false;
function place() {
  if (task) return 'question';
  if (page !== 'home') return page;
  return studyTab === 'guide' && guide ? 'guide' : doc ? 'pdf' : 'practice';
}
function followPlace() {
  const at = '#' + place();
  if (window.location.hash === at) return;
  const first = !window.history.state?.seedhi;
  window.history[first ? 'replaceState' : 'pushState']({ seedhi: true }, '', at);
}
window.addEventListener('popstate', () => {
  if (busy || !drawn) return;
  if (modal.open) {
    modal.close();
    return followPlace();
  }
  const to = window.location.hash.slice(1);
  if (to === place()) return;
  if (task) return run(() => act('back'));
  if (to === 'pilot' || to === 'progress') return run(() => act('nav:' + to));
  if (to === 'guide' && (guide || state.material)) return run(() => act('saved'));
  if (doc) return run(() => act('removeFile'));
  studyTab = 'upload';
  run(() => act('nav:home'));
});
modal.addEventListener('close', () => {
  if (drawn && !busy) followPlace();
});
function openTask(t, period = null, control = false) {
  task = { ...t, period, control, writing: control && t.stage === 'lesson' };
  history = {};
  input = '';
  draw();
}
function speak() {
  if (speech) {
    speech.stop();
    return;
  }
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Speech) return notice('Speech recognition is unavailable here. Type your answer instead.');
  if (!voiceOK)
    return confirm(
      'Use the microphone?',
      'The browser may send audio to its speech provider. Seedhi receives only editable text. Check the transcript before submitting.',
      'voiceOK',
      'Start speaking',
    );
  const r = new Speech(),
    box = $('#answer'),
    button = $('[data-act="voice"]'),
    status = $('#micstatus');
  r.lang = box.lang;
  r.continuous = false;
  r.interimResults = false;
  speech = r;
  const end = () => {
    if (speech !== r) return;
    speech = null;
    button.innerHTML = icon('Mic') + 'Speak';
    $('#submit').disabled = !box.value.trim();
    if (status.textContent === 'Listening…') status.textContent = 'No speech detected. Try typing.';
  };
  r.onresult = (e) => {
    if (speech !== r) return;
    const phrase = Array.from(e.results)
      .filter((x) => x.isFinal)
      .map((x) => x[0].transcript)
      .join(' ');
    box.value = (box.value + ' ' + phrase).trim().slice(0, 4000);
    box.dispatchEvent(new Event('input', { bubbles: true }));
    status.textContent = 'Review and edit your transcript before submitting.';
  };
  r.onend = end;
  r.onerror = () => {
    if (speech === r) status.textContent = 'Speech unavailable. Check microphone access or type.';
    end();
  };
  button.innerHTML = icon('Square') + 'Stop';
  $('#submit').disabled = true;
  status.textContent = 'Listening…';
  try {
    r.start();
  } catch {
    r.onerror();
  }
}
async function submit(skip = false) {
  if (!task || (!input.trim() && !skip) || speech) return;
  if (task.engine === 'gemini' && !ai && !skip) return settings();
  const stage = task.writing ? 'rewrite' : task.stage;
  const r = await api('attempt', {
    attempt_id: task.attempt_id,
    stage,
    version: task.version,
    answer: input,
    ai_acknowledged: state.acknowledged,
    share: ai,
    skip,
  });
  const kept = { english: 'first', focus: 'focus', hindi: 'second', clarify: 'second', why: 'second' }[stage];
  if (kept && !skip) history[kept] = stage === 'clarify' && history.second ? history.second + ' ' + input : input;
  if (stage === 'rewrite') {
    r.frame = task.frame;
    r.example = task.example;
    r.hint = task.hint;
  }
  if (r.quotes?.length) {
    history.quotes ??= {};
    const old = history.quotes[r.answered] || [];
    history.quotes[r.answered] = r.quotes.map((x, i) => x || old[i] || '');
  }
  const control = task.control;
  task = { ...r, period: task.period, control };
  input = '';
  if (control) {
    await reload();
    if (task.stage === 'lesson') {
      task.writing = true;
      input = history.first || '';
    }
  }
  draw(task.diagnosis || control ? '#result' : '#answer');
}
async function loadFile(file) {
  doc = null;
  rows = [];
  let info;
  try {
    notice('Indexing pages on this device…');
    info = await openPdf(file, (n, total) => notice('Indexing pages · ' + n + ' of ' + total));
    msg.hidden = true;
  } catch (err) {
    draw();
    throw err;
  }
  doc = info;
  rows = [];
  from = info.first;
  to = Math.min(from + 4, doc.count);
  scan = !!state.ai_enabled;
  draw();
  try {
    rows = await extract(from, to, scan);
  } finally {
    draw();
  }
}
function scanValue() {
  const v = $('#scan')?.value;
  return v === 'all' ? 'all' : v === 'auto';
}
async function act(a, confirmed = false) {
  const [cmd, v] = a.split(':');
  if (cmd === 'go') return act(a.slice(3), true);
  if (
    !confirmed &&
    task &&
    (input.trim() || (!task.diagnosis && !task.period && task.stage !== 'english')) &&
    ['nav', 'back', 'start'].includes(cmd)
  )
    return confirm('Leave this answer?', 'Unsubmitted text will be discarded.', 'go:' + a, 'Leave');
  if (cmd === 'nav' || cmd === 'back') {
    await reload();
    if ((cmd === 'back' || v === 'home') && task?.question.topic === 'pdf' && state.material) {
      guide = state.material;
      studyTab = 'guide';
      view = 'path';
    }
    if (guide?.code && guide.code !== state.material?.code) {
      guide = state.material;
      studyTab = 'upload';
    }
    page = cmd === 'nav' ? v : task.period ? 'pilot' : 'home';
    task = null;
    input = '';
    history = {};
    draw();
    return;
  }
  switch (cmd) {
    case 'skipNav':
      requestAnimationFrame(() => $('#main').focus());
      return;
    case 'inspect':
      document
        .querySelectorAll('.strip button')
        .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.act === a)));
      $('#inspect').innerHTML = inspection(+v);
      $('#pageDetail').open = true;
      return;
    case 'drawer':
      return showCoach();
    case 'uncover':
      await api('hint', { attempt_id: task.attempt_id });
      task.aided = true;
      displaySource(selectedSource.r, true);
      return;
    case 'leaf': {
      const section = selectedSource.list[+v];
      if (section)
        displaySource(currentBook().sections.find((r) => r.page === section.page) || section, true);
      return;
    }
    case 'zoom': {
      const { r, pageRow, quote } = selectedSource;
      popup(
        'Page ' + r.page,
        '<div class="largePage" tabindex="0" role="group" aria-label="Page ' +
          r.page +
          ', enlarged"><canvas role="img" aria-label="Page ' +
          r.page +
          '"></canvas></div><p>' +
          textMatch(pageRow, quote) +
          '</p>',
      );
      modal.classList.add('enlarge');
      await paintPage($('#modal canvas'), pageRow, quote);
      return;
    }
    case 'returnCitation': {
      const target = returnCitation;
      if (!target?.isConnected) return;
      $('#reader').classList.remove('opened');
      $('#reader .fold')?.setAttribute('aria-expanded', 'false');
      requestAnimationFrame(() => {
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: 'center' });
      });
      return;
    }
    case 'cite': {
      returnCitation = v === 'reply' ? $('[data-act="drawer"]') : $('[data-act="' + a + '"]');
      const r =
        v === 'reply'
          ? history.tutor
          : v.startsWith('idea')
            ? task.evidence[Number(v.slice(4))]
            : currentBook()?.sections[+v];
      displaySource(r, true);
      return;
    }
    case 'fold': {
      const reader = $('#reader');
      const opened = reader.classList.toggle('opened');
      reader.querySelector('.fold').setAttribute('aria-expanded', String(opened));
      if (opened && selectedSource?.pageRow && $('#reader canvas'))
        await paintPage($('#reader canvas'), selectedSource.pageRow, selectedSource.quote);
      return;
    }
    case 'fill': {
      const slots = [...document.querySelectorAll('input[data-slot]')];
      const blank = slots.find((x) => !x.value.trim());
      if (blank) {
        requestAnimationFrame(() => blank.focus());
        return notice('Fill the remaining blank first.');
      }
      let i = 0;
      const line = task.frame.replace(/_+/g, () => slots[i++].value.trim());
      const box = $('#answer');
      const next = box.value.trim() ? box.value.trim() + ' ' + line : line;
      if (next.length > 4000) return notice('Shorten your rewrite before inserting the sentence.');
      if (!box.value.trim().endsWith(line)) box.value = next;
      box.dispatchEvent(new window.Event('input', { bubbles: true }));
      const frame = box.closest('.inputbox');
      frame.classList.remove('inserted');
      requestAnimationFrame(() => {
        frame.classList.add('inserted');
        box.focus();
        box.setSelectionRange(box.value.length, box.value.length);
      });
      return;
    }
    case 'returnPath':
      page = 'home';
      guide = state.material;
      studyTab = 'guide';
      view = 'path';
      draw();
      break;
    case 'clearMemory':
      return confirm(
        'Clear PDF learning history?',
        'This erases your PDF checks and concept record. Your current study material and pilot remain available.',
        'resetMemory',
        'Clear progress',
      );
    case 'resetMemory':
      await api('learner/clear', {});
      await reload();
      draw();
      break;
    case 'resumePdf':
      if (!state.resume) return;
      if (!state.ai_enabled) return settings();
      if (!ai)
        return aiPrompt(
          'aiResume',
          'Questions from your own PDF are checked by AI. Turn on AI checks in this tab to continue.',
          'Turn on and continue',
        );
      return act('resumeAllowed');
    case 'resumeAllowed':
      openTask(await api('resume', { attempt_id: state.resume.id }));
      break;
    case 'aiStart':
    case 'aiResume':
      if (!$('#aiOn')?.checked) return;
      await api('session', { adult: true });
      state.adult = true;
      setAi(true);
      modal.close();
      return act(cmd === 'aiStart' ? 'start:' + v : 'resumeAllowed');
    case 'hindiGloss': {
      const box = (modal.open ? modal : document).querySelector('.gloss');
      if (!box) return;
      const on = box.classList.toggle('showHindi'),
        b = box.querySelector('.glossToggle');
      b.setAttribute('aria-pressed', String(on));
      b.lastChild.textContent = on ? 'Hide Hindi meanings' : 'Show Hindi meanings';
      return;
    }
    case 'teach': {
      if (!ai) return settings();
      history.doubt = $('#doubt').value.trim();
      history.language = $('#teachLanguage').value;
      if (!history.doubt) return notice('Type the part you want help with.');
      history.tutor = await api('coach', {
        attempt_id: task.attempt_id,
        language: history.language,
        doubt: history.doubt,
        share: true,
      });
      history.lastDoubt = history.doubt;
      history.doubt = '';
      if (modal.open) showCoach();
      break;
    }
    case 'settings':
      return settings();
    case 'theme': {
      const order = Object.keys(THEMES);
      setTheme(v === 'next' ? order[(order.indexOf(theme()) + 1) % order.length] : v);
      return;
    }
    case 'save': {
      const want = !!$('#ai')?.checked;
      if (task?.engine === 'gemini' && !want && task.period)
        return notice('This part of the pilot uses AI checks. To stop, leave the pilot on the Pilot study page.');
      if (want && !ai) {
        await api('session', { adult: true });
        state.adult = true;
      }
      setAi(want);
      modal.close();
      draw();
      break;
    }
    case 'erase':
      return confirm(
        'Erase your data?',
        'This permanently removes your progress, saved guides and pilot records from Seedhi. It cannot be undone.',
        'delete',
        'Erase my data',
      );
    case 'delete':
      await api('session', null, 'DELETE');
      setAi(false);
      await closePdf();
      resetIdentity(true);
      location.reload();
      break;
    case 'removeFile':
      await closePdf();
      doc = null;
      rows = [];
      draw();
      break;
    case 'read': {
      from = Number($('#from').value);
      to = Number($('#to').value);
      scan = scanValue();
      rows = await extract(from, to, scan);
      draw('.pages');
      break;
    }
    case 'generate': {
      if (!$('#sharePdf')?.checked || acknowledge(a)) return;
      const button = $('#generate');
      $('#mapError').hidden = true;
      button.textContent = 'Building your concept map…';
      try {
        // The box above includes the age statement until this session has made it once.
        if (!state.adult) {
          await api('session', { adult: true });
          state.adult = true;
        }
        guide = await api('study', { pages: rows, share: true });
        draftPages = rows;
        rememberSource();
      } catch (err) {
        const errBox = $('#mapError');
        if (!errBox) throw err;
        errBox.hidden = false;
        errBox.textContent =
          err.message +
          ' Your page selection is still here.' +
          (rows.some((x) => x.text) ? ' Extract locally to continue with text only.' : '');
        return;
      } finally {
        button.textContent = 'Find concepts';
      }
      studyTab = 'guide';
      view = guide.local ? 'notes' : 'path';
      draw();
      break;
    }
    case 'offline':
      guide = extractive(rows, doc.title);
      rememberSource();
      studyTab = 'guide';
      view = guide.local ? 'notes' : 'path';
      draw();
      if (rows.some((r) => r.image))
        notice('Local extraction includes text only. Scanned images need Gemini.');
      break;
    case 'upload':
      await closePdf();
      draftPages = null;
      if (!guide?.code) {
        guide = state.material;
        forgetSource();
      }
      rows = [];
      doc = null;
      studyTab = 'upload';
      draw();
      break;
    case 'guide':
      studyTab = 'guide';
      draw();
      break;
    case 'saved':
      guide = state.material;
      studyTab = 'guide';
      view = guide.local ? 'notes' : 'path';
      draw();
      break;
    case 'view':
      view = v;
      draw();
      break;
    case 'jump':
      if (view !== 'quiz') displaySource(guide.sections[+v]);
      const section = $('#section' + v);
      section.setAttribute('tabindex', '-1');
      requestAnimationFrame(() => {
        section.focus({ preventScroll: true });
        section.scrollIntoView({ block: 'start' });
      });
      break;
    case 'download': {
      const text = [
        guide.title,
        guide.local ? 'Local excerpts' : 'AI-generated study guide · Check against the original pages',
      ];
      for (const r of guide.sections) {
        text.push('', r.heading + ' · Page ' + r.page, r.explanation);
        if (r.hindi) text.push(r.hindi);
        text.push('', r.term + ' — ' + r.definition);
        if (!guide.local)
          text.push(
            'Worked example',
            r.example,
            'Source excerpt' + (r.scan ? ' (check transcription)' : ''),
            r.excerpt,
          );
      }
      text.push('', 'PRACTICE');
      guide.sections.forEach((r, i) => text.push(i + 1 + '. ' + r.question + ' (p. ' + r.page + ')'));
      text.push('', 'ANSWER KEY');
      guide.sections.forEach((r, i) => text.push(i + 1 + '. ' + r.ideas.join(' ')));
      download(
        new Blob(['\ufeff' + text.join('\r\n')], { type: 'text/plain;charset=utf-8' }),
        'Seedhi-study-guide.txt',
      );
      break;
    }
    case 'print':
      window.print();
      break;
    case 'test': {
      const answer = $('[data-card="' + v + '"]')
        .value.trim()
        .toLowerCase();
      $('#test' + v).textContent = !answer
        ? 'Enter a term first.'
        : answer === guide.sections[v].term.toLowerCase()
          ? 'That matches the original passage.'
          : 'Try again or open the answer to check the term.';
      break;
    }
    case 'approve':
      if (!$('#review')?.checked || acknowledge(a)) return;
      await api('study/approve', { material: guide, reviewed: true, remember: !!$('#keep')?.checked });
      await reload();
      guide = state.material;
      rememberSource(materialRows);
      draftPages = null;
      view = 'path';
      draw();
      return act('start:' + guide.code + '-' + state.learner.next.index);
    case 'dropGuide':
      return confirm(
        'Remove this guide?',
        'This removes the chapter and its questions. Your progress stays in My progress until you clear it there.',
        'drop',
        'Remove',
      );
    case 'drop':
      await api('study/remove', {});
      await reload();
      forgetSource();
      guide = null;
      await closePdf();
      rows = [];
      draftPages = null;
      doc = null;
      studyTab = 'upload';
      draw();
      break;
    case 'example':
      return popup(
        'One answer, two kinds of help',
        `<p>Why is the current the same through two resistors in series?</p><blockquote>“Both have the same current.”</blockquote><p>The reason is missing. Seedhi asks “Which path does the charge take?” in English. If it is still missing, it asks the same question in Hindi.</p>
 <div class="tip"><b lang="hi-Latn">“Ek hi raasta hai.”</b><p>You know the reason. You need help to say it in English.</p><b>The current is ___ because charge has ___.</b></div>
 <div class="tip"><b lang="hi-Latn">“Dono mein current same hai.”</b><p>That repeats the first part. The reason itself is missing. Trace a charge through the circuit. Can it bypass a resistor?</p></div>
 <p class="sub">An example to show the idea. Seedhi does this with your own answers.</p>${btn('close', 'Got it')}`,
      );
    case 'sample':
      return act('start:series-1');
    case 'start': {
      if (acknowledge(a)) return;
      if (v.startsWith('pdf') && !state.ai_enabled) return settings();
      if (v.startsWith('pdf') && !ai)
        return aiPrompt(
          'aiStart:' + v,
          'Questions from your own PDF are checked by AI, because the offline check only knows the course units.',
          'Turn on and start',
        );
      openTask(await api('start', { question_id: v, engine: ai ? 'gemini' : 'local' }));
      break;
    }
    case 'ack': {
      if (!$('#ack').checked) return;
      const optIn = !!$('#aiAck')?.checked;
      await api('session', optIn ? { ai_acknowledged: true, adult: true } : { ai_acknowledged: true });
      state.acknowledged = true;
      if (optIn) {
        state.adult = true;
        setAi(true);
      }
      modal.close();
      return act(a.slice(4));
    }
    case 'lesson': {
      popup(
        'Lesson and English words',
        lesson(task.question.topic) + '<div class="line"></div>' + glossary(Object.entries(state.glossary), true),
      );
      if (task.stage === 'english') await api('hint', { attempt_id: task.attempt_id });
      break;
    }
    case 'hint': {
      const r = await api('hint', { attempt_id: task.attempt_id });
      return popup('A small hint', '<p>' + esc(r.hint) + '</p>');
    }
    case 'voice':
      return speak();
    case 'voiceOK':
      voiceOK = true;
      return speak();
    case 'answer':
      return submit();
    case 'skipStep':
      return submit(true);
    case 'confirm':
    case 'update': {
      const action = cmd === 'confirm' ? 'confirm' : 'correct',
        correction = action === 'correct' ? $('#correction').value : null;
      const info = await api('override', { attempt_id: task.attempt_id, action, correction });
      if (info.next) {
        task.next = info.next;
        task.focus = info.focus;
        delete history.tutor;
      }
      task.decision = info.decision;
      task.corrected = info.corrected;
      modal.close();
      draw('#result');
      break;
    }
    case 'correct':
      return popup(
        'What do you think happened?',
        '<p>You know best. Seedhi keeps your choice next to its own label, without your name.</p><label>Choose the closest one<select id="correction">' +
          Object.entries(ownWords)
            .filter(([k]) => k !== task.diagnosis)
            .map(([k, v]) => '<option value="' + k + '">' + esc(v) + '</option>')
            .join('') +
          '</select></label><div class="actions">' +
          btn('update', 'Save correction') +
          '</div>',
      );
    case 'rewrite':
      task.writing = true;
      input = history.first || '';
      draw('.frame[open] input, #answer');
      break;
    case 'next': {
      const q = task.question;
      if (q.topic === 'pdf') {
        await reload();
        if (!state.material || !q.id.startsWith(state.material.code + '-')) return act('back');
        return act('start:' + state.material.code + '-' + state.learner.next.index);
      }
      const last = state.questions.filter((x) => x.topic === q.topic).length;
      return act('start:' + q.topic + '-' + (1 + (q.level % last)));
    }
    case 'enroll':
      if (!$('#enrollOk').checked || ($('#adultPilot') && !$('#adultPilot').checked)) return;
      if (!remember)
        return notice('This browser cannot save your place. Use a normal (not private) window for the pilot.');
      const shareStudy = !!$('#shareStudy').checked;
      await api('session', state.pilot_ai ? { ai_acknowledged: true, adult: true } : { ai_acknowledged: true });
      await api('pilot/enroll', { consent: true, share_study: shareStudy });
      forgetSource();
      guide = null;
      rows = [];
      draftPages = null;
      doc = null;
      studyTab = 'upload';
      await closePdf();
      await reload();
      draw();
      break;
    case 'begin':
      await api('pilot/begin', { period: +v });
      await reload();
      return act('resume');
    case 'resume': {
      const p = state.pilot.find((x) => x.started && !x.finished);
      if (p?.active) {
        // Joining the pilot included consent to AI checks for the Seedhi part.
        if (p.active.engine === 'gemini') setAi(true);
        return openTask(p.active, p.period, p.method === 'usual');
      }
      draw();
      break;
    }
    case 'finish':
      await api('pilot/finish', { period: +v });
      task = null;
      history = {};
      input = '';
      page = 'pilot';
      await reload();
      draw();
      break;
    case 'recall':
      if (!$('#recall').value.trim()) return notice('Write your answer first.');
      await api('pilot/recall', {
        period: +v,
        answer: $('#recall').value,
        closed_book: $('#closed').checked,
        share_answer: !!$('#shareRecall')?.checked,
      });
      await reload();
      draw();
      break;
    case 'csv': {
      download(await api('me/export.csv'), 'seedhi-pilot.csv');
      break;
    }
    case 'retry':
      location.reload();
      break;
  }
}
function download(blob, name) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
const working = {
  generate: 'Building your concept map…',
  read: 'Reading pages…',
  answer: 'Checking your reasoning…',
  approve: 'Saving guide…',
  teach: 'Checking the source…',
  'ack:generate': 'Working…',
};
const live = $('#live');
async function run(fn, el) {
  if (busy) return;
  busy = true;
  const doing = working[el?.dataset.act],
    original = el?.innerHTML,
    held = document.activeElement;
  if (doing) {
    el.textContent = doing;
    live.textContent = doing;
  }
  root.inert = true;
  root.setAttribute('aria-busy', 'true');
  try {
    await fn();
  } catch (err) {
    notice(err.message || 'Please try again.');
  } finally {
    busy = false;
    root.inert = false;
    root.removeAttribute('aria-busy');
    live.textContent = '';
    if (doing && el.isConnected) el.innerHTML = original;
    // The page is inert while it works, which drops the focus. Give it back if nothing else took it.
    if (held?.isConnected && document.activeElement === document.body) held.focus({ preventScroll: true });
  }
}
document.addEventListener('click', (e) => {
  const el = e.target.closest('button[data-act]');
  if (!el || busy) return;
  const a = el.dataset.act;
  if (a !== 'voice') closeMic();
  if (
    modal.open &&
    !['save', 'ack', 'update', 'teach', 'aiStart', 'aiResume', 'hindiGloss', 'theme'].includes(a.split(':')[0])
  )
    modal.close();
  if (a !== 'close') run(() => act(a), el);
});
document.addEventListener('change', (e) => {
  const el = e.target;
  if (el.id === 'file' && el.files[0]) run(() => loadFile(el.files[0]));
  if (el.id === 'rangeSelect' && el.value !== '') {
    const g = doc.groups[+el.value];
    from = g.first;
    to = g.last;
    rows = [];
    run(async () => {
      draw();
      rows = await extract(from, to, scan);
      draw('.pages');
    });
    return;
  }
  const ids = { sharePdf: 'generate', review: 'approve', ack: 'accept', aiOn: 'aiGo', closed: 'recallSubmit' };
  if (ids[el.id] && $('#' + ids[el.id])) $('#' + ids[el.id]).disabled = !el.checked;
  if (['enrollOk', 'adultPilot'].includes(el.id))
    $('#enroll').disabled = !$('#enrollOk').checked || ($('#adultPilot') ? !$('#adultPilot').checked : false);
  if (['from', 'to', 'scan'].includes(el.id)) {
    from = +$('#from').value;
    to = +$('#to').value;
    scan = scanValue();
    rows = [];
    if ($('#selection')) $('#selection').remove();
    if (el.id !== 'scan' && $('#rangeSelect')) $('#rangeSelect').value = '';
  }
});
document.addEventListener('input', (e) => {
  if (e.target.matches('input[data-slot]'))
    (history.slots ??= [])[Number(e.target.dataset.slot)] = e.target.value;
  if (['from', 'to'].includes(e.target.id) && $('#selection')) {
    rows = [];
    $('#selection').remove();
  }
  if (e.target.id === 'doubt') history.doubt = e.target.value;
  if (e.target.id === 'answer') {
    input = e.target.value;
    $('#count').textContent = input.length + ' / 4,000';
    $('#submit').disabled = !input.trim() || !!speech;
  }
});
document.addEventListener('keydown', (e) => {
  if (e.target.id === 'answer' && (e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault();
    $('#submit').click();
  }
});
for (const event of ['dragover', 'drop'])
  document.addEventListener(event, (e) => {
    e.preventDefault();
    if ($('#drop')) $('#drop').classList.toggle('over', event === 'dragover');
    if (event === 'drop' && $('#drop') && e.dataTransfer.files.length)
      run(() => loadFile(e.dataTransfer.files[0]));
  });
document.addEventListener('dragleave', (e) => {
  if (!e.relatedTarget || !$('#drop')?.contains(e.relatedTarget)) $('#drop')?.classList.remove('over');
});
window.addEventListener('pagehide', closeMic);
async function init() {
  if (!window.isSecureContext) throw Error('Use HTTPS or start the local app on this computer.');
  resetIdentity();
  await api('session', {});
  await reload();
  try {
    ai = !!(state.ai_enabled && state.adult && sessionStorage.getItem(aiKey) === '1');
  } catch {
    ai = false;
  }
  if (state.locked || window.location.hash === '#pilot') page = 'pilot';
  else if (window.location.hash === '#progress') page = 'progress';
  else if (state.material) {
    guide = state.material;
    studyTab = 'guide';
    view = 'path';
  }
  draw();
}
init().catch((e) => {
  root.innerHTML =
    '<main class="wrap">' +
    heading('Seedhi could not start', e.message) +
    btn('retry', 'Try again') +
    '</main>';
});
