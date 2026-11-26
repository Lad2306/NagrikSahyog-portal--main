import { api, requireRole } from "./api.js";
import { emptyState, formatINR, formatWhen, STATUS_LABEL, statusPill, toast } from "./ui.js";
import { renderNavbar } from "./navbar.js";
import { devicePosition, mapAtUserOr, prepareMaps } from "./maps.js";

const user = requireRole("government");
if (!user) throw new Error("redirect");
renderNavbar();

const locWarm = devicePosition();
const meta = await api("/api/auth/meta");
await prepareMaps(meta.maps_key);
locWarm.catch(() => null);

function phaseRail(phases = []) {
  if (!phases.length) return "";
  return `<ol class="phase-rail">${phases
    .map((p) => `<li class="${p.state}">${p.label}</li>`)
    .join("")}</ol>`;
}

function renderActivity(noteRows) {
  const activity = document.getElementById("activity");
  if (!activity) return;
  activity.innerHTML = noteRows.length
    ? noteRows
        .map(
          (note) => `
      <article class="idea-card">
        <h3>${note.title}</h3>
        <p>${note.body || ""}</p>
        <p class="muted">${formatWhen(note.created_at)}</p>
      </article>`
        )
        .join("")
    : emptyState("None");
}
async function load() {
  const [feed, stats, notes] = await Promise.all([
    api("/api/government/feed"),
    api("/api/government/stats"),
    api("/api/notifications"),
  ]);
  const districtEl = document.getElementById("district-title");
  districtEl.textContent = feed.district || "";
  districtEl.hidden = !feed.district;
  document.getElementById("stat-total").textContent = stats.total_issues || 0;
  const openCount = (stats.counts || {}).open || 0;
  const ideasCount = (stats.counts || {}).ideas_submitted || 0;
  document.getElementById("stat-open").textContent = openCount + ideasCount;
  document.getElementById("stat-funded").textContent = (stats.counts || {}).funded || 0;
  document.getElementById("stat-amount").textContent = formatINR(stats.funded_amount || 0);

  const keys = Object.keys(stats.counts || {});
  const labels = keys.length ? keys.map((k) => STATUS_LABEL[k] || k) : ["None"];
  const values = keys.length ? Object.values(stats.counts || {}) : [1];
  const ctx = document.getElementById("gov-chart");
  if (window._gChart) window._gChart.destroy();
  window._gChart = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels,
      datasets: [{ data: values, backgroundColor: ["#FF5A3D", "#1F2A37", "#E07A2F", "#2F9E6E", "#5B6775"] }],
    },
    options: { maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } },
  });

  const markers = (feed.issues || [])
    .filter((i) => i.latitude && i.longitude)
    .map((i) => ({ lat: i.latitude, lng: i.longitude, title: i.title }));
  await mapAtUserOr(document.getElementById("gov-map"), markers, 12);

  renderActivity(notes.notifications || []);

  const feedBox = document.getElementById("feed");
  feedBox.innerHTML = feed.issues.length
    ? feed.issues
        .map((issue) => {
          const unis = issue.universities || [];
          const ideaLine = issue.idea_count
            ? `Ideas: ${issue.idea_count} · Universities: ${issue.university_count || unis.length}${
                unis.length ? " · " + unis.join(", ") : ""
              }`
            : "Ideas: 0";
          const fundLine = issue.funder_name
            ? `Funds: ${formatINR(issue.amount)} · ${issue.funder_name}${issue.funded_idea ? " · " + issue.funded_idea : ""}`
            : "Funds: —";
          return `
      <article class="issue-card">
        <div class="meta">${statusPill(issue.status)}${issue.category ? `<span class="pill">${issue.category}</span>` : ""}</div>
        <h3>${issue.title}</h3>
        <p class="muted">${formatWhen(issue.created_at)}${issue.address ? " · " + issue.address : issue.district ? " · " + issue.district : ""}</p>
        <p>${ideaLine}</p>
        <p class="amount">${fundLine}</p>
        ${phaseRail(issue.phases)}
        ${(issue.ideas || [])
          .map(
            (idea) => `
          <div class="idea-card">
            <div class="meta">${statusPill(idea.status)}</div>
            <h3>${idea.title}</h3>
            <p class="muted">${idea.university_name || ""}</p>
          </div>`
          )
          .join("")}
        <div class="timeline">
          ${(issue.timeline || [])
            .map((s) => `<div class="tl-item"><strong>${s.label}</strong><br><small>${formatWhen(s.at)}</small></div>`)
            .join("")}
        </div>
      </article>`;
        })
        .join("")
    : emptyState("No reports");
}

load().catch((e) => toast(e.message));
setInterval(() => {
  api("/api/notifications")
    .then((notes) => renderActivity(notes.notifications || []))
    .catch(() => null);
}, 12000);
