let currentParent = null;
let linkedChildren = [];

(async function initParentPortal() {
  currentParent = await requireAuth("parent");
  if (!currentParent) return;

  document.getElementById("parent-name").textContent = currentParent.user.full_name;
  await Promise.all([
    loadChildren(),
    renderNotificationCenter("parent-notifs", "notif-badge"),
  ]);
})();

function switchParentTab(tabName) {
  document.querySelectorAll(".tab-panel").forEach((el) => el.classList.add("hidden"));
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.getElementById(`tab-${tabName}`).classList.remove("hidden");
  if (tabName === "notifications") {
    renderNotificationCenter("parent-notifs", "notif-badge");
  }
}

function toggleLinkChildForm() {
  document.getElementById("link-child-form").classList.toggle("hidden");
}

async function linkChild(e) {
  e.preventDefault();
  try {
    await apiFetch("/api/parents/link-child", {
      method: "POST",
      body: JSON.stringify({
        student_roll_number: document.getElementById("link-roll").value,
        student_email: document.getElementById("link-email").value,
        relationship: document.getElementById("link-rel").value || "Parent",
      }),
    });
    e.target.reset();
    document.getElementById("link-rel").value = "Parent";
    document.getElementById("link-child-form").classList.add("hidden");
    showToast("global-toast", "Child linked successfully!");
    await loadChildren();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadChildren() {
  const select = document.getElementById("child-select");
  try {
    linkedChildren = await apiFetch("/api/parents/children");
    if (!linkedChildren.length) {
      select.innerHTML = `<option value="">No linked children yet</option>`;
      document.getElementById("parent-stats-grid").innerHTML = "";
      document.getElementById("parent-overdue-highlight").innerHTML =
        `<div class="empty-state">Click "+ Link Child" above to associate your child's student account.</div>`;
      return;
    }

    select.innerHTML = linkedChildren
      .map(
        (c) =>
          `<option value="${c.student_id}">${escapeHtml(c.full_name)} (${escapeHtml(c.roll_number)})</option>`
      )
      .join("");
    await loadChildDashboard();
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}

async function loadChildDashboard() {
  const studentId = document.getElementById("child-select").value;
  if (!studentId) return;

  try {
    const d = await apiFetch(`/api/parents/children/${studentId}/dashboard`);
    const perf = d.academic_performance || {};
    const counts = d.assignments?.counts || {};

    document.getElementById("parent-stats-grid").innerHTML = `
      <div class="stat-card">
        <div class="stat-label">Attendance</div>
        <div class="stat-value">${perf.attendance_percentage ?? 0}%</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Avg Quiz Score</div>
        <div class="stat-value success-text">${perf.average_quiz_score !== null ? perf.average_quiz_score + "%" : "—"}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Completed / Pending</div>
        <div class="stat-value">${counts.completed || 0} / ${counts.pending || 0}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Overdue Assignments</div>
        <div class="stat-value ${counts.overdue ? "danger" : ""}">${counts.overdue || 0}</div>
      </div>`;

    const overdue = d.assignments?.overdue || [];
    document.getElementById("parent-overdue-highlight").innerHTML = overdue.length
      ? overdue
          .map(
            (a) => `
          <div class="item-card" style="border-left:3px solid #ef4444;">
            <strong>${escapeHtml(a.title)}</strong>
            <div class="muted">${escapeHtml(a.class_name || "")} • Deadline passed: ${formatDateTime(a.due_date)}</div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">No overdue assignments!</div>`;

    const classes = d.enrolled_classes || [];
    document.getElementById("parent-classes-list").innerHTML = classes.length
      ? classes
          .map(
            (c) => `
          <div class="item-card">
            <strong>${escapeHtml(c.class_name)}</strong>
            <div class="muted">Section ${escapeHtml(c.section)} • ${escapeHtml(c.academic_year)}</div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">Child is not enrolled in any classes yet.</div>`;

    // Assignments tab
    const pendOver = [...overdue, ...(d.assignments?.pending || [])];
    document.getElementById("parent-pending-overdue").innerHTML = pendOver.length
      ? pendOver
          .map(
            (a) => `
          <div class="item-card">
            <div class="item-top">
              <div>
                <strong>${escapeHtml(a.title)}</strong>
                <div class="muted">${escapeHtml(a.class_name || "")} • Due: ${formatDateTime(a.due_date)}</div>
              </div>
              <span class="badge ${a.is_overdue ? "badge-danger" : "badge-warning"}">${a.is_overdue ? "Overdue" : "Pending"}</span>
            </div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">No pending or overdue assignments.</div>`;

    const completed = d.assignments?.completed || [];
    document.getElementById("parent-completed-asgns").innerHTML = completed.length
      ? completed
          .map(
            (a) => `
          <div class="item-card">
            <div class="item-top">
              <div>
                <strong>${escapeHtml(a.title)}</strong>
                <div class="muted">Submitted: ${formatDateTime(a.submission?.submitted_at)}</div>
              </div>
              <span class="badge badge-success">${escapeHtml(a.effective_status)}</span>
            </div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">No completed assignments yet.</div>`;

    // Attendance tab
    const att = d.attendance || {};
    const recs = att.records || [];
    document.getElementById("parent-attendance-panel").innerHTML = recs.length
      ? `<div class="muted" style="margin-bottom:0.75rem;">Overall: <strong>${att.overall_percentage}%</strong> (Present: ${att.present}, Absent: ${att.absent}, Late: ${att.late})</div>
         <table>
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

    // Quizzes tab
    const attempts = d.quizzes?.attempts || [];
    document.getElementById("parent-quizzes-panel").innerHTML = attempts.length
      ? `<div class="muted" style="margin-bottom:0.75rem;">Average Score: <strong>${d.quizzes.average_score}%</strong> (${attempts.length} quizzes)</div>
         <table>
           <thead><tr><th>Quiz</th><th>Lecture</th><th>Class</th><th>Score</th><th>Date</th></tr></thead>
           <tbody>
             ${attempts
               .map(
                 (q) => `
               <tr>
                 <td>${escapeHtml(q.quiz_title)}</td>
                 <td>${escapeHtml(q.lecture_title)}</td>
                 <td>${escapeHtml(q.class_name)}</td>
                 <td><strong>${q.score}%</strong></td>
                 <td>${formatDateTime(q.attempted_at)}</td>
               </tr>`
               )
               .join("")}
           </tbody>
         </table>`
      : `<div class="empty-state">No quiz attempts yet.</div>`;

    // IVR Call Log
    const ivr = d.ivr_alerts || [];
    document.getElementById("parent-ivr-log").innerHTML = ivr.length
      ? ivr
          .map(
            (call) => `
          <div class="item-card">
            <div class="item-top">
              <div>
                <strong>Overdue Alert: ${escapeHtml((call.assignments || {}).title || "Assignment")}</strong>
                <div class="muted">Phone: ${escapeHtml(call.phone_number)} • ${formatDateTime(call.call_time)}</div>
              </div>
              <span class="badge badge-info">${escapeHtml(call.call_status)}</span>
            </div>
          </div>`
          )
          .join("")
      : `<div class="empty-state">No IVR alerts triggered for this child.</div>`;
  } catch (err) {
    showToast("global-toast", err.message, true);
  }
}
