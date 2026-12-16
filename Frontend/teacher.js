let currentTeacher = null;
let teacherClasses = [];
let teacherLectures = [];
let mediaRecorder = null;
let recordedChunks = [];
let recordingTimer = null;
let recordingSeconds = 0;
let draftQuiz = null;

(async function initTeacherPortal() {
  currentTeacher = await requireAuth("teacher");
  if (!currentTeacher) return;

  document.getElementById("teacher-name").textContent =
    `${currentTeacher.user.full_name} (${currentTeacher.profile.department || "Teacher"})`;

  const today = new Date().toISOString().slice(0, 10);
  document.getElementById("lec-date").value = today;
  document.getElementById("att-date").value = today;

  await Promise.all([
    loadClasses(),
    loadLectures(),
    loadAssignments(),
    loadQuizzes(),
    renderNotificationCenter("teacher-notifs", "notif-badge"),
  ]);
})();

function switchTeacherTab(tabName) {
  document.querySelectorAll(".tab-panel").forEach((el) => el.classList.add("hidden"));
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.getElementById(`tab-${tabName}`).classList.remove("hidden");
  if (tabName === "attendance") {
    loadAttendanceRoster();
    loadAttendanceReport();
  }
  if (tabName === "notifications") {
    renderNotificationCenter("teacher-notifs", "notif-badge");
  }
}

function populateClassSelects() {
  const ids = ["lec-class-id", "asgn-class-id", "att-class-id"];
  ids.forEach((selectId) => {
    const sel = document.getElementById(selectId);
    if (!sel) return;
    const prev = sel.value;
    if (!teacherClasses.length) {
      sel.innerHTML = `<option value="">No classes created yet</option>`;
      return;
    }
    sel.innerHTML = teacherClasses
      .map(
        (c) =>
          `<option value="${c.class_id}">${escapeHtml(c.class_name)} (${escapeHtml(c.section)} - ${escapeHtml(c.academic_year)})</option>`
      )
      .join("");
    if (prev && teacherClasses.some((c) => c.class_id === prev)) {
      sel.value = prev;
    }
  });
}

async function loadClasses() {
  const container = document.getElementById("classes-list");
  try {
    teacherClasses = await apiFetch("/api/classes");
    populateClassSelects();
    if (!teacherClasses.length) {
      container.innerHTML = `<div class="empty-state">No classes yet. Create your first class on the left.</div>`;
      return;
    }
    container.innerHTML = teacherClasses
      .map(
        (c) => `
      <div class="item-card">
        <div class="item-top">
          <div>
            <strong>${escapeHtml(c.class_name)}</strong>
            <div class="muted">Section ${escapeHtml(c.section)} • ${escapeHtml(c.academic_year)}</div>
          </div>
          <span class="badge badge-info">Class</span>
        </div>
        <div class="item-actions">
          <button class="btn-sm" onclick="viewRoster('${c.class_id}', '${escapeHtml(c.class_name)}')">View Students</button>
          <button class="btn-danger btn-sm" onclick="deleteClass('${c.class_id}')">Delete</button>
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function createClass(e) {
  e.preventDefault();
  try {
    await apiFetch("/api/classes", {
      method: "POST",
      body: JSON.stringify({
        class_name: document.getElementById("cls-name").value,
        section: document.getElementById("cls-section").value,
        academic_year: document.getElementById("cls-year").value,
      }),
    });
    e.target.reset();
    document.getElementById("cls-year").value = "2026-2027";
    showToast("global-toast", "Class created successfully!");
    await loadClasses();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function deleteClass(classId) {
  if (!confirm("Delete this class?")) return;
  try {
    await apiFetch(`/api/classes/${classId}`, { method: "DELETE" });
    showToast("global-toast", "Class deleted.");
    await loadClasses();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function viewRoster(classId, className) {
  document.getElementById("roster-title").textContent = `Enrolled Students — ${className}`;
  const container = document.getElementById("roster-container");
  container.className = "";
  container.innerHTML = `<div class="muted">Loading students...</div>`;
  try {
    const students = await apiFetch(`/api/classes/${classId}/students`);
    if (!students.length) {
      container.innerHTML = `<div class="empty-state">No students enrolled in this class yet.</div>`;
      return;
    }
    container.innerHTML = `
      <table>
        <thead><tr><th>Roll No</th><th>Full Name</th><th>Email</th><th>Phone</th></tr></thead>
        <tbody>
          ${students
            .map(
              (s) => `
            <tr>
              <td>${escapeHtml(s.roll_number)}</td>
              <td>${escapeHtml(s.full_name)}</td>
              <td>${escapeHtml(s.email)}</td>
              <td>${escapeHtml(s.phone)}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

// ---------------- LECTURE RECORDING & AI PIPELINE ----------------
async function startRecording() {
  if (!document.getElementById("lec-class-id").value) {
    showToast("global-toast", "Create/select a class first.", true);
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recordedChunks = [];
    const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
    mediaRecorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);

    mediaRecorder.ondataavailable = (ev) => {
      if (ev.data.size > 0) recordedChunks.push(ev.data);
    };

    mediaRecorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      clearInterval(recordingTimer);
      const blob = new Blob(recordedChunks, { type: mediaRecorder.mimeType || "audio/webm" });
      const preview = document.getElementById("rec-preview");
      preview.src = URL.createObjectURL(blob);
      preview.classList.remove("hidden");
      await uploadAndProcessLecture(blob, "lecture_recording.webm", blob.type || "audio/webm");
    };

    mediaRecorder.start();
    recordingSeconds = 0;
    document.getElementById("rec-timer").textContent = "Recording: 0s";
    recordingTimer = setInterval(() => {
      recordingSeconds += 1;
      document.getElementById("rec-timer").textContent = `Recording: ${recordingSeconds}s`;
    }, 1000);

    document.getElementById("btn-start-rec").classList.add("hidden");
    document.getElementById("btn-stop-rec").classList.remove("hidden");
  } catch (err) {
    showToast("global-toast", `Microphone error: ${err.message}`, true);
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== "inactive") {
    mediaRecorder.stop();
  }
  document.getElementById("btn-start-rec").classList.remove("hidden");
  document.getElementById("btn-stop-rec").classList.add("hidden");
  document.getElementById("rec-timer").textContent = "Uploading & running AI pipeline...";
}

async function processSelectedAudioFile() {
  const fileInput = document.getElementById("lec-file-input");
  const file = fileInput.files[0];
  if (!file) {
    showToast("global-toast", "Please choose an audio file first.", true);
    return;
  }
  await uploadAndProcessLecture(file, file.name, file.type || "audio/mpeg");
}

async function uploadAndProcessLecture(blobOrFile, filename, contentType) {
  const classId = document.getElementById("lec-class-id").value;
  const title = document.getElementById("lec-title").value.trim() || `Lecture ${new Date().toLocaleDateString()}`;
  const lecDate = document.getElementById("lec-date").value || new Date().toISOString().slice(0, 10);

  if (!classId) {
    showToast("global-toast", "Please select a class.", true);
    return;
  }

  const statusBox = document.getElementById("lec-processing-status");
  statusBox.textContent = "1/3 Requesting S3 upload URL...";
  statusBox.className = "message success";
  statusBox.classList.remove("hidden");

  try {
    const presign = await apiFetch("/api/storage/lecture-upload-url", {
      method: "POST",
      body: JSON.stringify({ class_id: classId, filename, content_type: contentType }),
    });

    statusBox.textContent = "2/3 Uploading audio to Amazon S3...";
    await uploadToS3Presigned(presign.upload_url, blobOrFile, contentType);

    statusBox.textContent = "3/3 Transcribing with Whisper & extracting summary/assignments via Groq...";
    const processed = await apiFetch("/api/lectures", {
      method: "POST",
      body: JSON.stringify({
        class_id: classId,
        lecture_title: title,
        lecture_date: lecDate,
        s3_key: presign.s3_key,
      }),
    });

    statusBox.textContent = "Lecture processed and saved!";
    document.getElementById("rec-timer").textContent = "Done";
    renderLectureOutput(processed);
    await Promise.all([loadLectures(), loadAssignments()]);
  } catch (err) {
    statusBox.textContent = err.message;
    statusBox.className = "message error";
    document.getElementById("rec-timer").textContent = "Error";
  }
}

function renderLectureOutput(data) {
  const box = document.getElementById("latest-lecture-output");
  box.className = "";
  const lec = data.lecture || {};
  const sum = data.summary || {};
  const asgn = data.assignment || null;
  box.innerHTML = `
    <div class="list-stack">
      <div class="item-card">
        <strong>${escapeHtml(lec.lecture_title)}</strong>
        <div class="muted">Date: ${formatDate(lec.lecture_date)}</div>
      </div>
      <div class="item-card">
        <strong>AI Summary</strong>
        <p>${escapeHtml(sum.summary || "No summary generated.")}</p>
      </div>
      <div class="item-card">
        <strong>Extracted Assignment</strong>
        ${
          asgn
            ? `<p><strong>${escapeHtml(asgn.title)}</strong><br/>${escapeHtml(asgn.description)}<br/><span class="muted">Due: ${formatDateTime(asgn.due_date)}</span></p>`
            : `<p class="muted">No assignment detected in this lecture.</p>`
        }
      </div>
      <div class="item-card">
        <strong>Transcript</strong>
        <p class="muted" style="white-space:pre-wrap;">${escapeHtml(lec.transcript || "No transcript.")}</p>
      </div>
    </div>`;
}

async function loadLectures() {
  const container = document.getElementById("lectures-list");
  try {
    teacherLectures = await apiFetch("/api/lectures");
    const quizSel = document.getElementById("quiz-lecture-id");
    if (quizSel) {
      quizSel.innerHTML = teacherLectures.length
        ? teacherLectures
            .map((l) => `<option value="${l.lecture_id}">${escapeHtml(l.lecture_title)} (${formatDate(l.lecture_date)})</option>`)
            .join("")
        : `<option value="">No lectures recorded yet</option>`;
    }

    if (!teacherLectures.length) {
      container.innerHTML = `<div class="empty-state">No lectures recorded yet.</div>`;
      return;
    }

    container.innerHTML = teacherLectures
      .map(
        (l) => `
      <div class="item-card">
        <div class="item-top">
          <div>
            <strong>${escapeHtml(l.lecture_title)}</strong>
            <div class="muted">Date: ${formatDate(l.lecture_date)}</div>
          </div>
          <div class="item-actions" style="margin-top:0;">
            <button class="btn-sm" onclick="inspectLecture('${l.lecture_id}')">View Summary &amp; Transcript</button>
            ${l.audio_url ? `<button class="btn-secondary btn-sm" onclick="downloadS3File('${escapeHtml(l.audio_url)}')">Play/Download Audio</button>` : ""}
            <button class="btn-danger btn-sm" onclick="deleteLecture('${l.lecture_id}')">Delete</button>
          </div>
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function inspectLecture(lectureId) {
  try {
    const data = await apiFetch(`/api/lectures/${lectureId}`);
    renderLectureOutput(data);
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function deleteLecture(lectureId) {
  if (!confirm("Delete this lecture and its summary/assignments/quizzes?")) return;
  try {
    await apiFetch(`/api/lectures/${lectureId}`, { method: "DELETE" });
    showToast("global-toast", "Lecture deleted.");
    await Promise.all([loadLectures(), loadAssignments(), loadQuizzes()]);
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

// ---------------- ASSIGNMENTS & SUBMISSIONS ----------------
async function createAssignment(e) {
  e.preventDefault();
  try {
    const dueVal = document.getElementById("asgn-due").value;
    await apiFetch("/api/assignments", {
      method: "POST",
      body: JSON.stringify({
        class_id: document.getElementById("asgn-class-id").value,
        title: document.getElementById("asgn-title").value,
        description: document.getElementById("asgn-desc").value,
        due_date: new Date(dueVal).toISOString(),
      }),
    });
    e.target.reset();
    showToast("global-toast", "Assignment published!");
    await loadAssignments();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadAssignments() {
  const container = document.getElementById("assignments-list");
  try {
    const list = await apiFetch("/api/assignments");
    if (!list.length) {
      container.innerHTML = `<div class="empty-state">No assignments yet.</div>`;
      return;
    }
    container.innerHTML = list
      .map(
        (a) => `
      <div class="item-card">
        <div class="item-top">
          <div>
            <strong>${escapeHtml(a.title)}</strong>
            <div class="muted">${escapeHtml(a.class_name || "")} (${escapeHtml(a.section || "")}) • Due: ${formatDateTime(a.due_date)}</div>
            <p style="margin:0.4rem 0 0 0;">${escapeHtml(a.description || "")}</p>
          </div>
          <span class="badge ${a.is_overdue ? "badge-danger" : "badge-info"}">
            ${a.submitted_count}/${a.total_students} Submitted
          </span>
        </div>
        <div class="item-actions">
          <button class="btn-sm" onclick="viewSubmissions('${a.assignment_id}', '${escapeHtml(a.title)}')">View Submissions (${a.pending_count} pending)</button>
          <button class="btn-secondary btn-sm" onclick="editAssignmentPrompt('${a.assignment_id}', '${escapeHtml(a.title)}', '${escapeHtml(a.description || "")}')">Edit</button>
          <button class="btn-danger btn-sm" onclick="deleteAssignment('${a.assignment_id}')">Delete</button>
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function editAssignmentPrompt(id, currentTitle, currentDesc) {
  const title = prompt("Assignment Title:", currentTitle);
  if (title === null) return;
  const description = prompt("Assignment Description:", currentDesc);
  if (description === null) return;
  const dueInput = prompt("New Due Date (YYYY-MM-DDTHH:MM, leave blank to keep current):", "");
  const payload = { title, description };
  if (dueInput && dueInput.trim()) {
    payload.due_date = new Date(dueInput.trim()).toISOString();
  }
  try {
    await apiFetch(`/api/assignments/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    showToast("global-toast", "Assignment updated.");
    await loadAssignments();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function deleteAssignment(id) {
  if (!confirm("Delete this assignment?")) return;
  try {
    await apiFetch(`/api/assignments/${id}`, { method: "DELETE" });
    showToast("global-toast", "Assignment deleted.");
    await loadAssignments();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function viewSubmissions(assignmentId, title) {
  document.getElementById("submissions-title").textContent = `Submissions — ${title}`;
  const panel = document.getElementById("submissions-panel");
  panel.className = "";
  panel.innerHTML = `<div class="muted">Loading submissions...</div>`;
  try {
    const data = await apiFetch(`/api/assignments/${assignmentId}/submissions`);
    const rows = data.students || [];
    if (!rows.length) {
      panel.innerHTML = `<div class="empty-state">No students enrolled in this assignment's class.</div>`;
      return;
    }
    panel.innerHTML = `
      <div class="muted" style="margin-bottom:0.75rem;">
        Total: ${data.summary.total_students} • Submitted: ${data.summary.submitted} • Pending: ${data.summary.pending} • Overdue: ${data.summary.overdue}
      </div>
      <table>
        <thead><tr><th>Roll No</th><th>Student</th><th>Status</th><th>Submitted At</th><th>File</th><th>Evaluate</th></tr></thead>
        <tbody>
          ${rows
            .map(
              (r) => `
            <tr>
              <td>${escapeHtml(r.roll_number)}</td>
              <td>${escapeHtml(r.full_name)}</td>
              <td><span class="badge ${r.status === "overdue" ? "badge-danger" : r.status === "pending" ? "badge-warning" : "badge-success"}">${escapeHtml(r.status)}</span></td>
              <td>${formatDateTime(r.submitted_at)}</td>
              <td>${r.submission_url ? `<button class="btn-secondary btn-sm" onclick="downloadS3File('${escapeHtml(r.submission_url)}')">Download</button>` : "—"}</td>
              <td>
                ${
                  r.submission_id
                    ? `<select onchange="evaluateSubmission('${r.submission_id}', this.value, '${assignmentId}', '${escapeHtml(title)}')">
                        ${["submitted", "approved", "graded", "needs_revision", "late"]
                          .map((st) => `<option value="${st}" ${r.status === st ? "selected" : ""}>${st}</option>`)
                          .join("")}
                      </select>`
                    : "—"
                }
              </td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  } catch (err) {
    panel.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function evaluateSubmission(submissionId, newStatus, assignmentId, title) {
  try {
    await apiFetch(`/api/assignments/submissions/${submissionId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    showToast("global-toast", `Submission marked as ${newStatus}.`);
    await viewSubmissions(assignmentId, title);
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

// ---------------- AI QUIZ GENERATOR & PUBLISHING ----------------
async function generateQuizDraft() {
  const lectureId = document.getElementById("quiz-lecture-id").value;
  if (!lectureId) {
    showToast("global-toast", "Select a lecture first.", true);
    return;
  }
  const btn = document.getElementById("btn-gen-quiz");
  btn.disabled = true;
  btn.textContent = "Generating MCQ Quiz with Groq AI...";

  try {
    draftQuiz = await apiFetch("/api/quizzes/generate", {
      method: "POST",
      body: JSON.stringify({
        lecture_id: lectureId,
        title: document.getElementById("quiz-title-input").value || null,
      }),
    });
    document.getElementById("quiz-title-input").value = draftQuiz.title;
    renderDraftQuizEditor();
    document.getElementById("quiz-draft-editor").classList.remove("hidden");
  } catch (err) {
    showToast("global-toast", err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate Quiz with AI";
  }
}

function renderDraftQuizEditor() {
  const container = document.getElementById("quiz-draft-questions");
  container.innerHTML = (draftQuiz.questions || [])
    .map(
      (q, i) => `
    <div class="quiz-q-card">
      <div class="form-group">
        <label>Question ${i + 1}</label>
        <input type="text" id="dq-q-${i}" value="${escapeHtml(q.question)}" />
      </div>
      ${(q.options || [])
        .map(
          (opt, oi) => `
        <div class="form-group">
          <label>Option ${oi + 1}</label>
          <input type="text" id="dq-opt-${i}-${oi}" value="${escapeHtml(opt)}" />
        </div>`
        )
        .join("")}
      <div class="form-group">
        <label>Correct Answer (exact text)</label>
        <input type="text" id="dq-ans-${i}" value="${escapeHtml(q.correct_answer)}" />
      </div>
      <div class="form-group">
        <label>Explanation</label>
        <input type="text" id="dq-exp-${i}" value="${escapeHtml(q.explanation || "")}" />
      </div>
    </div>`
    )
    .join("");
}

async function publishDraftQuiz() {
  if (!draftQuiz) return;
  const editedQuestions = (draftQuiz.questions || []).map((q, i) => ({
    question: document.getElementById(`dq-q-${i}`).value,
    options: (q.options || []).map((_, oi) => document.getElementById(`dq-opt-${i}-${oi}`).value),
    correct_answer: document.getElementById(`dq-ans-${i}`).value,
    explanation: document.getElementById(`dq-exp-${i}`).value,
  }));

  try {
    await apiFetch("/api/quizzes", {
      method: "POST",
      body: JSON.stringify({
        lecture_id: draftQuiz.lecture_id,
        title: document.getElementById("quiz-title-input").value || draftQuiz.title,
        questions: editedQuestions,
      }),
    });
    draftQuiz = null;
    document.getElementById("quiz-draft-editor").classList.add("hidden");
    document.getElementById("quiz-title-input").value = "";
    showToast("global-toast", "Quiz published to students!");
    await loadQuizzes();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadQuizzes() {
  const container = document.getElementById("quizzes-list");
  try {
    const quizzes = await apiFetch("/api/quizzes");
    if (!quizzes.length) {
      container.innerHTML = `<div class="empty-state">No quizzes published yet.</div>`;
      return;
    }
    container.innerHTML = quizzes
      .map(
        (q) => `
      <div class="item-card">
        <div class="item-top">
          <div>
            <strong>${escapeHtml(q.title)}</strong>
            <div class="muted">${escapeHtml(q.lecture_title || "")} • ${q.question_count} Questions • Attempts: ${q.attempt_count} ${q.average_score !== null ? `(Avg ${q.average_score}%)` : ""}</div>
          </div>
          <div class="item-actions" style="margin-top:0;">
            <button class="btn-sm" onclick="viewQuizAttempts('${q.quiz_id}', '${escapeHtml(q.title)}')">View Attempts</button>
            <button class="btn-danger btn-sm" onclick="deleteQuiz('${q.quiz_id}')">Delete</button>
          </div>
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function viewQuizAttempts(quizId, title) {
  document.getElementById("quiz-attempts-title").textContent = `Quiz Attempts — ${title}`;
  const panel = document.getElementById("quiz-attempts-panel");
  panel.className = "";
  try {
    const data = await apiFetch(`/api/quizzes/${quizId}/attempts`);
    const attempts = data.attempts || [];
    if (!attempts.length) {
      panel.innerHTML = `<div class="empty-state">No students have attempted this quiz yet.</div>`;
      return;
    }
    panel.innerHTML = `
      <table>
        <thead><tr><th>Roll No</th><th>Student</th><th>Score</th><th>Attempted At</th></tr></thead>
        <tbody>
          ${attempts
            .map(
              (a) => `
            <tr>
              <td>${escapeHtml(a.roll_number)}</td>
              <td>${escapeHtml(a.full_name)}</td>
              <td><strong>${a.score}%</strong></td>
              <td>${formatDateTime(a.attempted_at)}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  } catch (err) {
    panel.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function deleteQuiz(quizId) {
  if (!confirm("Delete this quiz?")) return;
  try {
    await apiFetch(`/api/quizzes/${quizId}`, { method: "DELETE" });
    showToast("global-toast", "Quiz deleted.");
    await loadQuizzes();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

// ---------------- ATTENDANCE ----------------
async function loadAttendanceRoster() {
  const classId = document.getElementById("att-class-id").value;
  const list = document.getElementById("att-roster-list");
  if (!classId) {
    list.innerHTML = `<div class="empty-state">No class selected.</div>`;
    return;
  }
  try {
    const students = await apiFetch(`/api/classes/${classId}/students`);
    if (!students.length) {
      list.innerHTML = `<div class="empty-state">No students enrolled in this class.</div>`;
      return;
    }
    list.innerHTML = students
      .map(
        (s) => `
      <div class="item-card" style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">
        <div>
          <strong>${escapeHtml(s.full_name)}</strong>
          <div class="muted">${escapeHtml(s.roll_number)}</div>
        </div>
        <select class="att-status-select" data-student-id="${s.student_id}" style="width:auto;">
          <option value="present">Present</option>
          <option value="absent">Absent</option>
          <option value="late">Late</option>
        </select>
      </div>`
      )
      .join("");
    await loadAttendanceReport();
  } catch (err) {
    list.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function submitAttendance() {
  const classId = document.getElementById("att-class-id").value;
  const attDate = document.getElementById("att-date").value;
  const selects = document.querySelectorAll(".att-status-select");
  if (!classId || !selects.length) {
    showToast("global-toast", "No students to mark attendance for.", true);
    return;
  }
  const records = Array.from(selects).map((sel) => ({
    student_id: sel.dataset.studentId,
    status: sel.value,
  }));
  try {
    await apiFetch("/api/attendance/mark", {
      method: "POST",
      body: JSON.stringify({ class_id: classId, attendance_date: attDate, records }),
    });
    showToast("global-toast", "Attendance saved!");
    await loadAttendanceReport();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadAttendanceReport() {
  const classId = document.getElementById("att-class-id").value;
  const panel = document.getElementById("att-report-panel");
  if (!classId) return;
  panel.className = "";
  try {
    const data = await apiFetch(`/api/attendance/class/${classId}`);
    const stats = data.student_stats || [];
    if (!stats.length) {
      panel.innerHTML = `<div class="empty-state">No attendance records yet.</div>`;
      return;
    }
    panel.innerHTML = `
      <div class="muted" style="margin-bottom:0.75rem;">
        Class Overall: <strong>${data.class_stats.attendance_percentage}%</strong>
        (Present: ${data.class_stats.present}, Absent: ${data.class_stats.absent}, Late: ${data.class_stats.late})
      </div>
      <table>
        <thead><tr><th>Roll No</th><th>Student</th><th>Present</th><th>Absent</th><th>%</th></tr></thead>
        <tbody>
          ${stats
            .map(
              (s) => `
            <tr>
              <td>${escapeHtml(s.roll_number)}</td>
              <td>${escapeHtml(s.full_name)}</td>
              <td>${s.present}</td>
              <td>${s.absent}</td>
              <td><strong>${s.attendance_percentage}%</strong></td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  } catch (err) {
    panel.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function runOverdueChecks() {
  try {
    const res = await apiFetch("/api/notifications/run-checks", { method: "POST" });
    showToast(
      "global-toast",
      `Checks complete: ${res.reminders_sent} reminders, ${res.student_overdue_sent} student overdue, ${res.parent_alerts_sent} parent alerts.`
    );
    await renderNotificationCenter("teacher-notifs", "notif-badge");
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}
