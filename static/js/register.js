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
  document.querySelectorAll("#register-form input.field").forEach((el) => {
    if (document.activeElement !== el) el.value = "";
  });
  const roleEl = document.getElementById("role");
  if (roleEl && document.activeElement !== roleEl) roleEl.selectedIndex = 0;
}

["username", "password", "contact", "organization"].forEach((id) => armField(document.getElementById(id)));
clearFields();
window.addEventListener("pageshow", clearFields);
setTimeout(clearFields, 50);
setTimeout(clearFields, 250);

const role = document.getElementById("role");
const orgWrap = document.getElementById("org-wrap");
const districtWrap = document.getElementById("district-wrap");
const district = document.getElementById("district");
const orgLabel = document.getElementById("org-label");

const meta = await api("/api/auth/meta");
district.innerHTML =
  `<option value=""></option>` +
  [...(meta.districts || [])]
    .sort((a, b) => a.state.localeCompare(b.state) || a.district.localeCompare(b.district))
    .map((d) => `<option value="${d.district}">${d.district} · ${d.state}</option>`)
    .join("");

role.addEventListener("change", () => {
  orgWrap.classList.toggle("hidden", !["university", "funder"].includes(role.value));
  districtWrap.classList.toggle("hidden", role.value !== "government");
  orgLabel.textContent = role.value === "university" ? "University name" : "CSR / funder name";
  district.required = role.value === "government";
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = document.getElementById("register-error");
  err.textContent = "";
  const contact = document.getElementById("contact").value.trim();
  const email = contact.includes("@") ? contact : "";
  const phone = contact.includes("@") ? "" : contact;
  try {
    const data = await api("/api/auth/register", {
      method: "POST",
      body: {
        username: document.getElementById("username").value.trim(),
        password: document.getElementById("password").value,
        email,
        phone,
        role: role.value,
        organization: document.getElementById("organization").value.trim(),
        district: district.value,
      },
    });
    saveSession(data.token, data.user);
    location.href = roleHome(data.user.role);
  } catch (ex) {
    err.textContent = ex.message;
  }
});
