import { api, requireRole } from "./api.js";
import { emptyState, formatINR, formatWhen, mountModal, statusPill, toast } from "./ui.js";
import { renderNavbar } from "./navbar.js";
import { devicePosition, mapAtUserOr, prepareMaps } from "./maps.js";

const user = requireRole("funder");
if (!user) throw new Error("redirect");
renderNavbar();

const locWarm = devicePosition();
const meta = await api("/api/auth/meta");
await prepareMaps(meta.maps_key);
locWarm.catch(() => null);

async function fundIdea(idea) {
  mountModal(`
    <h2 class="font-display text-2xl" style="margin:0 0 8px">${idea.title}</h2>
    <label>₹</label>
    <input id="amt" type="number" min="1000" step="1000" value="500000">
    <button class="btn btn-saffron btn-full" id="go" type="button">Fund</button>
  `);
  document.getElementById("go").onclick = async () => {
    try {
      await api("/api/funder/fund", {
        method: "POST",
        body: { idea_id: idea.id, amount: Number(document.getElementById("amt").value) },
      });
      location.reload();
    } catch (e) {
      toast(e.message);
    }
  };
}

async function showCompare(issueId) {
  try {
    const { comparison } = await api(`/api/funder/compare/${issueId}`);
    mountModal(`
      ${(comparison.points || [])
        .map((p) => `<div class="idea-card"><strong>${p.title || p.university || ""}</strong> · ${p.score}</div>`)
        .join("")}
    `);
  } catch (e) {
    toast(e.message);
  }
}

async function load() {
  const [{ problems }, hist] = await Promise.all([
    api("/api/funder/problems"),
    api("/api/funder/history"),
  ]);
  const posted = (problems || []).filter((p) => p.citizen_id);
  const ideaCount = posted.reduce((n, p) => n + (p.ideas || []).length, 0);
  document.getElementById("stat-problems").textContent = posted.length;
  document.getElementById("stat-ideas").textContent = ideaCount;
  document.getElementById("stat-funded").textContent = hist.history.length;
  const totalAmt = hist.history.reduce((n, r) => n + Number(r.amount || 0), 0);
  document.getElementById("stat-amount").textContent = formatINR(totalAmt);
  const ordered = [...posted].sort((a, b) => Number(Boolean(b.can_fund_any)) - Number(Boolean(a.can_fund_any)));
  const box = document.getElementById("problems");
  box.innerHTML = ordered.length
    ? ordered
        .map((p) => {
          const waiting = (p.ideas || []).filter(
            (idea) => idea.can_fund ?? (!p.funded_lock && idea.status === "awaiting_funding")
          );
          const canFund = p.can_fund_any ?? waiting.length > 0;
          return `
      <article class="issue-card accordion${canFund ? " open" : ""}" data-id="${p.id}">
        <div class="meta">${statusPill(p.status)}${p.funded_lock ? '<span class="pill bad">Funded</span>' : ""}</div>
        <h3>${p.title}</h3>
        <p class="muted">${formatWhen(p.created_at)}${p.address ? " · " + p.address : p.district ? " · " + p.district : ""}</p>
        ${
          p.funded_lock
            ? `<p class="muted">This problem is funded${p.funder_name ? " · " + p.funder_name : ""}${
                p.amount ? " · " + formatINR(p.amount) : ""
              }. Other problems can still be funded.</p>`
            : ""
        }
        ${waiting
          .map(
            (idea) => `
          <div class="idea-card">
            <div class="meta">${statusPill(idea.status)}</div>
            <h3>${idea.title}</h3>
            <p class="muted">${idea.university_name || ""}</p>
            <button class="btn btn-saffron fund btn-full" data-idea="${idea.id}" type="button">Fund</button>
          </div>`
          )
          .join("")}
        ${
          (p.ideas || []).length
            ? `<button class="btn btn-ghost toggle" type="button">Ideas (${p.ideas.length})</button>
               <button class="btn btn-white compare" data-id="${p.id}" type="button">Compare</button>`
            : ""
        }
        <div class="accordion-body">
          ${(p.ideas || [])
            .map(
              (idea) => `
            <div class="idea-card">
              <div class="meta">${statusPill(idea.status)}</div>
              <h3>${idea.title}</h3>
              <p class="muted">${idea.university_name || ""}</p>
              ${idea.blueprint_path ? `<a class="btn btn-ghost" target="_blank" href="${idea.blueprint_path}">File</a>` : ""}
              ${
                idea.can_fund ?? (!p.funded_lock && idea.status === "awaiting_funding")
                  ? `<button class="btn btn-saffron fund" data-idea="${idea.id}" type="button">Fund</button>`
                  : ""
              }
            </div>`
            )
            .join("")}
        </div>
      </article>`;
        })
        .join("")
    : emptyState("None");

  box.querySelectorAll(".toggle").forEach((btn) => {
    btn.onclick = () => btn.closest(".accordion").classList.toggle("open");
  });
  box.querySelectorAll(".compare").forEach((btn) => {
    btn.onclick = () => showCompare(btn.dataset.id);
  });
  box.querySelectorAll(".fund").forEach((btn) => {
    const idea = ordered.flatMap((p) => p.ideas || []).find((i) => String(i.id) === btn.dataset.idea);
    btn.onclick = () => fundIdea(idea);
  });

  const h = document.getElementById("history");
  h.innerHTML = hist.history.length
    ? hist.history
        .map(
          (row) => `
      <article class="idea-card">
        <div class="meta">${statusPill(row.project_status)}</div>
        <h3>${row.idea?.title || ""}</h3>
        <p class="amount">${formatINR(row.amount)} · ${formatWhen(row.created_at)}</p>
      </article>`
        )
        .join("")
    : emptyState("None");

  const ctx = document.getElementById("fund-chart");
  if (window._fundChart) window._fundChart.destroy();
  window._fundChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: hist.history.map((r) => formatWhen(r.created_at)),
      datasets: [{ label: "Funds", data: hist.history.map((r) => r.amount), backgroundColor: "#FF5A3D" }],
    },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });

  const markers = posted
    .filter((p) => p.latitude && p.longitude)
    .map((p) => ({ lat: p.latitude, lng: p.longitude, title: p.title }));
  await mapAtUserOr(document.getElementById("funder-map"), markers, 13);
}

load().catch((e) => toast(e.message));
