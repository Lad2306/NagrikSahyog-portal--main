import { api, requireRole } from "./api.js";
import { emptyState, formatWhen, statusPill, toast } from "./ui.js";
import { renderNavbar } from "./navbar.js";
import { prepareMaps, renderMap } from "./maps.js";

const user = requireRole("citizen");
if (!user) throw new Error("redirect");
renderNavbar();

const meta = await api("/api/auth/meta");
await prepareMaps(meta.maps_key);

async function load() {
  const { issues } = await api("/api/citizen/issues");
  const root = document.getElementById("tracker-list");
  if (!issues.length) {
    root.innerHTML = emptyState("No reports");
    return;
  }
  const cards = [];
  for (const issue of issues) {
    const t = await api(`/api/citizen/issues/${issue.id}/tracker`);
    cards.push(`
      <article class="issue-card">
        <div class="meta">${statusPill(issue.status)}</div>
        <h3>${issue.title}</h3>
        <p class="muted">${formatWhen(issue.created_at)}${issue.address ? " · " + issue.address : ""}</p>
        ${issue.latitude ? `<div id="map-${issue.id}" class="map-box" style="min-height:180px;margin:10px 0"></div>` : ""}
        <div class="timeline">
          ${(t.timeline || [])
            .map(
              (step) => `<div class="tl-item"><strong>${step.label}</strong><br><small>${formatWhen(step.at)}</small></div>`
            )
            .join("")}
        </div>
      </article>`);
  }
  root.innerHTML = cards.join("");
  issues.forEach((issue) => {
    if (!issue.latitude) return;
    renderMap(document.getElementById(`map-${issue.id}`), {
      center: [issue.latitude, issue.longitude],
      markers: [{ lat: issue.latitude, lng: issue.longitude, title: issue.title }],
      zoom: 16,
    });
  });
}

load().catch((e) => toast(e.message));
