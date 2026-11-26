import { api } from "./api.js";

export const STATUS_LABEL = {
  open: "Open",
  ideas_submitted: "Ideas",
  funded: "Funded",
  in_progress: "Active",
  completed: "Done",
  rejected_duplicate: "Duplicate",
  rejected_quality: "Rejected",
  awaiting_funding: "Waiting",
  rejected: "Rejected",
  verified: "Verified",
  pending_ai: "Pending",
};

export const STATUS_PILL = {
  open: "navy",
  ideas_submitted: "gold",
  funded: "good",
  in_progress: "warn",
  completed: "good",
  rejected_duplicate: "bad",
  rejected_quality: "bad",
  awaiting_funding: "gold",
  rejected: "bad",
};

export function statusPill(status) {
  const cls = STATUS_PILL[status] || "";
  return `<span class="pill ${cls}">${STATUS_LABEL[status] || status}</span>`;
}

export function formatINR(n) {
  const num = Number(n || 0);
  return `₹${num.toLocaleString("en-IN")}`;
}

export function formatWhen(iso) {
  if (!iso) return "";
  let raw = String(iso).trim();
  if (!/[zZ]|[+-]\d{2}:?\d{2}$/.test(raw)) raw += "Z";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: true,
  });
}

export function toast(message, ms = 3200) {
  let stack = document.getElementById("ns-toasts");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "ns-toasts";
    stack.className = "toast-stack";
    document.body.appendChild(stack);
  }
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.remove();
    if (!stack.childElementCount) stack.remove();
  }, ms);
}

export function mountModal(innerHTML, opts = {}) {
  closeModal();
  document.body.classList.add("modal-open");
  const wrap = document.createElement("div");
  wrap.className = `modal-backdrop${opts.center === false ? "" : " center"}`;
  wrap.id = "ns-modal";
  wrap.innerHTML = `<div class="modal wizard">${innerHTML}</div>`;
  if (opts.dismissible !== false) {
    wrap.addEventListener("click", (e) => {
      if (e.target === wrap) closeModal();
    });
  }
  document.body.appendChild(wrap);
  return wrap;
}

export function closeModal() {
  document.getElementById("ns-modal")?.remove();
  document.body.classList.remove("modal-open");
}

export function showPopup(_title, _body, _kind = "info") {}

let polling = false;
export function startNotificationPoll() {
  if (polling) return;
  polling = true;
  const tick = async () => {
    try {
      const data = await api("/api/notifications?unread=1");
      for (const note of data.notifications || []) {
        toast(`${note.title}${note.body ? " · " + note.body : ""}`, 7000);
        await api(`/api/notifications/${note.id}/read`, { method: "POST" });
      }
    } catch {
      /* guest pages */
    }
  };
  tick();
  setInterval(tick, 12000);
}

export function emptyState(text = "None") {
  return `<div class="empty-inline"><p>${text}</p></div>`;
}
