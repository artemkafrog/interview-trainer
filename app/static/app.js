"use strict";

/* ---------- state and helpers ---------- */

const state = { token: localStorage.getItem("token"), user: null };
const $app = document.getElementById("app");
const $nav = document.getElementById("nav");
const $toast = document.getElementById("toast");

const ACCEPT = [
  ".txt", ".md", ".pdf", ".docx", ".png", ".jpg", ".jpeg", ".webp", ".gif",
  ".py", ".js", ".ts", ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".cs",
  ".php", ".rb", ".swift", ".sql", ".sh", ".json", ".yaml", ".yml",
].join(",");

const KIND = { theory: "Теория", practice: "Практика" };
const LEVEL = { junior: "Junior", middle: "Middle", senior: "Senior" };
const SUBMISSION_STATUS = {
  uploaded: "В очереди…",
  processing: "Модель разбирает файлы…",
  done: "Готово",
  failed: "Ошибка",
};

/** Create a DOM element; children may be nodes, strings or arrays. */
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value == null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (value === true) el.setAttribute(key, "");
    else el.setAttribute(key, value);
  }
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(child));
  }
  return el;
}

/**
 * Replace the children of `root`. Unlike Element.replaceChildren it accepts
 * nested arrays and skips null/false, so `cond && h(...)` is safe.
 */
function mount(root, ...children) {
  root.replaceChildren(
    ...children.flat(Infinity).filter((c) => c != null && c !== false),
  );
}

/** Light/dark theme: the choice is remembered; the default is light. */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const button = document.getElementById("theme-toggle");
  if (button) {
    const label = theme === "dark" ? "Включить светлую тему"
      : "Включить тёмную тему";
    button.setAttribute("aria-label", label);
    button.title = label;
  }
}

function initTheme() {
  applyTheme(document.documentElement.dataset.theme === "dark"
    ? "dark" : "light");
  document.getElementById("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark"
      ? "light" : "dark";
    applyTheme(next);
    try { localStorage.setItem("theme", next); } catch (_) { /* private mode */ }
  });
}
initTheme();

/** Render Markdown safely (sanitized); falls back to plain text. */
// LaTeX formulas: \( ... \), \[ ... \] and $$ ... $$. A single $ is not
// treated as math on purpose, so prices and shell code stay untouched.
const MATH_PATTERN = /\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)/g;
const MATH_OPTIONS = {
  delimiters: [
    { left: "$$", right: "$$", display: true },
    { left: "\\[", right: "\\]", display: true },
    { left: "\\(", right: "\\)", display: false },
  ],
  throwOnError: false,
};

function escapeHtml(text) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

/**
 * Render Markdown (with LaTeX formulas) safely. Formulas are set aside
 * before Markdown parsing, because it would eat the backslashes, and put
 * back as escaped text after sanitizing; KaTeX then typesets them.
 */
function md(text) {
  const box = h("div", { class: "md" });
  const source = text || "";
  if (window.marked && window.DOMPurify) {
    const formulas = [];
    const masked = source.replace(MATH_PATTERN, (formula) => {
      formulas.push(formula);
      return `XMATHX${formulas.length - 1}XENDX`;
    });
    const html = DOMPurify.sanitize(marked.parse(masked));
    box.innerHTML = html.replace(/XMATHX(\d+)XENDX/g,
      (_, index) => escapeHtml(formulas[Number(index)]));
    if (window.renderMathInElement) {
      window.renderMathInElement(box, MATH_OPTIONS);
    }
  } else {
    box.textContent = source;
  }
  return box;
}

let toastTimer = null;
function toast(message, isError = false) {
  $toast.textContent = message;
  $toast.className = "show" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($toast.className = ""), 3500);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let body = options.body;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  }
  const response = await fetch(path, {
    method: options.method || "GET", headers, body,
  });
  if (response.status === 401 && state.token) {
    logout(false);
    throw new Error("Сессия истекла, войдите снова");
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = await response.json();
      detail = typeof data.detail === "string"
        ? data.detail : JSON.stringify(data.detail);
    } catch (_) { /* keep statusText */ }
    throw new Error(detail);
  }
  return response.json();
}

/** Wrap a handler so that errors become toasts. */
function safe(handler) {
  return async (event) => {
    try { await handler(event); } catch (err) { toast(err.message, true); }
  };
}

const isAdmin = () => state.user && state.user.role === "admin";

/* ---------- auth ---------- */

async function loadUser() {
  if (!state.token) return;
  try { state.user = await api("/auth/me"); } catch (_) { logout(false); }
}

function logout(redirect = true) {
  localStorage.removeItem("token");
  state.token = null;
  state.user = null;
  renderNav();
  if (redirect) location.hash = "#/login";
}

function renderNav() {
  mount($nav, 
    h("a", { href: "#/" }, "Позиции"),
    isAdmin() && h("a", { href: "#/review" }, "Модерация"),
    state.user
      ? [h("span", { class: "muted" }, state.user.email),
         h("button", { onclick: () => logout() }, "Выйти")]
      : h("a", { href: "#/login" }, "Войти"),
  );
}

async function login(email, password) {
  const form = new URLSearchParams({ username: email, password });
  const data = await api("/auth/login", { method: "POST", body: form });
  state.token = data.access_token;
  localStorage.setItem("token", state.token);
  await loadUser();
  renderNav();
}

/* ---------- pages ---------- */

function pageLogin() {
  const email = h("input", { type: "email", required: true });
  const password = h("input", { type: "password", required: true,
    minlength: 8 });
  const submit = safe(async (event) => {
    event.preventDefault();
    const mode = event.submitter && event.submitter.dataset.mode;
    if (mode === "register") {
      await api("/auth/register", {
        method: "POST", json: { email: email.value, password: password.value },
      });
    }
    await login(email.value, password.value);
    location.hash = "#/";
  });
  mount($app, 
    h("h1", {}, "Вход"),
    h("form", { class: "card stack", onsubmit: submit },
      h("div", {}, h("label", {}, "Email"), email),
      h("div", {}, h("label", {}, "Пароль (от 8 символов)"), password),
      h("div", { class: "row" },
        h("button", { class: "primary", "data-mode": "login" }, "Войти"),
        h("button", { "data-mode": "register" }, "Зарегистрироваться")),
    ),
  );
}

async function pageHome() {
  const positions = await api("/positions");
  const children = [
    h("h1", {}, "Позиции"),
    h("p", { class: "muted" }, "Выберите позицию, чтобы тренироваться " +
      "или пополнить каталог своими вопросами."),
  ];
  children.push(positions.length
    ? h("div", { class: "grid" }, positions.map((p) =>
        h("a", { class: "card", href: `#/position/${p.id}` },
          h("h3", {}, p.title),
          h("div", { class: "muted" }, p.description),
          h("div", { class: "card-meta" },
            h("span", { class: "pill" }, `Заданий: ${p.tasks_count}`)))))
    : h("p", { class: "muted" }, "Пока нет ни одной позиции."));
  if (isAdmin()) children.push(positionForm());
  mount($app, ...children);
}

function positionForm() {
  const title = h("input", { required: true });
  const slug = h("input", { required: true, pattern: "[a-z0-9\\-]+",
    placeholder: "python-backend" });
  const description = h("textarea", {});
  const submit = safe(async (event) => {
    event.preventDefault();
    await api("/positions", { method: "POST", json: {
      title: title.value, slug: slug.value, description: description.value,
    } });
    toast("Позиция создана");
    await pageHome();
  });
  return h("form", { class: "card stack", onsubmit: submit },
    h("h2", {}, "Новая позиция (админ)"),
    h("div", {}, h("label", {}, "Название"), title),
    h("div", {}, h("label", {}, "Slug (латиница, цифры, дефис)"), slug),
    h("div", {}, h("label", {}, "Описание"), description),
    h("button", { class: "primary" }, "Создать"));
}

async function pagePosition(id) {
  const position = await api(`/positions/${id}`);
  const LIMIT = 20;
  let offset = 0;
  const filters = { kind: "", difficulty: "" };

  const list = h("div", { class: "stack" });
  const more = h("button", { onclick: safe(() => load(false)) },
    "Показать ещё");

  async function load(reset) {
    if (reset) { offset = 0; list.replaceChildren(); }
    const params = new URLSearchParams({ limit: LIMIT, offset });
    if (filters.kind) params.set("kind", filters.kind);
    if (filters.difficulty) params.set("difficulty", filters.difficulty);
    const page = await api(`/positions/${id}/tasks?${params}`);
    page.items.forEach((task) => list.append(taskCard(task)));
    offset += page.items.length;
    more.hidden = offset >= page.total;
    if (reset && !page.items.length) {
      list.append(h("p", { class: "muted" },
        "Заданий пока нет. Загрузите файлы выше, чтобы добавить."));
    }
  }

  const select = (name, options) => h("select", {
    onchange: safe((e) => { filters[name] = e.target.value; return load(true); }),
  }, h("option", { value: "" }, "Все"),
    Object.entries(options).map(([v, t]) => h("option", { value: v }, t)));

  mount($app, 
    h("a", { href: "#/" }, "← Все позиции"),
    h("h1", {}, position.title),
    h("p", { class: "muted" }, position.description),
    uploadPanel(id, () => load(true)),
    h("h2", {}, "Задания"),
    h("div", { class: "row" },
      h("div", {}, h("label", {}, "Тип"), select("kind", KIND)),
      h("div", {}, h("label", {}, "Уровень"), select("difficulty", LEVEL))),
    list, more,
  );
  await load(true);
}

function taskCard(task) {
  const body = h("div", { class: "answer", hidden: true });
  if (task.answer) body.append(h("h3", {}, "Ответ"), md(task.answer));
  if (task.solution) {
    body.append(h("h3", {}, "Решение"), md(task.solution));
  } else if (task.kind === "practice") {
    body.append(solutionForm(task, () => card.remove()));
  }
  if (!task.answer && !task.solution && task.kind !== "practice") {
    body.append(h("p", { class: "muted" }, "Ответа нет."));
  }
  const toggle = h("button", { onclick: () => {
    body.hidden = !body.hidden;
    toggle.textContent = body.hidden ? "Показать ответ" : "Скрыть ответ";
  } }, "Показать ответ");

  const card = h("article", { class: "card" },
    h("div", { class: "row" },
      h("span", { class: `badge ${task.kind}` }, KIND[task.kind]),
      h("span", { class: "badge" }, LEVEL[task.difficulty]),
      task.topics.map((t) => h("span", { class: "badge" }, t))),
    h("h3", {}, task.title),
    md(task.question),
    h("div", { class: "row" }, toggle),
    body);
  return card;
}

function solutionForm(task, onDone) {
  if (!state.user) {
    return h("p", { class: "muted" },
      "Решения нет. Войдите, чтобы добавить своё.");
  }
  const text = h("textarea", { placeholder: "Решение в Markdown…" });
  const lang = h("input", { placeholder: "Язык (python, sql…)" });
  const submit = safe(async (event) => {
    event.preventDefault();
    await api(`/tasks/${task.id}/solution`, { method: "PUT", json: {
      solution: text.value, code_language: lang.value || null,
    } });
    toast("Решение отправлено на проверку");
    onDone();
  });
  return h("form", { class: "stack", onsubmit: submit },
    h("p", { class: "muted" }, "Решения нет — можно добавить своё."),
    text, lang, h("button", { class: "primary" }, "Отправить"));
}

function uploadPanel(positionId, onFinished) {
  if (!state.user) {
    return h("div", { class: "card" },
      h("a", { href: "#/login" }, "Войдите"),
      ", чтобы добавлять вопросы и задания.");
  }
  const input = h("input", { type: "file", multiple: true, accept: ACCEPT });
  const status = h("p", { class: "muted" });
  const button = h("button", { class: "primary" }, "Загрузить");

  const submit = safe(async (event) => {
    event.preventDefault();
    if (!input.files.length) return toast("Выберите файлы", true);
    const data = new FormData();
    [...input.files].forEach((f) => data.append("files", f));
    button.disabled = true;
    try {
      const sub = await api(`/positions/${positionId}/submissions`, {
        method: "POST", body: data,
      });
      await poll(sub.id, status);
      input.value = "";
      await onFinished();
    } finally {
      button.disabled = false;
    }
  });

  return h("form", { class: "card stack", onsubmit: submit },
    h("h2", {}, "Добавить вопросы и задания"),
    h("p", { class: "muted" },
      "Текст, PDF, DOCX, скриншоты, файлы с кодом. Модель сама выделит " +
      "вопросы и задания; сомнительные уйдут на проверку админам."),
    h("div", { class: "dropzone" }, input), button, status);
}

async function poll(submissionId, statusEl) {
  for (;;) {
    const sub = await api(`/submissions/${submissionId}`);
    const done = sub.status === "done" || sub.status === "failed";
    statusEl.className = sub.status === "failed" ? "status-bad"
      : sub.status === "done" ? "status-ok" : "muted";
    statusEl.textContent = SUBMISSION_STATUS[sub.status] +
      (sub.error ? ` (${sub.error})` : "");
    if (done || !document.body.contains(statusEl)) return sub;
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
}

async function pageReview() {
  if (!isAdmin()) {
    mount($app, h("p", {}, "Только для администраторов."));
    return;
  }
  const QUEUE_LIMIT = 50;
  const queue = await api(`/admin/review-queue?limit=${QUEUE_LIMIT}`);
  const hiddenCount = queue.total - queue.items.length;
  mount($app, 
    h("h1", {}, "Очередь модерации"),
    h("p", { class: "muted" }, `Заданий на проверке: ${queue.total}`),
    hiddenCount > 0 && h("p", { class: "muted" },
      `Показаны первые ${QUEUE_LIMIT}. Обработайте их и обновите страницу, ` +
      `чтобы увидеть остальные (${hiddenCount}).`),
    h("div", { class: "stack" }, queue.items.map(reviewCard)),
  );
}

/**
 * Markdown editor with a live preview, used on the moderation page so the
 * moderator sees how the task will be rendered for users.
 */
function markdownField(label, textarea) {
  const preview = h("div", { class: "preview" });
  let timer = null;
  const render = () => {
    const value = textarea.value.trim();
    mount(preview, value ? md(value) : h("p", { class: "muted" }, "Пусто"));
  };
  textarea.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(render, 150);
  });
  render();
  return h("div", {},
    h("label", {}, label),
    h("div", { class: "md-editor" },
      h("div", {}, h("div", { class: "pane-title" }, "Разметка"), textarea),
      h("div", {}, h("div", { class: "pane-title" }, "Превью"), preview)));
}

function reviewCard(task) {
  const f = {
    title: h("input", { value: task.title }),
    question: h("textarea", {}, task.question),
    answer: h("textarea", {}, task.answer || ""),
    solution: h("textarea", {}, task.solution || ""),
    difficulty: h("select", {},
      Object.entries(LEVEL).map(([v, t]) =>
        h("option", { value: v, selected: v === task.difficulty }, t))),
  };
  const note = h("input", { placeholder: "Комментарий (необязательно)" });
  const field = (label, el) => h("div", {}, h("label", {}, label), el);

  const decide = (action) => safe(async () => {
    if (action === "approve") {
      await api(`/admin/tasks/${task.id}`, { method: "PATCH", json: {
        title: f.title.value, question: f.question.value,
        answer: f.answer.value || null, solution: f.solution.value || null,
        difficulty: f.difficulty.value,
      } });
    }
    await api(`/admin/tasks/${task.id}/${action}`, {
      method: "POST", json: { note: note.value || null },
    });
    card.remove();
    toast(action === "approve" ? "Опубликовано" : "Отклонено");
  });

  const card = h("article", { class: "card stack" },
    h("div", { class: "row" },
      h("span", { class: `badge ${task.kind}` }, KIND[task.kind]),
      h("span", { class: "badge" },
        `уверенность ${Math.round(task.confidence * 100)}%`)),
    task.review_note && h("div", { class: "status-bad" },
      h("strong", {}, "Замечания модели: "),
      md(task.review_note)),
    field("Заголовок", f.title),
    markdownField("Условие / вопрос", f.question),
    markdownField("Ответ", f.answer),
    markdownField("Решение", f.solution),
    field("Уровень", f.difficulty), field("Комментарий", note),
    h("div", { class: "row" },
      h("button", { class: "primary", onclick: decide("approve") },
        "Опубликовать"),
      h("button", { class: "danger", onclick: decide("reject") },
        "Отклонить")));
  return card;
}

/* ---------- router ---------- */

async function route() {
  const [, section, id] = (location.hash.slice(1) || "/").split("/");
  window.scrollTo(0, 0);
  try {
    if (section === "login") pageLogin();
    else if (section === "position") await pagePosition(id);
    else if (section === "review") await pageReview();
    else await pageHome();
  } catch (err) {
    mount($app, h("p", { class: "status-bad" }, err.message));
  }
}

window.addEventListener("hashchange", route);
(async () => {
  await loadUser();
  renderNav();
  await route();
})();
