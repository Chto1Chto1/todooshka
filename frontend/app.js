// Mini App «ToDooshka». Сервер отдаёт эту страницу сам, поэтому адреса API относительные.

let tg = null;          // Telegram.WebApp, когда SDK загрузится
let subjects = [];
let editingTask = null; // задача, открытая в форме; null — создаётся новая
let loadNumber = 0;     // чтобы медленный старый ответ не затёр новый

const $ = (id) => document.getElementById(id);

// Подпись Telegram есть в адресе страницы, поэтому приложение работает,
// даже если telegram.org у пользователя открывается медленно или заблокирован.
const launchData = new URLSearchParams(location.hash.slice(1)).get("tgWebAppData") || "";

function loadTelegramSdk() {
  const script = document.createElement("script");
  script.src = "https://telegram.org/js/telegram-web-app.js";
  script.onload = () => {
    tg = window.Telegram?.WebApp ?? null;
    tg?.ready();
    tg?.expand();
    if (!launchData && tg?.initData) refresh();
  };
  document.head.append(script);
}

// ---------------------------------------------------------------- запросы

async function api(path, method = "GET", body) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": tg?.initData || launchData,
      },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Нет связи с сервером. Проверьте интернет и повторите.");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof data?.detail === "string"
      ? data.detail : "Не получилось выполнить действие. Повторите позже.");
  }
  return data;
}

function showError(error, target = $("error")) {
  target.textContent = error ? error.message : "";
  target.hidden = !error;
}

// Выполняет действие, блокируя кнопку, и обновляет списки
async function run(button, action, errorTarget) {
  button.disabled = true;
  try {
    await action();
    showError(null, errorTarget);
    await refresh();
  } catch (error) {
    showError(error, errorTarget);
  } finally {
    button.disabled = false;
  }
}

function confirmAction(text) {
  if (tg?.initData && tg.isVersionAtLeast("6.2")) {
    return new Promise((resolve) => tg.showConfirm(text, resolve));
  }
  return Promise.resolve(window.confirm(text));
}

// ---------------------------------------------------------------- отрисовка

// Текст вставляется через textContent: разметка из названий задач не выполнится
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(text, className, onClick, label) {
  const node = el("button", `btn ${className}`, text);
  node.type = "button";
  if (label) { node.title = label; node.setAttribute("aria-label", label); }
  node.addEventListener("click", () => onClick(node));
  return node;
}

function isoDate(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function describeDue(task) {
  if (!task.due_date) return { text: "Без срока", urgency: "normal" };
  const due = new Date(`${task.due_date}T00:00:00`);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((due - today) / 86400000);
  let text = due.toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" });
  if (task.status === "done") return { text, urgency: "normal" };
  if (days < 0) return { text: `${text}, просрочено`, urgency: "overdue" };
  if (days === 0) return { text: `${text}, сегодня`, urgency: "urgent" };
  if (days === 1) return { text: `${text}, завтра`, urgency: "urgent" };
  return { text, urgency: "normal" };
}

function taskCard(task) {
  const due = describeDue(task);
  const card = el("article", `card card--${due.urgency}${task.status === "done" ? " card--done" : ""}`);
  const body = el("div", "card__body");
  body.append(el("p", "card__subject", task.subject), el("p", "card__title", task.title));
  if (task.description) body.append(el("p", "card__desc", task.description));
  body.append(el("p", "card__due", due.text));

  const status = el("select", "card__status");
  status.setAttribute("aria-label", `Статус задачи «${task.title}»`);
  for (const [value, text] of [["new", "Новая"], ["in_progress", "В работе"], ["done", "Выполнена"]]) {
    status.append(new Option(text, value, false, value === task.status));
  }
  status.addEventListener("change", async () => {
    await run(status, () => api(`/tasks/${task.id}`, "PATCH", { status: status.value }));
    if (status.isConnected) status.value = task.status; // запрос не прошёл
  });

  const actions = el("div", "card__actions");
  actions.append(status);
  if (task.status !== "done") {
    actions.append(button("✓", "btn--round btn--done", (b) =>
      run(b, () => api(`/tasks/${task.id}`, "PATCH", { status: "done" })), "Выполнено"));
  }
  actions.append(
    button("✎", "btn--round", () => openTaskForm(task), "Изменить"),
    button("✕", "btn--round", async (b) => {
      if (await confirmAction("Удалить задачу?")) run(b, () => api(`/tasks/${task.id}`, "DELETE"));
    }, "Удалить"));
  card.append(body, actions);
  return card;
}

function subjectCard(subject) {
  const card = el("article", "card card--normal");
  const body = el("div", "card__body");
  body.append(el("p", "card__title", subject.name),
    el("p", "card__due", `Невыполненных задач: ${subject.active_tasks}`));

  const actions = el("div", "card__actions");
  actions.append(
    button("Задачи", "btn--secondary", () => {
      $("filter-subject").value = subject.id;
      $("filter-scope").value = "active";
      openTab("tasks");
      refresh();
    }),
    button("✎", "btn--round", () => renameSubject(card, subject), "Переименовать"),
    button("✕", "btn--round", async (b) => {
      if (await confirmAction("Удалить предмет? Все его задачи тоже удалятся.")) {
        run(b, () => api(`/subjects/${subject.id}`, "DELETE"));
      }
    }, "Удалить"));
  card.append(body, actions);
  return card;
}

function renameSubject(card, subject) {
  const form = el("form", "inline-form");
  const input = el("input", "form-input");
  input.value = subject.name;
  input.maxLength = 64;
  input.required = true;
  input.setAttribute("aria-label", "Новое название");
  const save = el("button", "btn btn--primary", "Сохранить");
  form.append(input, save);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    run(save, () => api(`/subjects/${subject.id}`, "PATCH", { name: input.value }));
  });
  card.replaceChildren(form);
  input.focus();
}

function fillSubjectSelect(select, options) {
  const previous = select.value;
  select.replaceChildren(...options);
  if ([...select.options].some((option) => option.value === previous)) select.value = previous;
}

// ---------------------------------------------------------------- загрузка

async function refresh() {
  const number = ++loadNumber;
  try {
    const loadedSubjects = await api("/subjects");
    if (number !== loadNumber) return;
    subjects = loadedSubjects;
    fillSubjectSelect($("filter-subject"),
      [new Option("Все предметы", ""), ...subjects.map((s) => new Option(s.name, s.id))]);

    const query = new URLSearchParams({ scope: $("filter-scope").value });
    if ($("filter-subject").value) query.set("subject_id", $("filter-subject").value);
    const tasks = await api(`/tasks?${query}`);
    if (number !== loadNumber) return;

    const active = subjects.reduce((sum, s) => sum + s.active_tasks, 0);
    $("total-count").textContent = `Осталось: ${active}`;
    $("total-count").hidden = false;

    const emptyTasks = subjects.length
      ? "Здесь пусто." : "Сначала добавьте предмет на вкладке «Предметы».";
    $("task-list").replaceChildren(
      ...(tasks.length ? tasks.map(taskCard) : [el("p", "empty-state", emptyTasks)]));
    $("subject-list").replaceChildren(
      ...(subjects.length ? subjects.map(subjectCard) : [el("p", "empty-state", "Предметов пока нет.")]));
    showError(null);
  } catch (error) {
    if (number !== loadNumber) return;
    if (!$("task-list").querySelector(".card")) $("task-list").replaceChildren();
    showError(error);
  }
}

// ---------------------------------------------------------------- формы

function openTab(name) {
  for (const tab of document.querySelectorAll(".tab")) {
    tab.classList.toggle("tab--active", tab.dataset.tab === name);
  }
  $("view-tasks").hidden = name !== "tasks";
  $("view-subjects").hidden = name !== "subjects";
}

function openTaskForm(task = null) {
  if (!subjects.length) {
    openTab("subjects");
    $("subject-name").focus();
    return;
  }
  editingTask = task;
  $("task-form-title").textContent = task ? "Изменить задачу" : "Новая задача";
  $("task-subject").replaceChildren(...subjects.map((s) => new Option(s.name, s.id)));
  $("task-subject").value = task?.subject_id ?? ($("filter-subject").value || subjects[0].id);
  $("task-title").value = task?.title ?? "";
  $("task-description").value = task?.description ?? "";
  const today = isoDate(new Date());
  // у просроченной задачи прежний срок можно оставить
  $("task-due").min = task?.due_date && task.due_date < today ? task.due_date : today;
  $("task-due").value = task?.due_date ?? "";
  showError(null, $("task-form-error"));
  $("task-dialog").showModal();
}

$("tabs").addEventListener("click", (event) => {
  if (event.target.dataset.tab) openTab(event.target.dataset.tab);
});
$("filter-scope").addEventListener("change", refresh);
$("filter-subject").addEventListener("change", refresh);
$("add-task").addEventListener("click", () => openTaskForm());
$("task-cancel").addEventListener("click", () => $("task-dialog").close());

$("task-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const body = {
    subject_id: Number($("task-subject").value),
    title: $("task-title").value,
    description: $("task-description").value || null,
    due_date: $("task-due").value || null,
  };
  run($("task-save"), async () => {
    if (editingTask) await api(`/tasks/${editingTask.id}`, "PATCH", body);
    else await api("/tasks", "POST", body);
    $("task-dialog").close();
  }, $("task-form-error"));
});

$("subject-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.submitter ?? event.target.querySelector("button"), async () => {
    await api("/subjects", "POST", { name: $("subject-name").value });
    $("subject-name").value = "";
  });
});

refresh();
loadTelegramSdk();
