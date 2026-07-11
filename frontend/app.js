const state = {
  apiBase: localStorage.getItem("apiBase") || "http://localhost:8000/api",
  view: localStorage.getItem("activeView") || "dashboard",
  resumes: [],
  stats: null,
  interviews: [],
  selectedResumeId: localStorage.getItem("selectedResumeId") || "",
  sessionId: localStorage.getItem("sessionId") || "",
  currentQuestion: JSON.parse(localStorage.getItem("currentQuestion") || "null"),
  chat: JSON.parse(localStorage.getItem("chat") || "[]"),
  latestEvaluation: JSON.parse(localStorage.getItem("latestEvaluation") || "null"),
  report: null,
  timerStartedAt: Number(localStorage.getItem("timerStartedAt") || 0),
  timerHandle: null,
};

const views = {
  dashboard: "Dashboard",
  upload: "Resume Upload",
  setup: "Interview Setup",
  interview: "AI Interview",
  report: "Final Report",
  history: "History",
  settings: "Settings",
};

const roles = [
  "Cybersecurity Analyst",
  "SOC Analyst",
  "Python Developer",
  "Backend Developer",
  "Frontend Developer",
  "Data Analyst",
  "ML Engineer",
  "Cloud Engineer",
  "Network Engineer",
  "Software Engineer",
];

const dimensions = [
  ["technical_accuracy", "Technical"],
  ["communication", "Communication"],
  ["grammar", "Grammar"],
  ["confidence", "Confidence"],
  ["problem_solving", "Problem solving"],
  ["completeness", "Completeness"],
  ["professionalism", "Professionalism"],
  ["star_method", "STAR"],
];

const host = document.querySelector("#viewHost");
const title = document.querySelector("#viewTitle");
const alertHost = document.querySelector("#alertHost");

function saveSessionState() {
  localStorage.setItem("apiBase", state.apiBase);
  localStorage.setItem("activeView", state.view);
  localStorage.setItem("selectedResumeId", state.selectedResumeId || "");
  localStorage.setItem("sessionId", state.sessionId || "");
  localStorage.setItem("currentQuestion", JSON.stringify(state.currentQuestion || null));
  localStorage.setItem("chat", JSON.stringify(state.chat || []));
  localStorage.setItem("latestEvaluation", JSON.stringify(state.latestEvaluation || null));
  localStorage.setItem("timerStartedAt", String(state.timerStartedAt || 0));
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function fmtDate(value) {
  if (!value) return "Not available";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function score(value) {
  const n = Number(value || 0);
  return Number.isFinite(n) ? Math.round(n * 10) / 10 : 0;
}

function showAlert(message, type = "error") {
  const alert = document.createElement("div");
  alert.className = `alert ${type}`;
  alert.textContent = message;
  alertHost.appendChild(alert);
  setTimeout(() => alert.remove(), 5200);
}

function setLoading(label = "Loading workspace") {
  host.innerHTML = document.querySelector("#loadingTemplate").innerHTML;
  host.querySelector("p").textContent = label;
}

async function api(path, options = {}) {
  const headers = options.headers || {};
  const request = {
    ...options,
    headers,
  };
  if (request.body && !(request.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(request.body);
  }

  let response;
  try {
    response = await fetch(`${state.apiBase}${path}`, request);
  } catch (error) {
    throw new Error(`Network error: ${error.message}`);
  }

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const payload = await response.json();
      detail = payload.detail || payload.error || detail;
    } catch (_) {
      detail = await response.text();
    }
    throw new Error(detail);
  }

  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) return response.json();
  return response;
}

async function checkApi() {
  const dot = document.querySelector("#apiStatusDot");
  const text = document.querySelector("#apiStatusText");
  const url = document.querySelector("#apiStatusUrl");
  url.textContent = state.apiBase;
  dot.className = "";
  text.textContent = "Checking API";
  try {
    const base = state.apiBase.replace(/\/api$/, "");
    const response = await fetch(`${base}/health`);
    if (!response.ok) throw new Error(response.statusText);
    dot.className = "ok";
    text.textContent = "API connected";
  } catch (_) {
    dot.className = "bad";
    text.textContent = "API offline";
  }
}

function activateNav() {
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === state.view);
  });
  title.textContent = views[state.view];
}

async function loadCommonData() {
  const [stats, resumes, interviews] = await Promise.allSettled([
    api("/dashboard/stats"),
    api("/resumes"),
    api("/interviews?limit=100"),
  ]);
  if (stats.status === "fulfilled") state.stats = stats.value;
  if (resumes.status === "fulfilled") state.resumes = resumes.value.resumes || [];
  if (interviews.status === "fulfilled") state.interviews = interviews.value.interviews || [];
}

async function navigate(view) {
  state.view = view;
  saveSessionState();
  activateNav();
  alertHost.innerHTML = "";
  setLoading();
  try {
    if (["dashboard", "upload", "setup", "history"].includes(view)) {
      await loadCommonData();
    }
    await render();
  } catch (error) {
    host.innerHTML = `<div class="panel"><h2>Something needs attention</h2><p>${escapeHtml(error.message)}</p></div>`;
    showAlert(error.message);
  }
}

function metric(label, value, hint = "") {
  return `<article class="metric"><span>${label}</span><strong>${escapeHtml(value)}</strong><span>${escapeHtml(hint)}</span></article>`;
}

function chips(items, limit = 16) {
  const clean = (items || []).filter(Boolean).slice(0, limit);
  if (!clean.length) return `<p class="muted">No extracted items yet.</p>`;
  return `<div class="chip-row">${clean.map((item) => `<span class="chip">${escapeHtml(item)}</span>`).join("")}</div>`;
}

function renderDashboard() {
  const stats = state.stats || {};
  const recent = state.interviews.slice(0, 5);
  host.innerHTML = `
    <section class="hero">
      <div class="hero-main">
        <div>
          <p class="eyebrow">Powered by IBM Granite on watsonx.ai</p>
          <h1>Practice interviews with resume-aware AI feedback.</h1>
          <p>Upload a PDF resume, start a role-specific mock interview, review scored feedback, and export a professional performance report.</p>
          <div class="hero-actions">
            <button class="primary" data-go="upload">Upload Resume</button>
            <button class="secondary" data-go="setup">Start Interview</button>
          </div>
        </div>
        <div class="progress-track"><div class="progress-bar" style="width:${Math.min(score(stats.average_score) * 10, 100)}%"></div></div>
      </div>
      <div class="hero-side">
        ${metric("Average score", `${score(stats.average_score)}/10`, "Across completed interviews")}
        ${metric("Questions answered", stats.total_questions_answered || 0, "Evaluation samples collected")}
      </div>
    </section>
    <section class="grid metrics-grid">
      ${metric("Total interviews", stats.total_interviews || 0)}
      ${metric("Completed", stats.completed_interviews || 0)}
      ${metric("Resumes", stats.total_resumes || 0)}
      ${metric("Highest score", `${score(stats.highest_score)}/10`)}
    </section>
    <section class="grid two-col" style="margin-top:16px">
      <div class="panel">
        <div class="panel-header"><h2>Analytics</h2><span class="status">Live API data</span></div>
        <div class="radar-wrap"><canvas id="distributionChart" width="460" height="300"></canvas></div>
      </div>
      <div class="panel">
        <div class="panel-header"><h2>Recent interviews</h2><button class="ghost" data-go="history">View all</button></div>
        ${recent.length ? recent.map(sessionRow).join("") : `<p class="muted">No interviews yet. Start from the setup screen after uploading a resume.</p>`}
      </div>
    </section>
  `;
  bindGoButtons();
  drawDistributionChart(stats.score_distribution || {});
}

function sessionRow(item) {
  return `
    <div class="score-card">
      <div class="score-ring" style="--score:${score(item.average_score)}">${score(item.average_score)}</div>
      <div>
        <strong>${escapeHtml(item.job_role || "Interview")}</strong>
        <p class="muted">${escapeHtml(item.difficulty || "")} - ${escapeHtml(item.interview_type || "")} - ${fmtDate(item.started_at)}</p>
        <span class="status ${item.status === "completed" ? "completed" : ""}">${escapeHtml(item.status || "in_progress")}</span>
      </div>
    </div>
  `;
}

function renderUpload() {
  const latest = state.resumes[0];
  host.innerHTML = `
    <section class="grid two-col">
      <div>
        <div class="dropzone" id="dropzone">
          <input id="resumeInput" type="file" accept="application/pdf,.pdf" />
          <div>
            <h2>Drop a PDF resume here</h2>
            <p class="muted">The parser extracts skills, education, experience, projects, certifications, tools, and resume context for RAG.</p>
            <button class="secondary" type="button">Choose PDF</button>
          </div>
        </div>
        <div class="actions-row" style="margin-top:14px">
          <button class="primary" id="uploadButton" disabled>Upload and parse</button>
          <button class="secondary" data-go="setup">Continue to setup</button>
        </div>
      </div>
      <div class="panel" id="uploadResult">
        <h2>Resume intelligence</h2>
        ${latest ? resumeSummary(latest) : `<p class="muted">Upload a resume to see extracted profile signals here.</p>`}
      </div>
    </section>
  `;
  bindGoButtons();
  bindUpload();
}

function resumeSummary(resume) {
  return `
    <p><strong>${escapeHtml(resume.filename)}</strong></p>
    <p class="muted">Uploaded ${fmtDate(resume.uploaded_at)}</p>
    <div class="grid two-col">
      ${metric("Skills", resume.skills_count || 0)}
      ${metric("Experience items", resume.experience_count || 0)}
    </div>
    <p style="margin-top:16px">${escapeHtml(resume.summary || "Ready for role-specific interview setup.")}</p>
  `;
}

function bindUpload() {
  const input = document.querySelector("#resumeInput");
  const button = document.querySelector("#uploadButton");
  const dropzone = document.querySelector("#dropzone");
  let file = null;

  const setFile = (nextFile) => {
    file = nextFile;
    button.disabled = !file;
    dropzone.querySelector("h2").textContent = file ? file.name : "Drop a PDF resume here";
  };

  input.addEventListener("change", () => setFile(input.files[0]));
  ["dragenter", "dragover"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", (event) => {
    const dropped = event.dataTransfer.files[0];
    if (dropped) setFile(dropped);
  });
  button.addEventListener("click", async () => {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    button.disabled = true;
    button.textContent = "Parsing resume...";
    try {
      const result = await api("/resume/upload", { method: "POST", body: form });
      state.selectedResumeId = result.resume_id;
      await loadCommonData();
      document.querySelector("#uploadResult").innerHTML = `
        <h2>${escapeHtml(result.filename)}</h2>
        <p class="muted">Parsed ${fmtDate(result.uploaded_at)}</p>
        <h3>Extracted skills</h3>
        ${chips(result.parsed_data?.skills || [])}
        <h3 style="margin-top:18px">Profile summary</h3>
        <p>${escapeHtml(result.parsed_data?.summary || "Resume parsed successfully.")}</p>
      `;
      showAlert("Resume uploaded and parsed successfully.", "success");
    } catch (error) {
      showAlert(error.message);
    } finally {
      button.disabled = false;
      button.textContent = "Upload and parse";
      saveSessionState();
    }
  });
}

function renderSetup() {
  const hasResumes = state.resumes.length > 0;
  const options = state.resumes
    .map((resume) => `<option value="${escapeHtml(resume.resume_id)}" ${resume.resume_id === state.selectedResumeId ? "selected" : ""}>${escapeHtml(resume.filename)} (${fmtDate(resume.uploaded_at)})</option>`)
    .join("");
  host.innerHTML = `
    <section class="grid two-col">
      <form class="panel" id="setupForm">
        <div class="panel-header">
          <div><h2>Configure mock interview</h2><p class="muted">Questions are generated from the selected resume and role target.</p></div>
          <span class="status">${hasResumes ? `${state.resumes.length} resumes` : "Resume required"}</span>
        </div>
        <div class="form-grid">
          <label class="field full">Resume context
            <select id="resumeSelect" ${hasResumes ? "" : "disabled"}>${hasResumes ? options : `<option>No resumes uploaded</option>`}</select>
          </label>
          <label class="field">Target role
            <input id="jobRole" list="roleList" value="Software Engineer" required />
            <datalist id="roleList">${roles.map((role) => `<option value="${escapeHtml(role)}"></option>`).join("")}</datalist>
          </label>
          <label class="field">Difficulty
            <select id="difficulty"><option>Easy</option><option selected>Medium</option><option>Hard</option></select>
          </label>
          <label class="field">Interview type
            <select id="interviewType"><option>Technical</option><option>HR</option><option selected>Mixed</option></select>
          </label>
          <label class="field">Questions
            <input id="numQuestions" type="number" min="3" max="20" value="5" />
          </label>
        </div>
        <div class="actions-row" style="margin-top:18px">
          <button class="primary" ${hasResumes ? "" : "disabled"}>Start interview</button>
          <button class="secondary" type="button" data-go="upload">Upload resume</button>
        </div>
      </form>
      <div class="panel">
        <h2>Session flow</h2>
        <div class="score-card"><div class="score-ring" style="--score:1">1</div><div><strong>Resume-grounded prompts</strong><p class="muted">RAG retrieves relevant resume context for each question.</p></div></div>
        <div class="score-card"><div class="score-ring" style="--score:1">2</div><div><strong>Live answer evaluation</strong><p class="muted">Granite evaluates eight dimensions and returns feedback.</p></div></div>
        <div class="score-card"><div class="score-ring" style="--score:1">3</div><div><strong>Report and PDF</strong><p class="muted">Scores, strengths, gaps, and learning roadmap are saved.</p></div></div>
      </div>
    </section>
  `;
  bindGoButtons();
  document.querySelector("#setupForm").addEventListener("submit", startInterview);
}

async function startInterview(event) {
  event.preventDefault();
  const payload = {
    resume_id: document.querySelector("#resumeSelect").value,
    job_role: document.querySelector("#jobRole").value.trim(),
    difficulty: document.querySelector("#difficulty").value,
    interview_type: document.querySelector("#interviewType").value,
    num_questions: Number(document.querySelector("#numQuestions").value),
  };
  if (!payload.resume_id || !payload.job_role) {
    showAlert("Choose a resume and target role before starting.");
    return;
  }
  setLoading("Starting interview");
  try {
    const result = await api("/interview/start", { method: "POST", body: payload });
    state.sessionId = result.session_id;
    state.currentQuestion = normalizeQuestion(result.first_question);
    state.chat = [{ role: "assistant", text: state.currentQuestion.question_text, label: "IBM Granite interviewer" }];
    state.latestEvaluation = null;
    state.timerStartedAt = Date.now();
    saveSessionState();
    await navigate("interview");
  } catch (error) {
    showAlert(error.message);
    await navigate("setup");
  }
}

function normalizeQuestion(question) {
  return {
    ...question,
    question_id: question?.question_id || question?.id || "",
    question_text: question?.question_text || question?.question || "",
  };
}

function renderInterview() {
  if (!state.sessionId) {
    host.innerHTML = `<div class="panel"><h2>No active interview</h2><p class="muted">Create a session from Interview Setup to begin.</p><button class="primary" data-go="setup">Set up interview</button></div>`;
    bindGoButtons();
    return;
  }
  const current = state.currentQuestion || {};
  const progress = current.question_number && current.total_questions ? current.question_number / current.total_questions : 0;
  host.innerHTML = `
    <section class="chat-shell">
      <div class="chat-main">
        <div class="chat-log" id="chatLog">
          ${state.chat.map(renderMessage).join("")}
        </div>
        <form class="answer-box" id="answerForm">
          <label class="field">Your answer
            <textarea id="answerText" placeholder="Structure your answer clearly. For behavioral questions, use Situation, Task, Action, Result."></textarea>
          </label>
          <div class="actions-row" style="margin-top:12px">
            <button class="primary">Submit answer</button>
            <button class="secondary" type="button" id="completeButton">Complete interview</button>
          </div>
        </form>
      </div>
      <aside class="chat-side">
        <div>
          <p class="muted">Session timer</p>
          <div class="timer" id="timer">00:00</div>
        </div>
        <div>
          <div class="panel-header"><h3>Progress</h3><span>${escapeHtml(current.question_number || 1)}</span></div>
          <div class="progress-track"><div class="progress-bar" style="width:${Math.round(progress * 100)}%"></div></div>
        </div>
        <div id="evaluationPanel">
          ${state.latestEvaluation ? evaluationCard(state.latestEvaluation) : `<p class="muted">Evaluation cards appear after your first answer.</p>`}
        </div>
      </aside>
    </section>
  `;
  document.querySelector("#answerForm").addEventListener("submit", submitAnswer);
  document.querySelector("#completeButton").addEventListener("click", completeInterview);
  scrollChat();
  startTimer();
}

function renderMessage(message) {
  return `
    <div class="message ${message.role === "user" ? "user" : ""} ${message.role === "feedback" ? "feedback" : ""}">
      <small>${escapeHtml(message.label || (message.role === "user" ? "You" : "IBM Granite interviewer"))}</small>
      <div>${escapeHtml(message.text)}</div>
    </div>
  `;
}

function evaluationCard(evaluation) {
  return `
    <h3>Latest evaluation</h3>
    <div class="score-card">
      <div class="score-ring" style="--score:${score(evaluation.overall_score)}">${score(evaluation.overall_score)}</div>
      <div><strong>Overall score</strong><p class="muted">${escapeHtml(evaluation.feedback || "Feedback generated successfully.")}</p></div>
    </div>
    <div class="chip-row">${dimensions.slice(0, 4).map(([key, label]) => `<span class="chip">${label}: ${score(evaluation[key])}</span>`).join("")}</div>
  `;
}

async function submitAnswer(event) {
  event.preventDefault();
  const textarea = document.querySelector("#answerText");
  const answer = textarea.value.trim();
  if (!answer) {
    showAlert("Please write an answer before submitting.");
    return;
  }
  const questionId = state.currentQuestion?.question_id;
  if (!questionId) {
    showAlert("The current question is missing an id. Start a fresh interview session.");
    return;
  }
  state.chat.push({ role: "user", text: answer, label: "You" });
  saveSessionState();
  renderInterview();
  try {
    const result = await api(`/interview/${state.sessionId}/answer`, {
      method: "POST",
      body: { question_id: questionId, answer_text: answer },
    });
    state.latestEvaluation = result.evaluation || {};
    const feedback = result.feedback || {};
    state.chat.push({
      role: "feedback",
      label: `Evaluation ${score(state.latestEvaluation.overall_score)}/10`,
      text: [
        state.latestEvaluation.feedback,
        feedback.encouragement,
        (feedback.suggestions || []).slice(0, 2).join(" "),
      ].filter(Boolean).join(" "),
    });
    if (result.has_next_question) {
      const next = await api(`/interview/${state.sessionId}/next-question`);
      if (next.question) {
        state.currentQuestion = normalizeQuestion(next.question);
        state.currentQuestion.total_questions = next.total_questions;
        state.chat.push({ role: "assistant", text: state.currentQuestion.question_text, label: "IBM Granite interviewer" });
      }
    } else {
      state.chat.push({ role: "assistant", text: "All planned questions are answered. Complete the session to generate your report.", label: "IBM Granite interviewer" });
    }
    saveSessionState();
    renderInterview();
  } catch (error) {
    showAlert(error.message);
  }
}

async function completeInterview() {
  setLoading("Generating final report");
  try {
    await api(`/interview/${state.sessionId}/complete`, { method: "POST" });
    localStorage.removeItem("timerStartedAt");
    await navigate("report");
  } catch (error) {
    showAlert(error.message);
    renderInterview();
  }
}

function startTimer() {
  clearInterval(state.timerHandle);
  const timer = document.querySelector("#timer");
  if (!timer) return;
  if (!state.timerStartedAt) {
    state.timerStartedAt = Date.now();
    saveSessionState();
  }
  const update = () => {
    const seconds = Math.floor((Date.now() - state.timerStartedAt) / 1000);
    const mm = String(Math.floor(seconds / 60)).padStart(2, "0");
    const ss = String(seconds % 60).padStart(2, "0");
    timer.textContent = `${mm}:${ss}`;
  };
  update();
  state.timerHandle = setInterval(update, 1000);
}

function scrollChat() {
  const chat = document.querySelector("#chatLog");
  if (chat) chat.scrollTop = chat.scrollHeight;
}

async function renderReport() {
  if (!state.sessionId) {
    host.innerHTML = `<div class="panel"><h2>No report selected</h2><p class="muted">Open a completed session from History or finish an interview.</p><button class="primary" data-go="history">Open history</button></div>`;
    bindGoButtons();
    return;
  }
  setLoading("Loading report");
  try {
    state.report = await api(`/interview/${state.sessionId}/report`);
  } catch (error) {
    host.innerHTML = `<div class="panel"><h2>Report unavailable</h2><p>${escapeHtml(error.message)}</p><button class="secondary" data-go="interview">Back to interview</button></div>`;
    bindGoButtons();
    return;
  }
  const report = state.report.report || {};
  host.innerHTML = `
    <section class="grid metrics-grid">
      ${metric("Overall", `${score(report.overall_score)}/10`)}
      ${metric("Technical", `${score(report.technical_score)}/10`)}
      ${metric("Communication", `${score(report.communication_score)}/10`)}
      ${metric("Confidence", `${score(report.confidence_score)}/10`)}
    </section>
    <section class="grid two-col" style="margin-top:16px">
      <div class="panel">
        <div class="panel-header"><h2>Score radar</h2><a class="secondary" href="${state.apiBase}/interview/${state.sessionId}/report/download" target="_blank">Open PDF</a></div>
        <div class="radar-wrap"><canvas id="radarChart" width="440" height="360"></canvas></div>
      </div>
      <div class="panel">
        <h2>Summary</h2>
        <p>${escapeHtml(report.summary || "Review the score breakdown and detailed answer feedback below.")}</p>
        <h3>Strengths</h3>${chips(report.strengths || [], 6)}
        <h3 style="margin-top:18px">Improvement areas</h3>${chips(report.weaknesses || [], 6)}
      </div>
    </section>
    <section class="panel" style="margin-top:16px">
      <div class="panel-header"><h2>Detailed Q&A</h2><span class="status">${(state.report.questions || []).length} questions</span></div>
      ${renderQADetails(state.report)}
    </section>
    <section class="report-frame" style="margin-top:16px">
      <iframe title="PDF report" src="${state.apiBase}/interview/${state.sessionId}/report/download"></iframe>
    </section>
  `;
  drawRadarChart(report);
}

function renderQADetails(data) {
  const questions = data.questions || [];
  const answers = data.answers || [];
  const evaluations = data.evaluations || [];
  if (!questions.length) return `<p class="muted">Question details are not available yet.</p>`;
  const answerByQuestion = Object.fromEntries(answers.map((answer) => [answer.question_id, answer]));
  const evalByAnswer = Object.fromEntries(evaluations.map((evaluation) => [evaluation.answer_id, evaluation]));
  return questions.map((question, index) => {
    const answer = answerByQuestion[question.id] || {};
    const evaluation = evalByAnswer[answer.id] || {};
    return `
      <details class="panel" style="box-shadow:none;margin-bottom:10px">
        <summary>Q${index + 1}: ${escapeHtml(question.question_text)}</summary>
        <p class="muted">Answer</p>
        <p>${escapeHtml(answer.answer_text || "No answer recorded.")}</p>
        <p><strong>Score:</strong> ${score(evaluation.overall_score)}/10</p>
        <p>${escapeHtml(evaluation.feedback || "")}</p>
      </details>
    `;
  }).join("");
}

function renderHistory() {
  const rows = state.interviews.map((item) => `
    <tr>
      <td><button class="ghost open-session" data-session="${escapeHtml(item.session_id)}">${escapeHtml(item.session_id.slice(0, 8))}</button></td>
      <td>${escapeHtml(item.job_role)}</td>
      <td>${escapeHtml(item.difficulty)}</td>
      <td><span class="status ${item.status === "completed" ? "completed" : ""}">${escapeHtml(item.status)}</span></td>
      <td>${score(item.average_score)}/10</td>
      <td>${fmtDate(item.started_at)}</td>
    </tr>
  `).join("");
  host.innerHTML = `
    <section class="panel">
      <div class="panel-header"><h2>Interview history</h2><button class="secondary" data-go="setup">New session</button></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Session</th><th>Role</th><th>Difficulty</th><th>Status</th><th>Score</th><th>Started</th></tr></thead>
          <tbody>${rows || `<tr><td colspan="6">No interviews found.</td></tr>`}</tbody>
        </table>
      </div>
    </section>
  `;
  bindGoButtons();
  document.querySelectorAll(".open-session").forEach((button) => {
    button.addEventListener("click", async () => {
      state.sessionId = button.dataset.session;
      saveSessionState();
      await navigate("report");
    });
  });
}

function renderSettings() {
  host.innerHTML = `
    <section class="settings-grid">
      <section>
        <h2>API connection</h2>
        <label class="field">Backend API base URL
          <input id="apiBaseInput" value="${escapeHtml(state.apiBase)}" />
        </label>
        <div class="actions-row" style="margin-top:14px">
          <button class="primary" id="saveApiBase">Save</button>
          <button class="secondary" id="testApi">Test connection</button>
        </div>
      </section>
      <section>
        <h2>Local session</h2>
        <p class="muted">Clear browser session state if you want to start a fresh interview flow.</p>
        <button class="danger" id="clearState">Clear local state</button>
      </section>
    </section>
  `;
  document.querySelector("#saveApiBase").addEventListener("click", () => {
    state.apiBase = document.querySelector("#apiBaseInput").value.replace(/\/$/, "");
    saveSessionState();
    checkApi();
    showAlert("API base URL saved.", "success");
  });
  document.querySelector("#testApi").addEventListener("click", checkApi);
  document.querySelector("#clearState").addEventListener("click", () => {
    ["selectedResumeId", "sessionId", "currentQuestion", "chat", "latestEvaluation", "timerStartedAt"].forEach((key) => localStorage.removeItem(key));
    Object.assign(state, { selectedResumeId: "", sessionId: "", currentQuestion: null, chat: [], latestEvaluation: null, timerStartedAt: 0 });
    showAlert("Local session state cleared.", "success");
  });
}

async function render() {
  if (state.view === "dashboard") renderDashboard();
  if (state.view === "upload") renderUpload();
  if (state.view === "setup") renderSetup();
  if (state.view === "interview") renderInterview();
  if (state.view === "report") await renderReport();
  if (state.view === "history") renderHistory();
  if (state.view === "settings") renderSettings();
}

function bindGoButtons() {
  document.querySelectorAll("[data-go]").forEach((button) => {
    button.addEventListener("click", () => navigate(button.dataset.go));
  });
}

function drawDistributionChart(distribution) {
  const canvas = document.querySelector("#distributionChart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const labels = Object.keys(distribution);
  const values = Object.values(distribution).map(Number);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!labels.length) {
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--muted");
    ctx.fillText("No score distribution yet", 140, 150);
    return;
  }
  const max = Math.max(...values, 1);
  const width = 52;
  labels.forEach((label, index) => {
    const x = 44 + index * 76;
    const h = (values[index] / max) * 180;
    const y = 230 - h;
    ctx.fillStyle = "#0f62fe";
    ctx.fillRect(x, y, width, h);
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--text");
    ctx.fillText(label, x, 260);
    ctx.fillText(values[index], x + 18, y - 8);
  });
}

function drawRadarChart(report) {
  const canvas = document.querySelector("#radarChart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const center = { x: canvas.width / 2, y: canvas.height / 2 };
  const radius = 120;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = "rgba(120,169,255,.25)";
  ctx.fillStyle = "rgba(15,98,254,.22)";
  for (let level = 1; level <= 5; level += 1) {
    drawPolygon(ctx, center, radius * (level / 5), dimensions.length, false);
  }
  const points = dimensions.map(([key], index) => {
    const value = score(report[key] ?? report[`${key}_score`] ?? (key === "technical_accuracy" ? report.technical_score : 0));
    const angle = -Math.PI / 2 + index * ((Math.PI * 2) / dimensions.length);
    return {
      x: center.x + Math.cos(angle) * radius * (value / 10),
      y: center.y + Math.sin(angle) * radius * (value / 10),
    };
  });
  ctx.beginPath();
  points.forEach((point, index) => index ? ctx.lineTo(point.x, point.y) : ctx.moveTo(point.x, point.y));
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = "#78a9ff";
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--text");
  dimensions.forEach(([, label], index) => {
    const angle = -Math.PI / 2 + index * ((Math.PI * 2) / dimensions.length);
    ctx.fillText(label, center.x + Math.cos(angle) * 150 - 34, center.y + Math.sin(angle) * 150);
  });
}

function drawPolygon(ctx, center, radius, sides, fill) {
  ctx.beginPath();
  for (let i = 0; i < sides; i += 1) {
    const angle = -Math.PI / 2 + i * ((Math.PI * 2) / sides);
    const x = center.x + Math.cos(angle) * radius;
    const y = center.y + Math.sin(angle) * radius;
    i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
  }
  ctx.closePath();
  fill ? ctx.fill() : ctx.stroke();
}

document.querySelectorAll(".nav-item").forEach((button) => {
  button.addEventListener("click", () => navigate(button.dataset.view));
});

document.querySelector("#refreshButton").addEventListener("click", () => navigate(state.view));
document.querySelector("#themeToggle").addEventListener("change", (event) => {
  document.documentElement.classList.toggle("light", !event.target.checked);
  localStorage.setItem("theme", event.target.checked ? "dark" : "light");
});

const savedTheme = localStorage.getItem("theme") || "dark";
document.documentElement.classList.toggle("light", savedTheme === "light");
document.querySelector("#themeToggle").checked = savedTheme !== "light";

checkApi();
navigate(state.view);
