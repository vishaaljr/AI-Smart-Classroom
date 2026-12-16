let currentStudent = null;

(async function initStudentPortal() {
  currentStudent = await requireAuth("student");
  if (!currentStudent) return;

  document.getElementById("student-name").textContent =
    `${currentStudent.user.full_name} (${currentStudent.profile.roll_number || "Student"})`;

  await refreshAllStudentData();
})();

async function refreshAllStudentData() {
  await Promise.all([
    loadStudentDashboard(),
    loadStudentClasses(),
    loadStudentLectures(),
    loadStudentAssignments(),
    loadStudentQuizzes(),
    loadStudentAttendance(),
    renderNotificationCenter("student-notifs", "notif-badge"),
  ]);
}

function switchStudentTab(tabName) {
  document.querySelectorAll(".tab-panel").forEach((el) => el.classList.add("hidden"));
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.getElementById(`tab-${tabName}`).classList.remove("hidden");
  if (tabName === "notifications") {
    renderNotificationCenter("student-notifs", "notif-badge");
  }
}

async function loadStudentDashboard() {
  try {
    const d = await apiFetch("/api/students/dashboard");
    const perf = d.academic_performance || {};
    const counts = d.assignments?.counts || {};

    document.getElementById("student-stats-grid").innerHTML = `
      <div class="stat-card">
        <div class="stat-label">Attendance</div>
        <div class="stat-value">${perf.attendance_percentage ?? 0}%</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Avg Quiz Score</div>
        <div class="stat-value success-text">${perf.average_quiz_score !== null ? perf.average_quiz_score + "%" : "—"}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Pending / Upcoming</div>
        <div class="stat-value">${counts.pending || 0} <span class="muted">(${counts.upcoming || 0} soon)</span></div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Overdue Assignments</div>
        <div class="stat-value ${counts.overdue ? "danger" : ""}">${counts.overdue || 0}</div>
      </div>`;

    const urgent = [...(d.assignments?.overdue || []), ...(d.assignments?.upcoming || [])];
    const asgnEl = document.getElementById("overview-assignments");
    asgnEl.innerHTML = urgent.length
      ? urgent
          .map(
            (a) => `
          <div class="item-card">
            <div class="item-top">
              <div>
                <strong>${escapeHtml(a.title)}</strong>
                <div class="muted">${escapeHtml(a.class_name || "")} • Due: ${formatDateTime(a.due_date)}</div>
              </div>
              <span class="badge ${a.is_overdue ? "badge-danger" : "badge-warning"}">${a.is_overdue ? "Overdue" : "Due Soon"}</span>
            </div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">No overdue or urgent assignments!</div>`;

    const lecs = d.recent_lectures || [];
    const lecEl = document.getElementById("overview-lectures");
    lecEl.innerHTML = lecs.length
      ? lecs
          .slice(0, 5)
          .map(
            (l) => `
          <div class="item-card">
            <strong>${escapeHtml(l.lecture_title)}</strong>
            <div class="muted">${formatDate(l.lecture_date)}</div>
            <p style="margin:0.35rem 0 0 0;">${escapeHtml(l.summary || "Summary unavailable.")}</p>
          </div>`
          )
          .join("")
      : `<div class="empty-state">No lecture summaries yet.</div>`;
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadStudentClasses() {
  const enrolledEl = document.getElementById("enrolled-classes-list");
  const availEl = document.getElementById("available-classes-list");
  try {
    const [enrolled, available] = await Promise.all([
      apiFetch("/api/classes"),
      apiFetch("/api/classes/available"),
    ]);

    enrolledEl.innerHTML = enrolled.length
      ? enrolled
          .map(
            (c) => `
          <div class="item-card">
            <div class="item-top">
              <div>
                <strong>${escapeHtml(c.class_name)}</strong>
                <div class="muted">Section ${escapeHtml(c.section)} • ${escapeHtml(c.academic_year)}</div>
              </div>
              <button class="btn-danger btn-sm" onclick="unenrollClass('${c.class_id}')">Unenroll</button>
            </div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">You are not enrolled in any classes yet.</div>`;

    const notEnrolled = available.filter((c) => !c.is_enrolled);
    availEl.innerHTML = notEnrolled.length
      ? notEnrolled
          .map(
            (c) => `
          <div class="item-card">
            <div class="item-top">
              <div>
                <strong>${escapeHtml(c.class_name)}</strong>
                <div class="muted">Section ${escapeHtml(c.section)} • Teacher: ${escapeHtml(c.teacher_name || "Instructor")}</div>
              </div>
              <button class="btn-success btn-sm" onclick="enrollClass('${c.class_id}')">Enroll</button>
            </div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">No additional classes available to enroll.</div>`;
  } catch (err) {
    enrolledEl.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function enrollClass(classId) {
  try {
    await apiFetch("/api/enrollments", {
      method: "POST",
      body: JSON.stringify({ class_id: classId }),
    });
    showToast("global-toast", "Enrolled in class!");
    await refreshAllStudentData();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function unenrollClass(classId) {
  if (!confirm("Unenroll from this class?")) return;
  try {
    await apiFetch(`/api/enrollments/${classId}`, { method: "DELETE" });
    showToast("global-toast", "Unenrolled from class.");
    await refreshAllStudentData();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadStudentLectures() {
  const container = document.getElementById("student-lectures-list");
  try {
    const lectures = await apiFetch("/api/lectures");
    if (!lectures.length) {
      container.innerHTML = `<div class="empty-state">No lectures available for your enrolled classes.</div>`;
      return;
    }
    container.innerHTML = lectures
      .map(
        (l) => `
      <div class="item-card">
        <div class="item-top">
          <div>
            <strong>${escapeHtml(l.lecture_title)}</strong>
            <div class="muted">${formatDate(l.lecture_date)}</div>
          </div>
          <div class="item-actions" style="margin-top:0;">
            <button class="btn-sm" onclick="viewStudentLecture('${l.lecture_id}')">Read Summary</button>
            ${l.audio_url ? `<button class="btn-secondary btn-sm" onclick="downloadS3File('${escapeHtml(l.audio_url)}')">Audio</button>` : ""}
          </div>
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function viewStudentLecture(lectureId) {
  const detail = document.getElementById("student-lecture-detail");
  detail.className = "";
  try {
    const data = await apiFetch(`/api/lectures/${lectureId}`);
    detail.innerHTML = `
      <div class="list-stack">
        <div class="item-card">
          <strong>${escapeHtml(data.lecture.lecture_title)}</strong>
          <div class="muted">${formatDate(data.lecture.lecture_date)}</div>
        </div>
        <div class="item-card">
          <strong>AI Summary</strong>
          <p>${escapeHtml(data.summary?.summary || "No summary available.")}</p>
        </div>
        <div class="item-card">
          <strong>Transcript</strong>
          <p class="muted" style="white-space:pre-wrap;">${escapeHtml(data.lecture.transcript || "No transcript available.")}</p>
        </div>
      </div>`;
  } catch (err) {
    detail.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function loadStudentAssignments() {
  const container = document.getElementById("student-assignments-list");
  try {
    const list = await apiFetch("/api/assignments");
    if (!list.length) {
      container.innerHTML = `<div class="empty-state">No assignments for your enrolled classes yet.</div>`;
      return;
    }
    container.innerHTML = list
      .map((a) => {
        const sub = a.submission;
        const badgeClass =
          a.effective_status === "overdue"
            ? "badge-danger"
            : a.effective_status === "pending"
              ? "badge-warning"
              : "badge-success";
        return `
        <div class="item-card">
          <div class="item-top">
            <div>
              <strong>${escapeHtml(a.title)}</strong>
              <div class="muted">${escapeHtml(a.class_name || "")} (${escapeHtml(a.section || "")}) • Due: ${formatDateTime(a.due_date)}</div>
              <p style="margin:0.4rem 0 0 0;">${escapeHtml(a.description || "")}</p>
            </div>
            <span class="badge ${badgeClass}">${escapeHtml(a.effective_status)}</span>
          </div>
          <div class="item-actions" style="align-items:center;">
            <input type="file" id="sub-file-${a.assignment_id}" style="max-width:260px;" />
            <button class="btn-sm" onclick="submitAssignmentFile('${a.assignment_id}')">${sub ? "Resubmit File" : "Upload & Submit"}</button>
            ${sub?.submission_url ? `<button class="btn-secondary btn-sm" onclick="downloadS3File('${escapeHtml(sub.submission_url)}')">My Uploaded File</button>` : ""}
          </div>
        </div>`;
      })
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function submitAssignmentFile(assignmentId) {
  const input = document.getElementById(`sub-file-${assignmentId}`);
  const file = input?.files?.[0];
  if (!file) {
    showToast("global-toast", "Please choose a file to upload.", true);
    return;
  }

  try {
    const contentType = file.type || "application/octet-stream";
    const presign = await apiFetch("/api/storage/submission-upload-url", {
      method: "POST",
      body: JSON.stringify({
        assignment_id: assignmentId,
        filename: file.name,
        content_type: contentType,
      }),
    });

    await uploadToS3Presigned(presign.upload_url, file, contentType);

    await apiFetch(`/api/assignments/${assignmentId}/submit`, {
      method: "POST",
      body: JSON.stringify({ submission_url: presign.s3_key }),
    });

    showToast("global-toast", "Assignment submitted successfully!");
    await Promise.all([loadStudentAssignments(), loadStudentDashboard()]);
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadStudentQuizzes() {
  const container = document.getElementById("student-quizzes-list");
  try {
    const quizzes = await apiFetch("/api/quizzes");
    if (!quizzes.length) {
      container.innerHTML = `<div class="empty-state">No quizzes published for your classes yet.</div>`;
      return;
    }
    container.innerHTML = quizzes
      .map(
        (q) => `
      <div class="item-card">
        <div class="item-top">
          <div>
            <strong>${escapeHtml(q.title)}</strong>
            <div class="muted">${escapeHtml(q.class_name || "")} • ${escapeHtml(q.lecture_title || "")} • ${q.question_count} Qs</div>
          </div>
          ${
            q.my_attempt
              ? `<span class="badge badge-success">Score: ${q.my_attempt.score}%</span>`
              : `<span class="badge badge-info">Not Attempted</span>`
          }
        </div>
        <div class="item-actions">
          <button class="btn-sm" onclick="openQuizRunner('${q.quiz_id}')">${q.my_attempt ? "Review Answers" : "Attempt Quiz"}</button>
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function openQuizRunner(quizId) {
  const panel = document.getElementById("quiz-runner-panel");
  panel.className = "";
  try {
    const q = await apiFetch(`/api/quizzes/${quizId}`);
    document.getElementById("quiz-runner-title").textContent = q.title;
    const questions = q.questions || [];
    const attempt = q.my_attempt;

    if (attempt) {
      const selected = attempt.answers || [];
      panel.innerHTML = `
        <div class="message success" style="margin-top:0; margin-bottom:0.75rem;">
          Your Score: <strong>${attempt.score}%</strong> (Attempted ${formatDateTime(attempt.attempted_at)})
        </div>
        ${questions
          .map(
            (item, idx) => `
          <div class="quiz-q-card">
            <strong>Q${idx + 1}: ${escapeHtml(item.question)}</strong>
            <div class="muted" style="margin-top:0.35rem;">Your Answer: ${escapeHtml(selected[idx] || "—")}</div>
            <div style="color:#34d399; font-size:0.88rem;">Correct Answer: ${escapeHtml(item.correct_answer)}</div>
            ${item.explanation ? `<div class="muted" style="margin-top:0.25rem;">${escapeHtml(item.explanation)}</div>` : ""}
          </div>`
          )
          .join("")}`;
      return;
    }

    panel.innerHTML = `
      <form onsubmit="submitQuizAttempt(event, '${quizId}', ${questions.length})">
        ${questions
          .map(
            (item, idx) => `
          <div class="quiz-q-card">
            <strong>Q${idx + 1}: ${escapeHtml(item.question)}</strong>
            <div style="margin-top:0.5rem;">
              ${(item.options || [])
                .map(
                  (opt) => `
                <label class="option-label">
                  <input type="radio" name="q-${idx}" value="${escapeHtml(opt)}" required />
                  <span>${escapeHtml(opt)}</span>
                </label>`
                )
                .join("")}
            </div>
          </div>`
          )
          .join("")}
        <button type="submit" class="btn-success btn-full">Submit Quiz</button>
      </form>`;
  } catch (err) {
    panel.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function submitQuizAttempt(e, quizId, count) {
  e.preventDefault();
  const answers = [];
  for (let i = 0; i < count; i++) {
    const checked = document.querySelector(`input[name="q-${i}"]:checked`);
    answers.push(checked ? checked.value : "");
  }
  try {
    const res = await apiFetch(`/api/quizzes/${quizId}/attempt`, {
      method: "POST",
      body: JSON.stringify({ answers }),
    });
    showToast("global-toast", `Quiz submitted! Score: ${res.score}%`);
    await Promise.all([loadStudentQuizzes(), loadStudentDashboard(), openQuizRunner(quizId)]);
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadStudentAttendance() {
  const sumEl = document.getElementById("student-att-summary");
  const histEl = document.getElementById("student-att-history");
  try {
    const data = await apiFetch("/api/attendance/me");
    sumEl.innerHTML = `
      <div class="stat-value">${data.overall_percentage}%</div>
      <div class="muted" style="margin-bottom:0.75rem;">Present: ${data.present} • Late: ${data.late} • Absent: ${data.absent} • Total: ${data.total_sessions}</div>
      <div class="list-stack">
        ${(data.per_class || [])
          .map(
            (c) => `
          <div class="item-card">
            <strong>${escapeHtml(c.class_name)} (${escapeHtml(c.section)})</strong>
            <div class="muted">${c.attendance_percentage}% (${c.present}/${c.total} sessions)</div>
          </div>`
          )
          .join("")}
      </div>`;

    const recs = data.records || [];
    histEl.innerHTML = recs.length
      ? `<table>
          <thead><tr><th>Date</th><th>Class</th><th>Status</th></tr></thead>
          <tbody>
            ${recs
              .map(
                (r) => `
              <tr>
                <td>${formatDate(r.attendance_date)}</td>
                <td>${escapeHtml(r.class_name || "")}</td>
                <td><span class="badge ${r.status === "absent" ? "badge-danger" : "badge-success"}">${escapeHtml(r.status)}</span></td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>`
      : `<div class="empty-state">No attendance records yet.</div>`;
  } catch (err) {
    sumEl.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}
