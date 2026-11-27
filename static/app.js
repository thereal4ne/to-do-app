const authView = document.querySelector('#auth-view');
const notesView = document.querySelector('#notes-view');
const accountBar = document.querySelector('#account-bar');
const authForm = document.querySelector('#auth-form');
let authMode = 'login';

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || 'Something went wrong. Please try again.');
  return body;
}

function showMessage(id, text = '') {
  const el = document.getElementById(id);
  el.textContent = text;
  el.classList.toggle('visible', Boolean(text));
}

function showApp(user) {
  // Do not keep credentials in the hidden form after authentication.
  authForm.reset();
  authView.classList.add('hidden');
  notesView.classList.remove('hidden');
  accountBar.classList.remove('hidden');
  document.querySelector('#welcome').textContent = user.username;
  document.querySelector('#avatar').textContent = user.username.slice(0, 1).toUpperCase();
  loadNotes();
  checkHealth();
}

function showAuth() {
  // Logout returns to a fresh form instead of leaving the prior password in
  // the page's DOM, where it could be exposed by a shared device or screen.
  authForm.reset();
  document.querySelector('#password').value = '';
  document.querySelector('#password').autocomplete = 'off';
  showMessage('auth-message');
  notesView.classList.add('hidden');
  accountBar.classList.add('hidden');
  authView.classList.remove('hidden');
}

function setMode(mode) {
  authMode = mode;
  document.querySelectorAll('.tab').forEach(tab => {
    const selected = tab.dataset.mode === mode;
    tab.classList.toggle('active', selected);
    tab.setAttribute('aria-selected', String(selected));
  });
  const register = mode === 'register';
  document.querySelector('#auth-title').textContent = register ? 'Let’s make it yours.' : 'Good to have you back.';
  document.querySelector('#auth-subtitle').textContent = register ? 'Create an account and start collecting your thoughts.' : 'Pick up right where your thoughts left off.';
  document.querySelector('#auth-submit').textContent = register ? 'Create account' : 'Log in';
  document.querySelector('#password').autocomplete = register ? 'new-password' : 'off';
  showMessage('auth-message');
}

document.querySelectorAll('.tab').forEach(tab => tab.addEventListener('click', () => setMode(tab.dataset.mode)));

authForm.addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.currentTarget.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const data = Object.fromEntries(new FormData(event.currentTarget));
    const result = await api(`/api/${authMode}`, { method: 'POST', body: JSON.stringify(data) });
    showApp(result.user);
  } catch (error) {
    showMessage('auth-message', error.message);
  } finally { button.disabled = false; }
});

document.querySelector('#logout-button').addEventListener('click', async () => {
  try { await api('/api/logout', { method: 'POST' }); showAuth(); }
  catch (error) { toast(error.message); }
});

async function checkHealth() {
  const badge = document.querySelector('#db-badge');
  try {
    const result = await api('/api/health');
    badge.classList.add('connected');
    document.querySelector('#db-status').textContent = result.database === 'postgresql' ? 'Connected to PostgreSQL' : 'Connected';
  } catch (_) {
    badge.classList.remove('connected');
    document.querySelector('#db-status').textContent = 'Database unavailable';
  }
}

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return 'Just now';
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(date);
}

async function loadNotes() {
  const list = document.querySelector('#notes-list');
  try {
    const { notes } = await api('/api/notes');
    document.querySelector('#notes-count').innerHTML = `Your notes <span>${notes.length}</span>`;
    if (!notes.length) {
      list.innerHTML = '<div class="empty-state"><span class="empty-icon">✳</span><h3>A fresh page.</h3><p>Your first note can start right here.</p></div>';
      return;
    }
    list.innerHTML = notes.map(note => `<article class="note-card"><div class="note-meta"><span class="tag">${escapeHtml(note.tag)}</span><button class="delete-button" data-id="${note.id}" aria-label="Delete note" title="Delete note">×</button></div><p class="note-title">${escapeHtml(note.title)}</p><time>${formatDate(note.created_at)}</time></article>`).join('');
    list.querySelectorAll('.delete-button').forEach(button => button.addEventListener('click', () => deleteNote(button.dataset.id)));
  } catch (error) { toast(error.message); }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

document.querySelector('#note-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const title = document.querySelector('#note-title').value.trim();
  const tag = document.querySelector('#note-tag').value.trim() || 'general';
  if (!title) { showMessage('note-message', 'Write a little something first.'); return; }
  try {
    await api('/api/notes', { method: 'POST', body: JSON.stringify({ title, tag }) });
    form.reset();
    document.querySelector('#note-tag').value = 'general';
    showMessage('note-message');
    loadNotes();
    toast('Note saved.');
  } catch (error) { showMessage('note-message', error.message); }
});

async function deleteNote(id) {
  try { await api(`/api/notes/${id}`, { method: 'DELETE' }); loadNotes(); toast('Note deleted.'); }
  catch (error) { toast(error.message); }
}

let toastTimer;
function toast(text) {
  const el = document.querySelector('#toast');
  el.textContent = text;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
}

api('/api/me').then(({ user }) => showApp(user)).catch(showAuth);
