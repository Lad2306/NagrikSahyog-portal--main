import { api, getUser, roleHome, saveSession } from "./api.js";

const user = getUser();
if (user) location.replace(roleHome(user.role));

function armField(el) {
  if (!el) return;
  el.value = "";
  el.setAttribute("readonly", "readonly");
  const unlock = () => el.removeAttribute("readonly");
  el.addEventListener("focus", unlock);
  el.addEventListener("click", unlock);
}

function clearFields() {
  const userEl = document.getElementById("ns-user");
  const passEl = document.getElementById("ns-pass");
  if (userEl && document.activeElement !== userEl) userEl.value = "";
  if (passEl && document.activeElement !== passEl) passEl.value = "";
}

armField(document.getElementById("ns-user"));
armField(document.getElementById("ns-pass"));
clearFields();
window.addEventListener("pageshow", () => {
  armField(document.getElementById("ns-user"));
  armField(document.getElementById("ns-pass"));
  clearFields();
});
setTimeout(clearFields, 50);
setTimeout(clearFields, 250);

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = document.getElementById("login-error");
  err.textContent = "";
  try {
    const data = await api("/api/auth/login", {
      method: "POST",
      body: {
        username: document.getElementById("ns-user").value.trim(),
        password: document.getElementById("ns-pass").value,
      },
    });
    saveSession(data.token, data.user);
    location.href = roleHome(data.user.role);
  } catch (ex) {
    err.textContent = ex.message;
  }
});
