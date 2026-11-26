import { getUser, logout, roleHome } from "./api.js";
import { formatWhen, startNotificationPoll } from "./ui.js";

function drawerHtml(user) {
  return `
    <div class="drawer-backdrop" id="ns-drawer">
      <aside class="drawer">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <strong>${user.username}</strong>
          <button class="btn btn-ghost" id="close-drawer" type="button">Close</button>
        </div>
        <div style="display:flex;gap:12px;align-items:center;margin:18px 0">
          <div class="ns-avatar" style="background:${user.avatar_color}">${user.initials}</div>
          <div class="muted">${user.role}${user.organization ? " · " + user.organization : ""}</div>
        </div>
        <p><strong>Email</strong><br>${user.email || "—"}</p>
        <p><strong>Phone</strong><br>${user.phone || "—"}</p>
        <p><strong>District</strong><br>${user.district || "—"} ${user.state ? "· " + user.state : ""}</p>
        <p><strong>Created</strong><br>${formatWhen(user.created_at)}</p>
        <a class="btn btn-white btn-full" href="/profile">Profile</a>
      </aside>
    </div>`;
}

export function renderNavbar() {
  const user = getUser();
  if (!user) return;
  const root = document.getElementById("navbar-root");
  if (!root) return;
  root.innerHTML = `
    <header class="ns-nav">
      <a class="ns-brand" href="${roleHome(user.role)}">
        <img src="/static/img/logo.svg" alt="NagrikSahyog">
      </a>
      <div class="ns-nav-actions">
        <button class="ns-logout" id="logout-btn" type="button">Logout</button>
        <button class="ns-avatar" id="avatar-btn" type="button" style="background:${user.avatar_color}" title="Account">${user.initials}</button>
      </div>
    </header>`;
  root.querySelector("#logout-btn").onclick = logout;
  root.querySelector("#avatar-btn").onclick = () => {
    document.getElementById("ns-drawer")?.remove();
    document.body.insertAdjacentHTML("beforeend", drawerHtml(user));
    const drawer = document.getElementById("ns-drawer");
    drawer.querySelector("#close-drawer").onclick = () => drawer.remove();
    drawer.addEventListener("click", (e) => {
      if (e.target === drawer) drawer.remove();
    });
  };
  startNotificationPoll();
}
