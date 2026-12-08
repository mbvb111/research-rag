// ResearchRAG front-end — dependency-free vanilla JS.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { token: localStorage.getItem("rr_token"), me: null, profiles: [], conversationId: null, config: {} };

// ---------- API helper ----------
async function api(path, { method = "GET", body, form, raw } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  const res = await fetch(path, { method, headers, body: payload });
  if (res.status === 401 && state.token) { logout(); throw new Error("Session expired — please sign in again."); }
  if (raw) return res;
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    throw new Error(Array.isArray(d) ? d.map((e) => `${e.loc?.slice(-1)[0]}: ${e.msg}`).join("; ") : d || res.statusText);
  }
  return data;
}
const say = (el, text, kind = "error") => { el.textContent = text; el.className = `msg ${kind}`; };

// ---------- Auth ----------
async function boot() {
  state.config = await api("/api/auth/config").catch(() => ({}));
  if (!state.config.allow_self_registration) $("#to-register-wrap").classList.add("hidden");
  if (state.token) {
    try { state.me = await api("/api/auth/me"); return showApp(); } catch { /* fall through */ }
  }
  showAuth();
}

function showAuth() {
  $("#app-view").classList.add("hidden");
  $("#auth-view").classList.remove("hidden");
}

$("#to-register").onclick = (e) => { e.preventDefault(); $("#login-form").classList.add("hidden"); $("#register-form").classList.remove("hidden"); say($("#auth-msg"), ""); };
$("#to-login").onclick = (e) => { e.preventDefault(); $("#register-form").classList.add("hidden"); $("#login-form").classList.remove("hidden"); say($("#auth-msg"), ""); };

$("#login-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const tok = await api("/api/auth/login", { method: "POST", form: new URLSearchParams(new FormData(e.target)) });
    state.token = tok.access_token; localStorage.setItem("rr_token", state.token);
    state.me = await api("/api/auth/me");
    e.target.reset(); showApp();
  } catch (err) { say($("#auth-msg"), err.message); }
};

$("#register-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("/api/auth/register", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
    e.target.reset(); $("#to-login").click();
    say($("#auth-msg"), "Account created — sign in. An admin must add you to a profile before you can ask questions.", "ok");
  } catch (err) { say($("#auth-msg"), err.message); }
};

function logout() {
  state.token = null; state.me = null; state.conversationId = null;
  localStorage.removeItem("rr_token"); showAuth();
}
$("#logout").onclick = logout;

// ---------- Shell ----------
async function showApp() {
  $("#auth-view").classList.add("hidden");
  $("#app-view").classList.remove("hidden");
  const isAdmin = state.me.role === "admin";
  $$(".admin-only").forEach((el) => el.classList.toggle("hidden", !isAdmin));
  $("#who").textContent = `${state.me.full_name || state.me.username}${isAdmin ? " · admin" : ""}`;
  $("#llm-mode").textContent = state.config.llm_provider === "openai" ? "LLM answers" : "Extractive mode";
  await loadProfiles();
  switchTab("chat");
}

$$("#tabs button").forEach((b) => (b.onclick = () => switchTab(b.dataset.tab)));
function switchTab(name) {
  $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((t) => t.classList.toggle("hidden", t.id !== `tab-${name}`));
  ({ chat: loadConversations, papers: loadPapers, admin: loadAdmin, account: loadAccount })[name]?.();
}

async function loadProfiles() {
  state.profiles = await api("/api/profiles");
  const opts = state.profiles.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
  $("#chat-profile").innerHTML = `<option value="">All my profiles (${state.profiles.length})</option>` + opts;
  $("#upload-profile").innerHTML = opts;
}

// ---------- Chat ----------
async function loadConversations() {
  const convs = await api("/api/chat/conversations");
  $("#conv-list").innerHTML = convs.map((c) => `
    <li class="${c.id === state.conversationId ? "active" : ""}">
      <a href="#" data-id="${c.id}" title="${esc(c.title)}">${esc(c.title)}</a>
      <button data-del="${c.id}" title="Delete">✕</button>
    </li>`).join("") || `<li class="muted" style="padding:.4rem">No saved questions yet.</li>`;
  $$("#conv-list a").forEach((a) => (a.onclick = (e) => { e.preventDefault(); openConversation(+a.dataset.id); }));
  $$("#conv-list [data-del]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Delete this conversation?")) return;
    await api(`/api/chat/conversations/${b.dataset.del}`, { method: "DELETE" });
    if (+b.dataset.del === state.conversationId) newChat();
    loadConversations();
  }));
}

function newChat() {
  state.conversationId = null;
  $("#messages").innerHTML = `<div class="empty">Ask something like <em>"What dataset did they evaluate on?"</em> or <em>"Compare the methods used across these papers."</em></div>`;
  $$("#conv-list li").forEach((li) => li.classList.remove("active"));
  $("#question").focus();
}
$("#new-chat").onclick = newChat;

async function openConversation(id) {
  state.conversationId = id;
  const msgs = await api(`/api/chat/conversations/${id}`);
  $("#messages").innerHTML = "";
  msgs.forEach((m) => addBubble(m.role, m.content, m.sources));
  loadConversations();
}

function renderAnswer(text) {
  return esc(text).replace(/\[(\d+)\]/g, '<span class="cite" data-n="$1">[$1]</span>');
}

function addBubble(role, content, sources = []) {
  $(".empty", $("#messages"))?.remove();
  const div = document.createElement("div");
  div.className = `bubble ${role}`;
  div.innerHTML = role === "assistant" ? renderAnswer(content) : esc(content);
  if (role === "assistant" && sources.length) {
    const src = document.createElement("div");
    src.className = "sources";
    src.innerHTML = sources.map((s, i) => `
      <details data-n="${i + 1}">
        <summary>[${i + 1}] <b>${esc(s.title)}</b> · p.${s.page} · relevance ${s.score.toFixed(2)}
          · <a href="#" data-doc="${s.document_id}">open paper</a></summary>
        <p>${esc(s.snippet)}…</p>
      </details>`).join("");
    div.appendChild(src);
    $$(".cite", div).forEach((c) => (c.onclick = () => {
      const d = $(`details[data-n="${c.dataset.n}"]`, div);
      if (d) { d.open = true; d.classList.remove("flash"); void d.offsetWidth; d.classList.add("flash"); }
    }));
    $$("a[data-doc]", div).forEach((a) => (a.onclick = (e) => { e.preventDefault(); openPaper(a.dataset.doc); }));
  }
  $("#messages").appendChild(div);
  $("#messages").scrollTop = $("#messages").scrollHeight;
  return div;
}

$("#question").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#ask-form").requestSubmit(); }
});

$("#ask-form").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("#question").value.trim();
  if (q.length < 3) return;
  $("#question").value = "";
  addBubble("user", q);
  const pending = addBubble("assistant", "Searching your papers…");
  pending.classList.add("typing");
  $("#ask-btn").disabled = true;
  try {
    const pid = $("#chat-profile").value;
    const res = await api("/api/chat/ask", {
      method: "POST",
      body: { question: q, profile_id: pid ? +pid : null, conversation_id: state.conversationId },
    });
    pending.remove();
    addBubble("assistant", res.answer, res.sources);
    const isNew = !state.conversationId;
    state.conversationId = res.conversation_id;
    if (isNew) loadConversations();
  } catch (err) {
    pending.classList.remove("typing");
    pending.textContent = `⚠ ${err.message}`;
  } finally { $("#ask-btn").disabled = false; }
};

async function openPaper(id) {
  const res = await api(`/api/documents/${id}/file`, { raw: true });
  if (!res.ok) return alert("Could not open paper");
  window.open(URL.createObjectURL(await res.blob()), "_blank");
}

// ---------- Papers ----------
async function loadPapers() {
  const canUpload = state.me.role === "admin" || state.profiles.length > 0;
  $("#upload-panel").classList.toggle("hidden", !canUpload);
  const docs = await api("/api/documents");
  const pname = Object.fromEntries(state.profiles.map((p) => [p.id, p.name]));
  $("#paper-rows").innerHTML = docs.map((d) => `
    <tr>
      <td><a href="#" data-open="${d.id}">${esc(d.title)}</a><br><small class="muted">${esc(d.filename)}</small></td>
      <td>${esc(d.authors)}</td><td>${d.year ?? ""}</td>
      <td><span class="tag">${esc(pname[d.profile_id] ?? d.profile_id)}</span></td>
      <td>${d.num_pages}</td><td>${d.num_chunks}</td>
      <td><button class="small danger" data-del="${d.id}">Delete</button></td>
    </tr>`).join("") || `<tr><td colspan="7" class="muted">No papers yet.</td></tr>`;
  $$("#paper-rows [data-open]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); openPaper(a.dataset.open); }));
  $$("#paper-rows [data-del]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Delete this paper and its index?")) return;
    try { await api(`/api/documents/${b.dataset.del}`, { method: "DELETE" }); loadPapers(); }
    catch (err) { alert(err.message); }
  }));
}

$("#upload-form").onsubmit = async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  if (!fd.get("year")) fd.delete("year");
  const btn = $("button", e.target);
  btn.disabled = true; say($("#upload-msg"), "Uploading and indexing… large PDFs can take a minute.", "ok");
  try {
    const d = await api("/api/documents", { method: "POST", form: fd });
    say($("#upload-msg"), `Indexed "${d.title}" — ${d.num_pages} pages, ${d.num_chunks} chunks.`, "ok");
    e.target.reset(); await loadProfiles(); loadPapers();
  } catch (err) { say($("#upload-msg"), err.message); }
  finally { btn.disabled = false; }
};

// ---------- Admin ----------
let allProfiles = [];
async function loadAdmin() {
  const [profiles, users] = await Promise.all([api("/api/profiles"), api("/api/users")]);
  allProfiles = profiles;
  $("#profile-rows").innerHTML = profiles.map((p) => `
    <tr>
      <td><b>${esc(p.name)}</b><br><small class="muted">${esc(p.description)}</small></td>
      <td>${p.member_count}</td><td>${p.document_count}</td>
      <td><button class="small danger" data-delp="${p.id}">Delete</button></td>
    </tr>`).join("") || `<tr><td colspan="4" class="muted">Create your first profile.</td></tr>`;
  $$("[data-delp]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Delete this profile AND all papers in it? This cannot be undone.")) return;
    await api(`/api/profiles/${b.dataset.delp}`, { method: "DELETE" });
    await loadProfiles(); loadAdmin();
  }));

  $("#user-form-profiles").innerHTML = checkboxes(profiles, []);
  $("#user-rows").innerHTML = users.map((u) => `
    <tr>
      <td><b>${esc(u.username)}</b><br><small class="muted">${esc(u.email)}</small></td>
      <td><span class="tag ${u.role === "admin" ? "admin" : ""}">${u.role}</span></td>
      <td>${u.profiles.map((p) => `<span class="tag">${esc(p.name)}</span>`).join("") || '<small class="muted">none</small>'}</td>
      <td>${u.is_active ? "Active" : '<span class="tag off">Disabled</span>'}</td>
      <td><button class="small" data-edit="${u.id}">Edit</button>
          ${u.id !== state.me.id ? `<button class="small danger" data-delu="${u.id}">Delete</button>` : ""}</td>
    </tr>`).join("");
  $$("[data-edit]").forEach((b) => (b.onclick = () => editUser(users.find((u) => u.id === +b.dataset.edit))));
  $$("[data-delu]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Delete this user and their saved conversations?")) return;
    try { await api(`/api/users/${b.dataset.delu}`, { method: "DELETE" }); loadAdmin(); }
    catch (err) { say($("#admin-msg"), err.message); }
  }));
}

const checkboxes = (profiles, selected) => profiles.map((p) => `
  <label><input type="checkbox" value="${p.id}" ${selected.includes(p.id) ? "checked" : ""}/> ${esc(p.name)}</label>`).join("")
  || '<small class="muted">No profiles yet</small>';
const checkedIds = (el) => $$("input:checked", el).map((i) => +i.value);

$("#profile-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("/api/profiles", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
    e.target.reset(); await loadProfiles(); loadAdmin();
  } catch (err) { alert(err.message); }
};

$("#user-form").onsubmit = async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target));
  body.profile_ids = checkedIds($("#user-form-profiles"));
  try {
    await api("/api/users", { method: "POST", body });
    say($("#admin-msg"), `Created ${body.username}. Share the temporary password securely.`, "ok");
    e.target.reset(); loadAdmin();
  } catch (err) { say($("#admin-msg"), err.message); }
};

function editUser(u) {
  const dlg = $("#edit-user"), f = $("#edit-user-form");
  $("#edit-user-name").textContent = u.username;
  f.role.value = u.role; f.is_active.checked = u.is_active; f.password.value = "";
  $("#edit-user-profiles").innerHTML = checkboxes(allProfiles, u.profiles.map((p) => p.id));
  dlg.onclose = async () => {
    if (dlg.returnValue !== "save") return;
    const body = { role: f.role.value, is_active: f.is_active.checked, profile_ids: checkedIds($("#edit-user-profiles")) };
    if (f.password.value) body.password = f.password.value;
    try { await api(`/api/users/${u.id}`, { method: "PATCH", body }); say($("#admin-msg"), `Updated ${u.username}.`, "ok"); }
    catch (err) { say($("#admin-msg"), err.message); }
    loadAdmin();
  };
  dlg.showModal();
}

// ---------- Account ----------
async function loadAccount() {
  state.me = await api("/api/auth/me");
  const m = state.me;
  $("#account-info").innerHTML = `
    <dt>Username</dt><dd>${esc(m.username)}</dd>
    <dt>Email</dt><dd>${esc(m.email)}</dd>
    <dt>Role</dt><dd>${esc(m.role)}</dd>
    <dt>Profiles</dt><dd>${m.profiles.map((p) => `<span class="tag">${esc(p.name)}</span>`).join("") || "None yet — ask an admin"}</dd>`;
}

$("#pw-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("/api/auth/change-password", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
    e.target.reset(); say($("#pw-msg"), "Password updated.", "ok");
  } catch (err) { say($("#pw-msg"), err.message); }
};

boot();
