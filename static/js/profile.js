import { api, requireRole, roleHome } from "./api.js";
import { formatWhen } from "./ui.js";
import { renderNavbar } from "./navbar.js";

const user = requireRole("citizen", "university", "funder", "government");
if (!user) throw new Error("redirect");
renderNavbar();

const data = await api("/api/auth/me");
const u = data.user;
document.getElementById("profile-card").innerHTML = `
  <div style="display:flex;gap:14px;align-items:center;margin:12px 0 20px">
    <div class="ns-avatar" style="width:64px;height:64px;background:${u.avatar_color}">${u.initials}</div>
    <div>
      <h1 class="font-display" style="margin:0">${u.username}</h1>
      <p class="muted" style="margin:4px 0 0">${u.role}${u.organization ? " · " + u.organization : ""}</p>
    </div>
  </div>
  <p><strong>Email</strong><br>${u.email || "—"}</p>
  <p><strong>Phone</strong><br>${u.phone || "—"}</p>
  <p><strong>District</strong><br>${u.district || "—"} ${u.state ? "· " + u.state : ""}</p>
  <p><strong>Created</strong><br>${formatWhen(u.created_at)}</p>
  <a class="btn btn-saffron" href="${roleHome(u.role)}">Home</a>
`;
