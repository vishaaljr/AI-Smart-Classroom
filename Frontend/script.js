const API_BASE = "http://127.0.0.1:8000";

function switchTab(tab) {
  document.getElementById("status-msg").classList.add("hidden");

  if (tab === "login") {
    document.getElementById("login-form").classList.remove("hidden");
    document.getElementById("register-form").classList.add("hidden");
    document.getElementById("tab-login").classList.add("active");
    document.getElementById("tab-register").classList.remove("active");
  } else {
    document.getElementById("login-form").classList.add("hidden");
    document.getElementById("register-form").classList.remove("hidden");
    document.getElementById("tab-login").classList.remove("active");
    document.getElementById("tab-register").classList.add("active");
  }
}

function updateRoleFields() {
  const role = document.getElementById("reg-role").value;
  document.getElementById("student-fields").classList.toggle("hidden", role !== "student");
  document.getElementById("parent-fields").classList.toggle("hidden", role !== "parent");
  document.getElementById("teacher-fields").classList.toggle("hidden", role !== "teacher");
}

function showMessage(text, isError = false) {
  const msgEl = document.getElementById("status-msg");
  msgEl.textContent = text;
  msgEl.className = `message ${isError ? "error" : "success"}`;
  msgEl.classList.remove("hidden");
}

async function handleRegister(e) {
  e.preventDefault();
  const role = document.getElementById("reg-role").value;

  const payload = {
    full_name: document.getElementById("reg-name").value,
    email: document.getElementById("reg-email").value,
    phone: document.getElementById("reg-phone").value,
    password: document.getElementById("reg-password").value,
    role: role,
    roll_number: document.getElementById("reg-roll").value || null,
    occupation: document.getElementById("reg-occupation").value || null,
    employee_id: document.getElementById("reg-emp-id").value || null,
    department: document.getElementById("reg-dept").value || null,
  };

  try {
    const res = await fetch(`${API_BASE}/auth/api/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Registration failed");

    showMessage(`Registered as ${role}! Switching to login...`);
    setTimeout(() => switchTab("login"), 1500);
  } catch (err) {
    showMessage(err.message, true);
  }
}

async function handleLogin(e) {
  e.preventDefault();

  const payload = {
    email: document.getElementById("login-email").value,
    password: document.getElementById("login-password").value,
  };

  try {
    const res = await fetch(`${API_BASE}/auth/api/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Login failed");

    // Store token & role info in localStorage
    localStorage.setItem("access_token", data.access_token);
    localStorage.setItem("user_role", data.user.role);
    localStorage.setItem("profile", JSON.stringify(data.profile));

    showMessage(`Welcome ${data.user.full_name} (${data.user.role})!`);

    // Redirect based on role (uncomment when dashboard pages exist)
    // window.location.href = `/${data.user.role}-dashboard.html`;
  } catch (err) {
    showMessage(err.message, true);
  }
}
