const state = {
  auth: { username: "", password: "" },
  profile: null,
  sessionId: null,
  sending: false,
  modelName: "mock"
};

const els = {
  serviceState: document.querySelector("#serviceState"),
  modelState: document.querySelector("#modelState"),
  loginForm: document.querySelector("#loginForm"),
  username: document.querySelector("#username"),
  password: document.querySelector("#password"),
  loginState: document.querySelector("#loginState"),
  accountBadge: document.querySelector("#accountBadge"),
  activeAccount: document.querySelector("#activeAccount"),
  activeRole: document.querySelector("#activeRole"),
  switchAccount: document.querySelector("#switchAccount"),
  studentView: document.querySelector("#studentView"),
  adminView: document.querySelector("#adminView"),
  messages: document.querySelector("#messages"),
  chatForm: document.querySelector("#chatForm"),
  messageInput: document.querySelector("#messageInput"),
  sendButton: document.querySelector("#sendButton"),
  newSession: document.querySelector("#newSession"),
  sessionBadge: document.querySelector("#sessionBadge"),
  adminSessions: document.querySelector("#adminSessions"),
  reports: document.querySelector("#reports"),
  refreshAdmin: document.querySelector("#refreshAdmin"),
  metricReports: document.querySelector("#metricReports"),
  metricHigh: document.querySelector("#metricHigh"),
  metricExcel: document.querySelector("#metricExcel"),
  metricAlerts: document.querySelector("#metricAlerts"),
  knowledgeUploadForm: document.querySelector("#knowledgeUploadForm"),
  knowledgeFile: document.querySelector("#knowledgeFile"),
  knowledgeUploadState: document.querySelector("#knowledgeUploadState"),
  knowledgeTextForm: document.querySelector("#knowledgeTextForm"),
  knowledgeSource: document.querySelector("#knowledgeSource"),
  knowledgeContent: document.querySelector("#knowledgeContent"),
  knowledgeTextState: document.querySelector("#knowledgeTextState"),
  knowledgeSearchForm: document.querySelector("#knowledgeSearchForm"),
  knowledgeSearchInput: document.querySelector("#knowledgeSearchInput"),
  knowledgeSearchState: document.querySelector("#knowledgeSearchState"),
  knowledgeSearchResults: document.querySelector("#knowledgeSearchResults"),
  knowledgeStatus: document.querySelector("#knowledgeStatus"),
  knowledgeActionState: document.querySelector("#knowledgeActionState"),
  rebuildVector: document.querySelector("#rebuildVector"),
  backupVector: document.querySelector("#backupVector"),
  excelRecords: document.querySelector("#excelRecords"),
  alertRecords: document.querySelector("#alertRecords"),
  toolJobs: document.querySelector("#toolJobs"),
  deadLetters: document.querySelector("#deadLetters"),
  conversationPanel: document.querySelector("#conversationPanel"),
  conversationTitle: document.querySelector("#conversationTitle"),
  conversationMessages: document.querySelector("#conversationMessages"),
  closeConversation: document.querySelector("#closeConversation")
};

function authHeader() {
  return `Basic ${btoa(`${state.auth.username}:${state.auth.password}`)}`;
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}), Authorization: authHeader() };
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `${response.status} ${response.statusText}`);
  }
  return response;
}

function setPill(el, text, tone = "ok") {
  el.textContent = text;
  el.className = `pill ${tone}`;
}

function isAdmin(profile) {
  return profile?.roles?.some((role) => role.authority === "ROLE_ADMIN") || false;
}

async function checkHealth() {
  try {
    const response = await fetch("/actuator/health");
    const body = await response.json();
    setPill(els.serviceState, body.status === "UP" ? "服务正常" : `服务 ${body.status}`, body.status === "UP" ? "ok" : "danger");
  } catch {
    setPill(els.serviceState, "服务 DOWN", "danger");
  }
}

async function loadAgentStatus() {
  const response = await api("/api/agent/status");
  const status = await response.json();
  state.modelName = status.model || "mock";
  if (status.realModelEnabled) {
    setPill(els.modelState, `${status.provider} / ${displayModel(state.modelName)}`, "ok");
  } else {
    setPill(els.modelState, "mock 演示", "warn");
  }
}

function displayModel(model) {
  return (model || "").includes("mindbridge-qwen2.5-7b-ft") ? "微调 Qwen2.5-7B" : model;
}

function formatTime(value) {
  if (!value) return "-";
  const text = String(value);
  const normalized = /[zZ]|[+-]\d{2}:?\d{2}$/.test(text) ? text : `${text}Z`;
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? text : date.toLocaleString();
}

async function login(event) {
  event?.preventDefault();
  state.auth.username = els.username.value.trim();
  state.auth.password = els.password.value;
  try {
    const response = await api("/api/profile");
    state.profile = await response.json();
    await loadAgentStatus();
    showApp();
    els.loginState.textContent = "登录成功";
    if (isAdmin(state.profile)) {
      await loadAdminDashboard();
    }
  } catch (error) {
    els.loginState.textContent = `登录失败：${error.message}`;
  }
}

function setMode(mode) {
  document.body.classList.remove("guest-mode", "student-mode", "admin-mode");
  document.body.classList.add(`${mode}-mode`);
}

function showApp() {
  const admin = isAdmin(state.profile);
  setMode(admin ? "admin" : "student");
  els.accountBadge.hidden = false;
  els.switchAccount.hidden = false;
  els.activeAccount.textContent = state.profile.displayName || state.profile.username;
  els.activeRole.textContent = admin ? "管理员账号" : "学生账号";
  els.loginForm.hidden = true;
  els.studentView.hidden = admin;
  els.adminView.hidden = !admin;
}

function logout() {
  setMode("guest");
  state.profile = null;
  state.sessionId = null;
  els.accountBadge.hidden = true;
  els.switchAccount.hidden = true;
  els.loginForm.hidden = false;
  els.loginState.textContent = "学生：student / student123，管理员：admin / admin123";
  els.studentView.hidden = true;
  els.adminView.hidden = true;
  setPill(els.sessionBadge, "READY");
}

function clearWelcome() {
  const empty = els.messages.querySelector(".empty");
  if (empty) empty.remove();
}

function addMessage(role, content) {
  clearWelcome();
  const row = document.createElement("article");
  row.className = `message ${role}`;
  row.innerHTML = `
    <div class="message-role">${role === "user" ? "我" : "MindBridge"}</div>
    <div class="bubble"></div>
  `;
  row.querySelector(".bubble").textContent = content;
  els.messages.append(row);
  els.messages.scrollTop = els.messages.scrollHeight;
  return row.querySelector(".bubble");
}

function parseSse(buffer, onEvent) {
  const parts = buffer.split("\n\n");
  const rest = parts.pop();
  for (const part of parts) {
    const dataLine = part.split("\n").find((line) => line.startsWith("data: "));
    if (!dataLine) continue;
    onEvent(JSON.parse(dataLine.slice(6)));
  }
  return rest;
}

async function sendMessage(event) {
  event.preventDefault();
  if (state.sending || isAdmin(state.profile)) return;
  const message = els.messageInput.value.trim();
  if (!message) return;
  state.sending = true;
  els.sendButton.disabled = true;
  setPill(els.sessionBadge, "THINKING", "warn");
  els.messageInput.value = "";
  addMessage("user", message);
  const assistant = addMessage("assistant", "");
  let raw = "";

  try {
    const response = await api("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sessionId: state.sessionId, message })
    });
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let streamFailed = false;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = parseSse(buffer, (eventData) => {
        if (eventData.type === "status" && !raw) {
          assistant.textContent = eventData.message || "正在准备回复...";
        }
        if (eventData.type === "meta") state.sessionId = eventData.sessionId;
        if (eventData.type === "token") {
          raw += eventData.content || "";
          assistant.textContent = raw;
          els.messages.scrollTop = els.messages.scrollHeight;
        }
        if (eventData.type === "error") {
          streamFailed = true;
          if (!raw) assistant.textContent = eventData.message || "MCP 工具调用失败";
          setPill(els.sessionBadge, "ERROR", "danger");
        }
      });
    }
    if (!streamFailed) setPill(els.sessionBadge, "DONE", "ok");
  } catch (error) {
    assistant.textContent = `发送失败：${error.message}`;
    setPill(els.sessionBadge, "ERROR", "danger");
  } finally {
    state.sending = false;
    els.sendButton.disabled = false;
  }
}

async function loadAdminDashboard() {
  renderAdminSessionsLoading();
  const sessions = await loadAdminSessions();

  const [reportsResult, excelResult, alertsResult, jobsResult, deadLettersResult, knowledgeResult] = await Promise.allSettled([
    api("/api/admin/reports").then((response) => response.json()),
    api("/api/admin/excel-records").then((response) => response.json()),
    api("/api/admin/alerts").then((response) => response.json()),
    api("/api/admin/tool-jobs").then((response) => response.json()),
    api("/api/admin/dead-letters").then((response) => response.json()),
    api("/api/admin/knowledge/status").then((response) => response.json())
  ]);

  const reports = valueOrEmpty(reportsResult);
  const excel = valueOrEmpty(excelResult);
  const alerts = valueOrEmpty(alertsResult);
  const jobs = valueOrEmpty(jobsResult);
  const deadLetters = valueOrEmpty(deadLettersResult);
  const knowledge = knowledgeResult.status === "fulfilled" ? knowledgeResult.value : null;

  els.metricReports.textContent = reports.length;
  els.metricHigh.textContent = reports.filter((item) => item.riskLevel === "HIGH").length;
  els.metricExcel.textContent = excel.length;
  els.metricAlerts.textContent = alerts.length;
  renderReports(reports);
  if (knowledge) {
    renderKnowledgeStatus(knowledge);
  } else {
    renderDetails(els.knowledgeStatus, [{ label: "知识库状态", value: "读取失败，不影响学生会话查看", tone: "warn" }]);
  }
  renderExcelRecords(excel);
  renderAlertRecords(alerts);
  renderToolJobs(jobs);
  renderDeadLetters(deadLetters);
  return sessions;
}

function valueOrEmpty(result) {
  return result.status === "fulfilled" && Array.isArray(result.value) ? result.value : [];
}

function renderAdminSessionsLoading() {
  if (!els.adminSessions) return;
  els.adminSessions.innerHTML = `<div class="empty small"><strong>正在读取学生会话...</strong></div>`;
}

async function loadAdminSessions() {
  try {
    const response = await api("/api/admin/sessions");
    const sessions = await response.json();
    renderAdminSessions(sessions);
    return sessions;
  } catch (error) {
    if (els.adminSessions) {
      els.adminSessions.innerHTML = `<div class="empty small"><strong>学生会话读取失败</strong><p>${escapeHtml(error.message)}</p></div>`;
    }
    return [];
  }
}

function renderAdminSessions(sessions) {
  if (!els.adminSessions) return;
  els.adminSessions.innerHTML = "";
  if (!sessions.length) {
    els.adminSessions.innerHTML = `<div class="empty small"><strong>暂无学生会话</strong><p>学生发送普通聊天后，这里会出现可查看的会话记录。</p></div>`;
    return;
  }
  for (const item of sessions.slice(0, 30)) {
    const row = document.createElement("article");
    row.className = "detail-item session-item";

    const title = document.createElement("strong");
    const risk = item.riskLevel && item.riskLevel !== "NONE" ? ` · ${item.riskLevel}` : "";
    title.textContent = `${item.displayName || item.username || "学生"} · ${item.title || "未命名会话"}${risk}`;

    const body = document.createElement("p");
    body.textContent = item.lastMessagePreview || "暂无消息内容";

    const meta = document.createElement("small");
    const updated = item.updatedAt ? formatTime(item.updatedAt) : "-";
    meta.textContent = `${item.messageCount || 0} 条消息 · 最近更新 ${updated}`;

    const actions = document.createElement("div");
    actions.className = "report-actions";
    const openConversation = document.createElement("button");
    openConversation.className = "ghost small-btn";
    openConversation.type = "button";
    openConversation.textContent = "查看本会话";
    openConversation.addEventListener("click", () => loadConversation(item.sessionId, item.displayName || item.username || "学生"));

    const openStudentHistory = document.createElement("button");
    openStudentHistory.className = "ghost small-btn";
    openStudentHistory.type = "button";
    openStudentHistory.textContent = "查看该学生全部历史";
    openStudentHistory.addEventListener("click", () => loadStudentHistory(item.username, item.displayName || item.username || "学生"));
    actions.append(openConversation, openStudentHistory);

    row.append(title, body, meta, actions);
    els.adminSessions.append(row);
  }
}

function renderReports(reports) {
  els.reports.innerHTML = "";
  if (!reports.length) {
    els.reports.innerHTML = `<div class="empty small"><strong>\u6682\u65e0\u62a5\u544a</strong><p>\u5b66\u751f\u54a8\u8be2\u6216\u98ce\u9669\u573a\u666f\u4f1a\u5728\u8fd9\u91cc\u6c89\u6dc0\u8bb0\u5f55\u3002</p></div>`;
    return;
  }
  for (const item of reports) {
    const card = document.createElement("article");
    card.className = `report risk-${item.riskLevel.toLowerCase()}`;

    const header = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = `${item.displayName} · ${item.riskLevel}`;
    const time = document.createElement("span");
    time.textContent = formatTime(item.createdAt);
    header.append(title, time);

    const summary = document.createElement("p");
    summary.textContent = item.summary || "";
    const content = document.createElement("small");
    content.textContent = item.content || "";

    const actions = document.createElement("div");
    actions.className = "report-actions";
    const openConversation = document.createElement("button");
    openConversation.className = "ghost small-btn";
    openConversation.type = "button";
    openConversation.textContent = "\u67e5\u770b\u4f1a\u8bdd";
    openConversation.addEventListener("click", () => loadConversation(item.sessionId, item.displayName || item.username || "\u5b66\u751f"));
    actions.append(openConversation);

    card.append(header, summary, content, actions);
    els.reports.append(card);
  }
}

async function loadStudentHistory(username, label) {
  if (!username || !els.conversationPanel) return;
  els.conversationPanel.hidden = false;
  els.conversationTitle.textContent = `${label} 的全部历史会话`;
  els.conversationMessages.innerHTML = `<div class="empty small"><strong>读取中...</strong></div>`;
  try {
    const response = await api(`/api/admin/students/${encodeURIComponent(username)}/conversations`);
    const detail = await response.json();
    renderStudentHistory(detail);
  } catch (error) {
    els.conversationMessages.innerHTML = `<div class="empty small"><strong>读取失败</strong><p>${escapeHtml(error.message)}</p></div>`;
  }
}

function renderStudentHistory(detail) {
  if (!els.conversationMessages) return;
  els.conversationMessages.innerHTML = "";
  const sessions = detail.sessions || [];
  if (!sessions.length) {
    els.conversationMessages.innerHTML = `<div class="empty small"><strong>暂无历史会话</strong></div>`;
    return;
  }
  for (const session of sessions) {
    const group = document.createElement("article");
    group.className = "conversation-session";

    const head = document.createElement("div");
    head.className = "conversation-session-head";
    const title = document.createElement("strong");
    const risk = session.riskLevel && session.riskLevel !== "NONE" ? ` · ${session.riskLevel}` : "";
    title.textContent = `${session.title || "未命名会话"}${risk}`;
    const meta = document.createElement("span");
    const updated = session.updatedAt ? formatTime(session.updatedAt) : "-";
    meta.textContent = `${session.messageCount || 0} 条消息 · ${updated}`;
    head.append(title, meta);
    group.append(head);

    for (const message of session.messages || []) {
      group.append(createConversationMessage(message));
    }
    els.conversationMessages.append(group);
  }
}

function createConversationMessage(message) {
  const row = document.createElement("article");
  row.className = `conversation-message ${message.role || ""}`;

  const meta = document.createElement("div");
  meta.className = "conversation-meta";
  const role = document.createElement("strong");
  role.textContent = message.role === "ASSISTANT" ? "MindBridge" : "学生";
  const time = document.createElement("span");
  time.textContent = message.createdAt ? formatTime(message.createdAt) : "";
  meta.append(role, time);

  const body = document.createElement("p");
  body.textContent = message.content || "";
  row.append(meta, body);
  return row;
}

async function loadConversation(sessionId, label) {
  if (!sessionId || !els.conversationPanel) return;
  els.conversationPanel.hidden = false;
  els.conversationTitle.textContent = `${label} \u7684\u4f1a\u8bdd\u8be6\u60c5`;
  els.conversationMessages.innerHTML = `<div class="empty small"><strong>\u8bfb\u53d6\u4e2d...</strong></div>`;
  try {
    const response = await api(`/api/admin/conversations/${encodeURIComponent(sessionId)}`);
    const detail = await response.json();
    renderConversationMessages(detail.messages || []);
  } catch (error) {
    els.conversationMessages.innerHTML = `<div class="empty small"><strong>\u8bfb\u53d6\u5931\u8d25</strong><p>${escapeHtml(error.message)}</p></div>`;
  }
}

function renderConversationMessages(messages) {
  if (!els.conversationMessages) return;
  els.conversationMessages.innerHTML = "";
  if (!messages.length) {
    els.conversationMessages.innerHTML = `<div class="empty small"><strong>\u6682\u65e0\u4f1a\u8bdd\u6d88\u606f</strong></div>`;
    return;
  }
  for (const message of messages) {
    els.conversationMessages.append(createConversationMessage(message));
  }
}

function renderKnowledgeStatus(status) {
  if (!els.knowledgeStatus) return;
  renderDetails(els.knowledgeStatus, [
    { label: "数据库分块", value: status.databaseChunks },
    { label: "向量检索", value: status.vectorAvailable ? "可用" : "降级到本地检索", tone: status.vectorAvailable ? "ok" : "warn" },
    { label: "向量分块", value: status.vectorChunks ?? "-" },
    { label: "Embedding", value: status.embeddingModel },
    { label: "Chroma 目录", value: status.chromaPersistDir },
    { label: "状态说明", value: status.vectorError || status.primaryRetrieval }
  ]);
}

function renderExcelRecords(records) {
  renderRecordList(
    els.excelRecords,
    records,
    (item) => `#${item.reportId} · ${item.status}`,
    (item) => item.message,
    (item) => item.filePath || formatTime(item.createdAt)
  );
}

function renderAlertRecords(records) {
  renderRecordList(
    els.alertRecords,
    records,
    (item) => `#${item.reportId} · ${item.status}`,
    (item) => item.message,
    (item) => `${item.channel || "email"} -> ${item.recipient || "-"}`
  );
}

function renderToolJobs(records) {
  renderRecordList(
    els.toolJobs,
    records,
    (item) => `${item.kind} · ${item.status}`,
    (item) => `reportId=${item.reportId}，attempts=${item.attempts}/${item.maxAttempts}`,
    (item) => item.lastError || formatTime(item.updatedAt)
  );
}

function renderDeadLetters(records) {
  renderRecordList(
    els.deadLetters,
    records,
    (item) => `${item.kind} · #${item.reportId}`,
    (item) => item.reason,
    (item) => formatTime(item.createdAt)
  );
}

function renderRecordList(container, records, title, body, meta) {
  if (!container) return;
  container.innerHTML = "";
  if (!records.length) {
    container.innerHTML = `<div class="empty small"><strong>暂无记录</strong></div>`;
    return;
  }
  for (const item of records.slice(0, 12)) {
    const row = document.createElement("article");
    row.className = "detail-item";
    row.innerHTML = `
      <strong>${escapeHtml(title(item))}</strong>
      <p>${escapeHtml(body(item) || "")}</p>
      <small>${escapeHtml(meta(item) || "")}</small>
    `;
    container.append(row);
  }
}

function renderDetails(container, rows) {
  container.innerHTML = "";
  for (const row of rows) {
    const item = document.createElement("div");
    item.className = `kv ${row.tone || ""}`;
    item.innerHTML = `<span>${escapeHtml(row.label)}</span><strong>${escapeHtml(String(row.value ?? ""))}</strong>`;
    container.append(item);
  }
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function runKnowledgeAction(action) {
  const path = action === "backup" ? "/api/admin/knowledge/backup" : "/api/admin/knowledge/rebuild-vector";
  const label = action === "backup" ? "备份" : "重建";
  els.knowledgeActionState.textContent = `${label}中...`;
  try {
    const response = await api(path, { method: "POST" });
    const result = await response.json();
    els.knowledgeActionState.textContent = result.snapshot
      ? `备份完成：${result.snapshot}`
      : `重建完成：${result.indexedChunks} 个分块`;
    await loadAdminDashboard();
  } catch (error) {
    els.knowledgeActionState.textContent = `${label}失败：${error.message}`;
  }
}

async function uploadKnowledgeFile(event) {
  event.preventDefault();
  const file = els.knowledgeFile.files?.[0];
  if (!file) {
    els.knowledgeUploadState.textContent = "请先选择文件";
    return;
  }
  const data = new FormData();
  data.append("file", file);
  els.knowledgeUploadState.textContent = "正在切分入库...";
  try {
    const response = await api("/api/admin/knowledge/file", { method: "POST", body: data });
    const result = await response.json();
    els.knowledgeUploadState.textContent = `${result.source} 已入库 ${result.chunks} 个片段`;
    els.knowledgeFile.value = "";
    await loadAdminDashboard();
  } catch (error) {
    els.knowledgeUploadState.textContent = `上传失败：${error.message}`;
  }
}

async function ingestKnowledgeText(event) {
  event.preventDefault();
  const source = els.knowledgeSource.value.trim();
  const content = els.knowledgeContent.value.trim();
  if (!source || !content) {
    els.knowledgeTextState.textContent = "请填写来源和正文";
    return;
  }
  els.knowledgeTextState.textContent = "正在入库...";
  try {
    const response = await api("/api/admin/knowledge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source, content })
    });
    const result = await response.json();
    els.knowledgeTextState.textContent = `${result.source} 已入库 ${result.chunks} 个片段`;
    els.knowledgeContent.value = "";
    await loadAdminDashboard();
  } catch (error) {
    els.knowledgeTextState.textContent = `入库失败：${error.message}`;
  }
}

async function searchKnowledge(event) {
  event.preventDefault();
  const query = els.knowledgeSearchInput.value.trim();
  if (!query) {
    els.knowledgeSearchState.textContent = "请输入检索问题";
    return;
  }
  els.knowledgeSearchState.textContent = "检索中...";
  try {
    const response = await api(`/api/admin/knowledge/search?q=${encodeURIComponent(query)}&top_k=5`);
    const results = await response.json();
    els.knowledgeSearchState.textContent = results.length ? `命中 ${results.length} 条` : "未命中";
    renderKnowledgeSearchResults(results);
  } catch (error) {
    els.knowledgeSearchState.textContent = `检索失败：${error.message}`;
  }
}

function renderKnowledgeSearchResults(results) {
  if (!els.knowledgeSearchResults) return;
  els.knowledgeSearchResults.innerHTML = "";
  if (!results.length) {
    els.knowledgeSearchResults.innerHTML = `<div class="empty small"><strong>暂无检索结果</strong></div>`;
    return;
  }
  for (const item of results) {
    const row = document.createElement("article");
    row.className = "detail-item";
    row.innerHTML = `
      <strong>${escapeHtml(item.source || "-")} · score=${Number(item.score || 0).toFixed(4)}</strong>
      <p>${escapeHtml(item.content || "")}</p>
      <small>${item.chunkId ? `chunkId=${escapeHtml(item.chunkId)}` : "临时结果"}</small>
    `;
    els.knowledgeSearchResults.append(row);
  }
}


function ensureAdminUtilityButtons() {
  const chainPanel = els.excelRecords?.closest(".panel");
  const sectionHead = chainPanel?.querySelector(".section-head");
  if (!sectionHead || document.querySelector("#downloadLedger")) return;

  const actions = document.createElement("div");
  actions.className = "admin-actions inline";

  const download = document.createElement("button");
  download.id = "downloadLedger";
  download.className = "ghost";
  download.type = "button";
  download.textContent = "\u4e0b\u8f7d Excel \u53f0\u8d26";
  download.addEventListener("click", downloadExcelLedger);

  actions.append(download);
  sectionHead.append(actions);
}

async function downloadExcelLedger() {
  try {
    const response = await api("/api/admin/excel-ledger");
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "mindbridge-risk-ledger.xlsx";
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (error) {
    alert(`Excel \u53f0\u8d26\u4e0b\u8f7d\u5931\u8d25\uff1a${error.message}`);
  }
}

document.querySelectorAll("[data-login-role]").forEach((button) => {
  button.addEventListener("click", () => {
    els.username.focus();
  });
});

document.querySelectorAll("[data-quick]").forEach((button) => {
  button.addEventListener("click", () => {
    els.messageInput.value = button.dataset.quick;
    els.messageInput.focus();
  });
});
els.loginForm.addEventListener("submit", login);
els.chatForm.addEventListener("submit", sendMessage);
els.newSession.addEventListener("click", () => {
  state.sessionId = null;
  els.messages.innerHTML = `<div class="empty"><strong>新会话已开始</strong><p>你可以继续输入新的问题。</p></div>`;
  setPill(els.sessionBadge, "READY");
});
els.switchAccount.addEventListener("click", logout);
els.refreshAdmin?.addEventListener("click", loadAdminDashboard);
els.closeConversation?.addEventListener("click", () => { els.conversationPanel.hidden = true; });
els.knowledgeUploadForm?.addEventListener("submit", uploadKnowledgeFile);
els.knowledgeTextForm?.addEventListener("submit", ingestKnowledgeText);
els.knowledgeSearchForm?.addEventListener("submit", searchKnowledge);
els.rebuildVector?.addEventListener("click", () => runKnowledgeAction("rebuild"));
els.backupVector?.addEventListener("click", () => runKnowledgeAction("backup"));

ensureAdminUtilityButtons();
setMode("guest");
setPill(els.modelState, "登录后读取", "warn");
checkHealth();
