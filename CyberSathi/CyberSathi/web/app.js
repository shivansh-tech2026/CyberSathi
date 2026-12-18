/* CyberSathi — frontend logic */
const $ = id => document.getElementById(id);

let qs = [], hi = false, last = null;

// ---------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------

const node = (tag, text, parent) => {
  const e = document.createElement(tag);
  e.textContent = text;
  parent.append(e);
  return e;
};

// H-4: read the FastAPI error detail from the response body before throwing
async function api(path, options = {}) {
  const r = await fetch('/api/' + path, options);
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try {
      const body = await r.json();
      if (body && body.detail) {
        msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      }
    } catch (_) { /* ignore JSON parse failure — keep the status-code message */ }
    throw new Error(msg);
  }
  return r.json();
}

// H-5 / accessibility: errors go to the status bar with role=alert semantics
function showError(e) {
  const el = $('status');
  el.textContent = e.message;
  el.hidden = false;
}

function clearError() {
  const el = $('status');
  el.textContent = '';
  el.hidden = true;
}

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------

function page(id) {
  document.querySelectorAll('main section').forEach(s => s.hidden = s.id !== id);
  clearError();
  if (id === 'history') historyView().catch(showError);
}

document.querySelectorAll('[data-page]').forEach(b => b.onclick = () => page(b.dataset.page));
$('theme').onclick = () => document.body.classList.toggle('dark');

// ---------------------------------------------------------------------------
// Checkup form
// ---------------------------------------------------------------------------

function renderQuestions() {
  const old = qs.map((_, i) => document.querySelector(`input[name="q${i}"]:checked`)?.value);
  $('questions').replaceChildren();
  qs.forEach((q, i) => {
    const f = node('fieldset', '', $('questions'));
    f.className = 'question';
    node('legend', `${i + 1}. ${hi ? q.hi : q.en}`, f);
    ['yes', 'no'].forEach(v => {
      const l = node('label', '', f);
      const r = document.createElement('input');
      r.type = 'radio';
      r.name = 'q' + i;
      r.value = v;
      r.required = true;
      r.checked = old[i] === v;
      // C-4: quoted attribute selector — use DOM property, not selector
      l.append(r, hi ? (v === 'yes' ? ' Haan' : ' Nahi') : ' ' + v);
    });
  });
}

$('lang').onclick = () => { hi = !hi; renderQuestions(); };

api('questions').then(q => { qs = q; renderQuestions(); }).catch(showError);

// C-4: guard against demo() being called before questions have loaded
function demo(safe) {
  if (!qs.length) return;
  qs.forEach((_, i) => {
    // C-4: use DOM property assignment, not an unquoted attribute selector
    const val = (safe || i % 4 === 0) ? 'yes' : 'no';
    const radio = document.querySelector(`input[name="q${i}"][value="${val}"]`);
    if (radio) radio.checked = true;
  });
}

$('safe').onclick = () => demo(true);
$('risky').onclick = () => demo(false);
$('reset').onclick = () => $('assessment').reset();

const payload = answers => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ answers })
});

$('assessment').onsubmit = async e => {
  e.preventDefault();
  clearError();
  try {
    last = qs.map((_, i) => document.querySelector(`input[name="q${i}"]:checked`).value === 'yes');
    const r = await api('assessment', payload(last));
    show(r, last);  // C-5: pass answers as argument so show() doesn't rely on global `last`
    page('home');
  } catch (err) {
    showError(err);
  }
};

// ---------------------------------------------------------------------------
// Results display
// C-5: `answers` is passed explicitly — no reliance on the global `last`
// ---------------------------------------------------------------------------

function show(r, answers) {
  const box = $('result');
  box.replaceChildren();
  const p = node('article', '', box);
  node('h2', 'Your digital safety score', p);
  node('div', `${r.score}/100`, p).className = 'score';
  node('p', `Estimated risk: ${r.risk}`, p);
  Object.entries(r.categories).forEach(([k, v]) => {
    node('p', `${k}: ${v}%`, p);
    const bar = node('progress', '', p);
    bar.max = 100;
    bar.value = v;
  });
  node('h2', 'Your action plan', p);
  (r.recommendations.length ? r.recommendations : ['Maintain your current safety practices.']).forEach(s => {
    const row = node('p', '', p);
    const l = node('label', '', row);
    const c = document.createElement('input');
    c.type = 'checkbox';
    l.append(c, ' ' + s);
  });
  const btn = node('button', 'Download PDF report', p);
  btn.onclick = async () => {
    clearError();
    try {
      const response = await fetch('/api/report', payload(answers));
      if (!response.ok) throw new Error('Report failed');
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = 'CyberSathi-report.pdf';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      showError(err);
    }
  };
}

// ---------------------------------------------------------------------------
// Safety tools (password, URL, message) — purely client-side, no changes needed
// ---------------------------------------------------------------------------

$('password').oninput = () => {
  const p = $('password').value;
  let n = Number(p.length >= 12) + Number(p.length >= 16) +
          Number(/[a-z]/.test(p) && /[A-Z]/.test(p)) +
          Number(/\d/.test(p)) +
          Number(/[^a-zA-Z0-9]/.test(p));
  if (/password|123456|qwerty/i.test(p)) n = 0;
  $('strength').textContent = !p ? '' :
    `Estimated strength: ${n >= 4 ? 'Stronger' : n >= 2 ? 'Moderate' : 'Weak'}. Prefer long, unique passwords.`;
};

$('urlcheck').onclick = () => {
  try {
    const u = new URL($('url').value);
    if (!['http:', 'https:'].includes(u.protocol)) throw new Error();
    const w = [];
    if (u.protocol === 'http:') w.push('Unencrypted HTTP');
    if (u.username || u.password) w.push('Embedded credentials');
    if (u.hostname.split('.').length > 4) w.push('Many subdomains');
    if (u.hostname.includes('xn--')) w.push('Internationalized domain: verify spelling');
    $('urlresult').textContent = (w.join('; ') || 'No selected warning signs found') + '. Verify the destination independently.';
  } catch {
    $('urlresult').textContent = 'Enter a valid HTTP or HTTPS URL.';
  }
};

$('msgcheck').onclick = () => {
  const s = $('message').value;
  const w = [
    [/otp|pin|password/i,         'Credential request'],
    [/urgent|immediately|blocked/i,'Urgency'],
    [/lottery|prize|refund/i,      'Reward or refund claim'],
    [/click|https?:/i,             'Link request'],
  ].filter(([rx]) => rx.test(s)).map(([, t]) => t);
  $('msgresult').textContent = (w.join('; ') || 'No selected warning signs found') + '. Verify through official channels.';
};

// ---------------------------------------------------------------------------
// Awareness quiz
// ---------------------------------------------------------------------------

$('right').onclick = () => $('quizresult').textContent = 'Correct. Never share an OTP.';
$('wrong').onclick = () => $('quizresult').textContent = 'Unsafe. Refuse and verify independently.';

// ---------------------------------------------------------------------------
// History
// ---------------------------------------------------------------------------

async function historyView() {
  const r = await api('history');
  $('records').replaceChildren();
  if (!r.length) {
    node('p', 'No saved assessments.', $('records'));
    return;
  }
  r.forEach(x => node('article', `${x.created} UTC \u2014 ${x.score}/100 \u2014 ${x.risk} risk`, $('records')));
}

$('clear').onclick = async () => {
  clearError();
  try {
    await api('history', { method: 'DELETE' });
    await historyView();
  } catch (err) {
    showError(err);
  }
};
