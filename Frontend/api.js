const API_BASE = "http://127.0.0.1:8000";

function getToken() {
  return localStorage.getItem("access_token");
}

function clearSession() {
  localStorage.removeItem("access_token");
  localStorage.removeItem("user_role");
  localStorage.removeItem("user");
  localStorage.removeItem("profile");
}

function logout() {
  clearSession();
  window.location.href = "index.html";
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function formatDateTime(isoStr) {
  if (!isoStr) return "—";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return isoStr;
  return d.toLocaleString();
}

function formatDate(dateStr) {
  if (!dateStr) return "—";
  return String(dateStr).slice(0, 10);
}

async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (res.status === 401) {
    clearSession();
    if (!window.location.pathname.endsWith("index.html") && window.location.pathname !== "/") {
      window.location.href = "index.html";
    }
    throw new Error("Session expired. Please sign in again.");
  }

  if (res.status === 204) {
    return null;
  }

  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const detail = typeof data === "object" && data !== null ? data.detail || JSON.stringify(data) : data;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return data;
}

async function requireAuth(expectedRole) {
  const token = getToken();
  if (!token) {
    window.location.href = "index.html";
    return null;
  }

  try {
    const me = await apiFetch("/auth/api/me");
    const actualRole = me?.user?.role;
    localStorage.setItem("user_role", actualRole || "");
    localStorage.setItem("user", JSON.stringify(me.user || {}));
    localStorage.setItem("profile", JSON.stringify(me.profile || {}));

    if (expectedRole && actualRole !== expectedRole) {
      window.location.href = `${actualRole}-dashboard.html`;
      return null;
    }
    return me;
  } catch (err) {
    clearSession();
    window.location.href = "index.html";
    return null;
  }
}

async function uploadToS3Presigned(uploadUrl, fileOrBlob, contentType) {
  const res = await fetch(uploadUrl, {
    method: "PUT",
    headers: { "Content-Type": contentType },
    body: fileOrBlob,
  });
  if (!res.ok) {
    throw new Error(`S3 upload failed (${res.status}). Check bucket CORS/credentials.`);
  }
}

async function downloadS3File(s3Key) {
  const data = await apiFetch(`/api/storage/download-url?s3_key=${encodeURIComponent(s3Key)}`);
  if (data?.download_url) {
    window.open(data.download_url, "_blank", "noopener");
  }
}

function showToast(elementId, message, isError = false) {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.textContent = message;
  el.className = `message ${isError ? "error" : "success"}`;
  el.classList.remove("hidden");
  setTimeout(() => {
    el.classList.add("hidden");
  }, 5000);
}

async function renderNotificationCenter(containerId, badgeId) {
  const container = document.getElementById(containerId);
  const badge = document.getElementById(badgeId);
  if (!container) return;
  try {
    const data = await apiFetch("/api/notifications");
    if (badge) {
      badge.textContent = data.unread_count || 0;
      badge.classList.toggle("hidden", !data.unread_count);
    }
    const items = data.notifications || [];
    if (!items.length) {
      container.innerHTML = `<div class="empty-state">No notifications yet.</div>`;
      return;
    }
    container.innerHTML = items
      .map(
        (n) => `
      <div class="notif-item ${n.is_read ? "read" : "unread"}">
        <div class="notif-header">
          <strong>${escapeHtml(n.title)}</strong>
          <span class="muted">${formatDateTime(n.created_at)}</span>
        </div>
        <p>${escapeHtml(n.message)}</p>
        ${
          n.is_read
            ? `<span class="badge badge-muted">Read</span>`
            : `<button class="btn-sm btn-secondary" onclick="markNotifRead('${n.notification_id}', '${containerId}', '${badgeId}')">Mark Read</button>`
        }
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="message error">${escapeHtml(err.message)}</div>`;
  }
}

async function markNotifRead(id, containerId, badgeId) {
  await apiFetch(`/api/notifications/${id}/read`, { method: "PATCH" });
  await renderNotificationCenter(containerId, badgeId);
}

async function markAllNotifsRead(containerId, badgeId) {
  await apiFetch("/api/notifications/mark-all-read", { method: "POST" });
  await renderNotificationCenter(containerId, badgeId);
}
