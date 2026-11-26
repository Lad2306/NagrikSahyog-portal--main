import { api, requireRole } from "./api.js";
import { closeModal, emptyState, formatINR, formatWhen, mountModal, statusPill, toast } from "./ui.js";
import { renderNavbar } from "./navbar.js";

const user = requireRole("university");
if (!user) throw new Error("redirect");
renderNavbar();
document.getElementById("uni-name").textContent = user.organization || user.username;

function ideaForm(issue) {
  mountModal(`
    <h2 class="font-display text-2xl" style="margin:0 0 6px">${issue.title}</h2>
    <label>Team</label>
    <input id="team">
    <label>Title</label>
    <input id="title" required>
    <label>Blueprint</label>
    <textarea id="desc"></textarea>
    <label>File</label>
    <input id="file" type="file" accept=".pdf,image/*">
    <button class="btn btn-saffron btn-full" id="send" type="button">Submit</button>
  `);
  document.getElementById("send").onclick = async () => {
    const fd = new FormData();
    fd.append("issue_id", issue.id);
    fd.append("team_name", document.getElementById("team").value.trim());
    fd.append("title", document.getElementById("title").value.trim());
    fd.append("description", document.getElementById("desc").value.trim());
    const file = document.getElementById("file").files[0];
    if (file) fd.append("blueprint", file);
    try {
      await api("/api/university/ideas", { method: "POST", body: fd });
      closeModal();
      load();
    } catch (e) {
      toast(e.message);
    }
  };
}

async function load() {
  const [{ issues }, hist] = await Promise.all([
    api("/api/university/issues"),
    api("/api/university/ideas"),
  ]);
  document.getElementById("stat-open").textContent = issues.length;
  document.getElementById("stat-ideas").textContent = hist.ideas.length;
  document.getElementById("stat-funded").textContent = hist.ideas.filter((i) =>
    ["funded", "in_progress", "completed"].includes(i.status)
  ).length;
  document.getElementById("stat-rejected").textContent = hist.ideas.filter((i) =>
    ["rejected", "rejected_quality", "rejected_duplicate"].includes(i.status)
  ).length;
  const statusRows = [
    ["Open", issues.length],
    ["Ideas", hist.ideas.length],
    ["Funded", hist.ideas.filter((i) => ["funded", "in_progress", "completed"].includes(i.status)).length],
    ["Rejected", hist.ideas.filter((i) => ["rejected", "rejected_quality", "rejected_duplicate"].includes(i.status)).length],
  ];
  document.getElementById("status-list").innerHTML = statusRows
    .map(([label, n]) => `<li><span>${label}</span><span class="${n ? "tone-good" : "tone-neutral"}">${n}</span></li>`)
    .join("");
  const open = document.getElementById("open-issues");
  open.innerHTML = issues.length
    ? issues
        .map(
          (issue) => `
      <article class="issue-card">
        <div class="meta">${statusPill(issue.status)}<span class="pill">${issue.category}</span>
          ${issue.already_submitted ? '<span class="pill gold">Done</span>' : ""}</div>
        <h3>${issue.title}</h3>
        <p class="muted">${formatWhen(issue.created_at)}${issue.address ? " · " + issue.address : issue.district ? " · " + issue.district : ""}</p>
        ${
          issue.already_submitted
            ? ""
            : `<button class="btn btn-saffron btn-full apply" data-id="${issue.id}" type="button">Submit</button>`
        }
      </article>`
        )
        .join("")
    : emptyState("None");
  open.querySelectorAll(".apply").forEach((btn) => {
    btn.onclick = () => ideaForm(issues.find((i) => String(i.id) === btn.dataset.id));
  });

  const histBox = document.getElementById("history");
  histBox.innerHTML = hist.ideas.length
    ? hist.ideas
        .map(
          (idea) => `
      <article class="idea-card">
        <div class="meta">${statusPill(idea.status)}</div>
        <h3>${idea.title}</h3>
        ${idea.amount ? `<p class="amount">${formatINR(idea.amount)}</p>` : ""}
        <p class="muted">${formatWhen(idea.created_at)}</p>
        ${idea.blueprint_path ? `<a class="btn btn-ghost" href="${idea.blueprint_path}" target="_blank">File</a>` : ""}
      </article>`
        )
        .join("")
    : emptyState("None");
}

load().catch((e) => toast(e.message));
