import { api, requireRole } from "./api.js";
import { closeModal, emptyState, formatWhen, mountModal, statusPill, toast } from "./ui.js";
import { renderNavbar } from "./navbar.js";
import { devicePosition, mapAtUserOr, prepareMaps, reverseGeocode } from "./maps.js";

const user = requireRole("citizen");
if (!user) throw new Error("redirect");
renderNavbar();

const locWarm = devicePosition();
const meta = await api("/api/auth/meta");
await prepareMaps(meta.maps_key);
locWarm.catch(() => null);

const VIDEO_MAX_MS = 120000;

const state = {
  stream: null,
  photoBlob: null,
  videoBlob: null,
  audioBlob: null,
  audioNote: "",
  lat: null,
  lng: null,
  address: "",
  district: "",
  region: "",
  title: "",
  description: "",
  map: null,
  recorder: null,
  recTimer: null,
  recStarted: 0,
};

function stopRecorder() {
  if (state.recTimer) {
    clearInterval(state.recTimer);
    state.recTimer = null;
  }
  if (state.recorder && state.recorder.state !== "inactive") {
    state.recorder.stop();
  }
  state.recorder = null;
}

function stopStream() {
  stopRecorder();
  state.stream?.getTracks().forEach((t) => t.stop());
  state.stream = null;
}

async function pinGps() {
  const here = await devicePosition();
  if (!here) return null;
  state.lat = here.lat;
  state.lng = here.lng;
  const geo = await reverseGeocode(here.lat, here.lng);
  state.address = geo.address || "";
  const raw = (geo.district || "").toLowerCase().replace(/\s+district$/, "").trim();
  const aliases = meta.district_aliases || {};
  const aliased = aliases[raw];
  const match = (meta.districts || []).find((d) => {
    const v = d.district.toLowerCase();
    if (aliased && d.district === aliased) return true;
    return raw && (v === raw || raw.includes(v) || v.includes(raw));
  });
  state.district = match?.district || aliased || geo.district || "";
  state.region = match?.state || geo.state || "";
  return geo;
}

function resetReport() {
  stopStream();
  state.photoBlob = state.videoBlob = state.audioBlob = null;
  state.audioNote = "";
  state.lat = state.lng = null;
  state.address = state.district = state.region = "";
  state.title = "";
  state.description = "";
}

function showPermissionStep() {
  resetReport();
  mountModal(
    `
    <h2 class="font-display text-2xl" style="margin:0 0 8px">Access</h2>
    <ul class="perm-list">
      <li>Camera</li>
      <li>Microphone</li>
      <li>GPS</li>
    </ul>
    <button class="btn btn-saffron btn-full" id="allow-all" type="button">Allow</button>
    <button class="btn btn-ghost btn-full" id="perm-close" type="button" style="margin-top:8px">Close</button>
    `,
    { center: true, dismissible: false }
  );
  document.getElementById("perm-close").onclick = () => {
    stopStream();
    closeModal();
  };
  document.getElementById("allow-all").onclick = async () => {
    const btn = document.getElementById("allow-all");
    btn.disabled = true;
    try {
      stopStream();
      state.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: true,
      });
    } catch {
      btn.disabled = false;
      toast("Camera / microphone");
      return;
    }
    const gpsWait = pinGps().catch(() => null);
    closeModal();
    showCaptureStep();
    await gpsWait;
  };
}

function attachPreview(videoEl) {
  if (!videoEl || !state.stream) return;
  videoEl.srcObject = state.stream;
  videoEl.muted = true;
  videoEl.playsInline = true;
  videoEl.setAttribute("playsinline", "");
  videoEl.play().catch(() => {});
}

function formatMs(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function showCaptureStep() {
  mountModal(
    `
    <h2 class="font-display text-2xl" style="margin:0 0 8px">Camera</h2>
    <div class="capture-box">
      <video id="cam" autoplay playsinline muted></video>
      <img id="shot" class="hidden" alt="">
    </div>
    <p class="rec-timer" id="rec-timer">00:00 / 02:00</p>
    <div class="btn-row" style="margin:10px 0">
      <button class="btn btn-ghost" id="take-photo" type="button">Photo</button>
      <button class="btn btn-ghost" id="rec-video" type="button">Video</button>
    </div>
    <button class="btn btn-saffron btn-full" id="capture-next" type="button" disabled>Continue</button>
    `,
    { center: true, dismissible: false }
  );

  const videoEl = document.getElementById("cam");
  const shot = document.getElementById("shot");
  const next = document.getElementById("capture-next");
  const recBtn = document.getElementById("rec-video");
  const timerEl = document.getElementById("rec-timer");
  attachPreview(videoEl);

  function markReady() {
    next.disabled = !(state.photoBlob || state.videoBlob);
  }

  document.getElementById("take-photo").onclick = () => {
    if (!state.stream) return;
    stopRecorder();
    state.videoBlob = null;
    const canvas = document.createElement("canvas");
    canvas.width = videoEl.videoWidth || 1280;
    canvas.height = videoEl.videoHeight || 720;
    canvas.getContext("2d").drawImage(videoEl, 0, 0);
    canvas.toBlob(
      (blob) => {
        state.photoBlob = blob;
        shot.src = URL.createObjectURL(blob);
        shot.classList.remove("hidden");
        videoEl.classList.add("hidden");
        recBtn.textContent = "Video";
        timerEl.textContent = "00:00 / 02:00";
        markReady();
      },
      "image/jpeg",
      0.86
    );
  };

  recBtn.onclick = async () => {
    if (!state.stream) return;
    if (state.recorder && state.recorder.state === "recording") {
      stopRecorder();
      recBtn.textContent = "Video";
      return;
    }
    state.photoBlob = null;
    shot.classList.add("hidden");
    videoEl.classList.remove("hidden");
    attachPreview(videoEl);
    const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
      ? "video/webm;codecs=vp8,opus"
      : "video/webm";
    const rec = new MediaRecorder(state.stream, { mimeType: mime });
    const chunks = [];
    rec.ondataavailable = (e) => {
      if (e.data?.size) chunks.push(e.data);
    };
    rec.onstop = () => {
      if (state.recTimer) {
        clearInterval(state.recTimer);
        state.recTimer = null;
      }
      state.videoBlob = new Blob(chunks, { type: rec.mimeType || "video/webm" });
      recBtn.textContent = "Video";
      markReady();
    };
    state.recorder = rec;
    state.recStarted = Date.now();
    rec.start();
    recBtn.textContent = "Stop";
    timerEl.textContent = "00:00 / 02:00";
    state.recTimer = setInterval(() => {
      const elapsed = Date.now() - state.recStarted;
      timerEl.textContent = `${formatMs(elapsed)} / 02:00`;
      if (elapsed >= VIDEO_MAX_MS) stopRecorder();
    }, 250);
  };

  next.onclick = () => {
    if (!state.photoBlob && !state.videoBlob) return;
    stopRecorder();
    stopStream();
    showTitleStep();
  };
}

function showTitleStep() {
  mountModal(
    `
    <h2 class="font-display text-2xl" style="margin:0 0 8px">Title</h2>
    <label for="issue-title">Title</label>
    <input id="issue-title">
    <button class="btn btn-saffron btn-full" id="title-next" type="button">Continue</button>
    `,
    { center: true, dismissible: false }
  );
  const input = document.getElementById("issue-title");
  input.value = state.title;
  input.focus();
  document.getElementById("title-next").onclick = () => {
    state.title = input.value.trim();
    if (!state.title) {
      input.focus();
      return;
    }
    showDescriptionStep();
  };
}

function showDescriptionStep() {
  mountModal(
    `
    <h2 class="font-display text-2xl" style="margin:0 0 8px">Description</h2>
    <label for="issue-desc">Description</label>
    <textarea id="issue-desc"></textarea>
    <div class="btn-row" style="margin:10px 0">
      <button class="btn btn-ghost" id="rec-audio" type="button">Audio</button>
    </div>
    <p class="muted" id="audio-flag"></p>
    <button class="btn btn-saffron btn-full" id="submit-issue" type="button">Report Issue</button>
    `,
    { center: true, dismissible: false }
  );
  document.getElementById("issue-desc").value = state.description;
  const recBtn = document.getElementById("rec-audio");
  const flag = document.getElementById("audio-flag");
  if (state.audioBlob) flag.textContent = "Audio";

  recBtn.onclick = async () => {
    if (state.recorder && state.recorder.state === "recording") {
      stopRecorder();
      recBtn.textContent = "Audio";
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks = [];
      rec.ondataavailable = (e) => {
        if (e.data?.size) chunks.push(e.data);
      };
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        state.audioBlob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
        state.audioNote = "audio";
        flag.textContent = "Audio";
        recBtn.textContent = "Audio";
      };
      state.recorder = rec;
      rec.start();
      recBtn.textContent = "Stop";
      setTimeout(() => {
        if (state.recorder === rec) stopRecorder();
      }, VIDEO_MAX_MS);
    } catch {
      toast("Microphone");
    }
  };

  document.getElementById("submit-issue").onclick = async () => {
    const desc = document.getElementById("issue-desc").value.trim();
    state.description = desc;
    if (!desc && !state.audioBlob) {
      document.getElementById("issue-desc").focus();
      return;
    }
    if (state.lat == null) {
      try {
        await pinGps();
      } catch {
        /* still submit */
      }
    }
    const fd = new FormData();
    fd.append("title", state.title);
    fd.append("description", desc);
    fd.append("audio_note", state.audioNote);
    if (state.lat != null) fd.append("latitude", state.lat);
    if (state.lng != null) fd.append("longitude", state.lng);
    fd.append("district", state.district);
    fd.append("state", state.region);
    fd.append("address", state.address || "");
    if (state.photoBlob) fd.append("photo", state.photoBlob, "issue.jpg");
    if (state.videoBlob) fd.append("video", state.videoBlob, "issue.webm");
    if (state.audioBlob) fd.append("audio", state.audioBlob, "issue.webm");
    const btn = document.getElementById("submit-issue");
    btn.disabled = true;
    try {
      await api("/api/citizen/issues", { method: "POST", body: fd });
      stopStream();
      closeModal();
      await load();
    } catch (ex) {
      btn.disabled = false;
      toast(ex.message);
    }
  };
}

function startReport() {
  showPermissionStep();
}

document.getElementById("report-btn").onclick = startReport;
document.getElementById("report-btn-m").onclick = startReport;

async function load() {
  const { issues } = await api("/api/citizen/issues");
  const open = issues.filter((i) => i.status === "open" || i.status === "ideas_submitted").length;
  const funded = issues.filter((i) => ["funded", "in_progress"].includes(i.status)).length;
  const done = issues.filter((i) => i.status === "completed").length;
  document.getElementById("stat-total").textContent = issues.length;
  document.getElementById("stat-open").textContent = open;
  document.getElementById("stat-funded").textContent = funded;
  document.getElementById("stat-done").textContent = done;

  const counts = {};
  issues.forEach((i) => {
    counts[i.status] = (counts[i.status] || 0) + 1;
  });
  const rows = [
    ["Open", counts.open || 0],
    ["Ideas", counts.ideas_submitted || 0],
    ["Funded", counts.funded || 0],
    ["Done", counts.completed || 0],
  ];
  document.getElementById("status-list").innerHTML = rows
    .map(([label, n]) => `<li><span>${label}</span><span class="${n ? "tone-good" : "tone-neutral"}">${n}</span></li>`)
    .join("");

  const box = document.getElementById("history");
  box.innerHTML = issues.length
    ? issues
        .map(
          (issue) => `
      <article class="issue-card">
        <div class="meta">${statusPill(issue.status)}<span class="pill">${issue.category}</span></div>
        <h3>${issue.title}</h3>
        <p class="muted">${formatWhen(issue.created_at)}${issue.address ? " · " + issue.address : issue.district ? " · " + issue.district : ""}</p>
        ${issue.photo_path ? `<img src="${issue.photo_path}" alt="" style="width:100%;border-radius:16px;margin-top:8px;max-height:220px;object-fit:cover">` : ""}
        <a class="btn btn-ghost" href="/citizen/tracker">Tracker</a>
      </article>`
        )
        .join("")
    : emptyState("No reports");

  const markers = issues
    .filter((i) => i.latitude && i.longitude)
    .map((i) => ({ lat: i.latitude, lng: i.longitude, title: i.title }));
  await mapAtUserOr(document.getElementById("citizen-map"), markers, 14);
}

load().catch((e) => toast(e.message));
window.addEventListener("beforeunload", stopStream);
