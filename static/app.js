let csrfToken = "";
let includeArchived = false;

async function ensureCsrf() {
  const response = await fetch("/auth/csrf");
  if (response.ok) csrfToken = (await response.json()).csrfToken;
}

async function api(path, options = {}) {
  options.headers = options.headers || {};
  if (options.body && !(options.body instanceof FormData)) {
    options.headers["Content-Type"] = "application/json";
  }
  if (["POST", "PATCH", "PUT", "DELETE"].includes((options.method || "GET").toUpperCase())) {
    options.headers["X-CSRF-Token"] = csrfToken;
  }
  const response = await fetch(path, options);
  if (response.status === 401 && path !== "/auth/login") location.href = "/";
  return response;
}

const authForm = document.querySelector("#auth-form");
if (authForm) {
  ensureCsrf();
  let mode = "login";
  document.querySelectorAll(".tab").forEach(tab => tab.addEventListener("click", () => {
    mode = tab.dataset.mode;
    document.querySelectorAll(".tab").forEach(item => item.classList.toggle("active", item === tab));
    document.querySelector("#name-field").hidden = mode === "login";
    document.querySelector("#password").autocomplete = mode === "login" ? "current-password" : "new-password";
  }));
  authForm.addEventListener("submit", async event => {
    event.preventDefault();
    const payload = {
      email: document.querySelector("#email").value,
      password: document.querySelector("#password").value,
    };
    if (mode === "register") payload.name = document.querySelector("#name").value;
    const response = await api(`/auth/${mode}`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      document.querySelector("#auth-error").textContent = data.error || "Unable to continue";
      return;
    }
    location.href = "/";
  });
}

const taskList = document.querySelector("#task-list");
if (taskList) {
  ensureCsrf().then(loadTasks);

  const dialog = document.querySelector("#task-dialog");
  const form = document.querySelector("#task-form");

  async function loadTasks() {
    const params = new URLSearchParams();
    const search = document.querySelector("#search").value.trim();
    const status = document.querySelector("#status-filter").value;
    const priority = document.querySelector("#priority-filter").value;
    const from = document.querySelector("#date-from").value;
    const to = document.querySelector("#date-to").value;
    if (search) params.set("q", search);
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    if (from) params.set("from", from);
    if (to) params.set("to", to);
    if (includeArchived) params.set("archived", "true");
    const response = await api(`/api/tasks?${params}`);
    if (!response.ok) return;
    const tasks = await response.json();
    if (!tasks.length) {
      taskList.innerHTML = '<div class="empty"><h2>No tasks found</h2><p>Adjust filters or create a new task.</p></div>';
      return;
    }
    taskList.innerHTML = tasks.map(task => `
      <button class="task-card" type="button" data-task-id="${task.id}">
        <span><h3>${escapeHtml(task.title)}</h3><p>${escapeHtml(task.description || "No description")}</p></span>
        <span class="badges"><span class="badge">${escapeHtml(task.status)}</span><span class="badge ${escapeHtml(task.priority)}">${escapeHtml(task.priority)}</span></span>
        <span class="deadline">${task.deadline ? `Due ${escapeHtml(task.deadline)}` : "No deadline"}${task.archived ? "<br>Archived" : ""}</span>
      </button>`).join("");
    document.querySelectorAll(".task-card").forEach(card => card.addEventListener("click", () => openTask(card.dataset.taskId)));
  }

  function escapeHtml(value) {
    const node = document.createElement("div");
    node.textContent = value;
    return node.innerHTML;
  }

  async function openTask(id) {
    const task = (await (await api("/api/tasks")).json()).find(item => item.id === Number(id));
    if (!task) return;
    document.querySelector("#dialog-title").textContent = "Edit task";
    document.querySelector("#task-id").value = task.id;
    document.querySelector("#task-title").value = task.title;
    document.querySelector("#task-description").value = task.description;
    document.querySelector("#task-status").value = task.status;
    document.querySelector("#task-priority").value = task.priority;
    document.querySelector("#task-deadline").value = task.deadline || "";
    document.querySelector("#archive-task").hidden = false;
    document.querySelector("#attachment-section").hidden = false;
    await loadAttachments(task.id);
    dialog.showModal();
  }

  async function loadAttachments(taskId) {
    const response = await api(`/api/tasks/${taskId}/attachments`);
    if (!response.ok) return;
    const attachments = await response.json();
    document.querySelector("#attachments").innerHTML = attachments.map(item =>
      `<div><a href="/api/attachments/${item.id}">${escapeHtml(item.original_name)}</a> · ${item.size_bytes} bytes</div>`
    ).join("");
  }

  document.querySelector("#new-task").addEventListener("click", () => {
    form.reset();
    document.querySelector("#task-id").value = "";
    document.querySelector("#dialog-title").textContent = "Create task";
    document.querySelector("#archive-task").hidden = true;
    document.querySelector("#attachment-section").hidden = true;
    dialog.showModal();
  });
  document.querySelector("#close-dialog").addEventListener("click", () => dialog.close());

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const id = document.querySelector("#task-id").value;
    const payload = {
      title: document.querySelector("#task-title").value,
      description: document.querySelector("#task-description").value,
      status: document.querySelector("#task-status").value,
      priority: document.querySelector("#task-priority").value,
      deadline: document.querySelector("#task-deadline").value,
    };
    const response = await api(id ? `/api/tasks/${id}` : "/api/tasks", {
      method: id ? "PATCH" : "POST",
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const data = await response.json();
      document.querySelector("#task-error").textContent = data.error || "Unable to save task";
      return;
    }
    dialog.close();
    loadTasks();
  });

  document.querySelector("#archive-task").addEventListener("click", async () => {
    const id = document.querySelector("#task-id").value;
    if (!id) return;
    await api(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ archived: true }) });
    dialog.close();
    loadTasks();
  });

  document.querySelector("#upload-attachment").addEventListener("click", async () => {
    const id = document.querySelector("#task-id").value;
    const file = document.querySelector("#attachment-file").files[0];
    if (!id || !file) return;
    const body = new FormData();
    body.append("file", file);
    const response = await api(`/api/tasks/${id}/attachments`, { method: "POST", body });
    if (!response.ok) {
      const data = await response.json();
      document.querySelector("#task-error").textContent = data.error || "Unable to upload";
      return;
    }
    await loadAttachments(id);
  });

  ["#search", "#status-filter", "#priority-filter", "#date-from", "#date-to"].forEach(selector =>
    document.querySelector(selector).addEventListener(selector === "#search" ? "input" : "change", loadTasks));

  document.querySelector("#archive-filter").addEventListener("click", () => {
    includeArchived = !includeArchived;
    document.querySelector("#archive-filter").classList.toggle("active", includeArchived);
    loadTasks();
  });
  document.querySelector("#logout").addEventListener("click", async () => {
    await api("/auth/logout", { method: "POST" });
    location.href = "/";
  });
}
