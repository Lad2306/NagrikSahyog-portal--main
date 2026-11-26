import { api, requireRole } from "./api.js";
import { emptyState, formatINR, formatWhen, statusPill, toast } from "./ui.js";
import { renderNavbar } from "./navbar.js";

const user = requireRole("university");
if (!user) throw new Error("redirect");
renderNavbar();
document.getElementById("uni-name").textContent = user.organization || user.username;

function card(idea, actions = "") {
  const issueTitle = idea.issue?.title ? `<p class="muted">${idea.issue.title}</p>` : "";
  return `
    <article class="idea-card">
      <div class="meta">${statusPill(idea.status)}</div>
      <h3>${idea.title}</h3>
      ${issueTitle}
      ${idea.amount ? `<p class="amount">${formatINR(idea.amount)}</p>` : ""}
      <p class="muted">${formatWhen(idea.created_at)}</p>
      ${actions}
    </article>`;
}

function fill(id, items, makeActions) {
  const el = document.getElementById(id);
  el.innerHTML = items.length
    ? items.map((i) => card(i, makeActions ? makeActions(i) : "")).join("")
    : emptyState("None");
}

async function load() {
  const data = await api("/api/university/status");
  document.getElementById("stat-waiting").textContent = data.awaiting.length;
  document.getElementById("stat-funded").textContent = data.funded.length;
  document.getElementById("stat-building").textContent = data.in_progress.length;
  document.getElementById("stat-done").textContent = data.completed.length;

  fill("awaiting", data.awaiting);
  fill("funded", data.funded, (i) =>
    `<button class="btn btn-white btn-full start" data-id="${i.id}" type="button">Start</button>`
  );
  fill("building", data.in_progress, (i) =>
    `<button class="btn btn-saffron btn-full done" data-id="${i.id}" type="button">Complete</button>`
  );
  fill("done", data.completed);
  fill("rejected", data.rejected);

  document.querySelectorAll(".start").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api(`/api/university/ideas/${btn.dataset.id}/progress`, { method: "POST" });
        load();
      } catch (e) {
        toast(e.message);
      }
    };
  });
  document.querySelectorAll(".done").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api(`/api/university/ideas/${btn.dataset.id}/complete`, { method: "POST" });
        load();
      } catch (e) {
        toast(e.message);
      }
    };
  });
}

load().catch((e) => toast(e.message));
