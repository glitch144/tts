const $ = (sel) => document.querySelector(sel);

let engines = [];
let voices = [];
let pollTimer = null;
let recorder = null;
let recordChunks = [];
let recordTimer = null;
let modelReady = true;
let lastHealth = 0;

const ENGINE_NOTES = {
  xtts: "No reference transcript needed. Easy install; model license is non-commercial.",
  f5: "Best quality clone. Needs the reference transcript below.",
  dummy: "Generates tones only. Use it to test the pipeline/UI.",
};

function esc(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]
  );
}

function fmtClock(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  return h
    ? `${h}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`
    : `${m}:${String(r).padStart(2, "0")}`;
}

function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.className = `toast ${isError ? "err" : ""}`;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.add("hidden"), 4000);
}

async function api(path, options = {}) {
  const res = await fetch(path, options);
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* empty */
  }
  if (!res.ok) {
    const detail = data?.detail || `${res.status} ${res.statusText}`;
    throw new Error(detail);
  }
  return data;
}

function currentEngine() {
  return engines.find((e) => e.name === $("#engine").value);
}

function updateEngineUI() {
  const info = currentEngine();
  if (!info) return;
  const installed = info.installed ? "" : " — NOT INSTALLED (see README-WINDOWS.md)";
  $("#engine-help").textContent = `${ENGINE_NOTES[info.name] || info.description}${installed}`;
  $("#engine-help").classList.toggle("warn", !info.installed);
  $("#ref-text-wrap").classList.toggle("hidden", !info.needs_ref_text);
  $("#record-transcript-wrap").classList.toggle("hidden", !info.needs_ref_text);
  $("#model-note").classList.toggle(
    "hidden",
    modelReady || info.name === "dummy" || !info.installed
  );
  $("#generate").disabled = !info.installed;
}

function renderVoices(selected) {
  const sel = $("#voice");
  const prev = selected || sel.value;
  sel.innerHTML = "";
  if (!voices.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "No voice uploaded yet";
    sel.append(opt);
  }
  for (const voice of voices) {
    const opt = document.createElement("option");
    opt.value = voice.id;
    opt.textContent = `${voice.name} (${voice.duration.toFixed(1)}s)`;
    sel.append(opt);
  }
  if (prev && voices.some((v) => v.id === prev)) sel.value = prev;
  const voice = voices.find((v) => v.id === sel.value);
  if (voice && voice.ref_text) $("#ref-text").value = voice.ref_text;
}

async function loadVoices(selected) {
  voices = await api("/api/voices");
  renderVoices(selected);
}

async function loadEngines() {
  engines = await api("/api/engines");
  const sel = $("#engine");
  sel.innerHTML = "";
  for (const engine of engines) {
    const opt = document.createElement("option");
    opt.value = engine.name;
    opt.textContent = `${engine.label}${engine.installed ? "" : " (not installed)"}`;
    sel.append(opt);
  }
  const preferred =
    engines.find((e) => e.name === "xtts" && e.installed) ||
    engines.find((e) => e.installed) ||
    engines[0];
  if (preferred) sel.value = preferred.name;
  updateEngineUI();
}

async function loadHealth() {
  try {
    const h = await api("/api/health");
    modelReady = h.model_ready !== false;
    lastHealth = Date.now();
    if (engines.length) updateEngineUI();
    const installed = (h.engines || []).filter((e) => e.name !== "dummy");
    $("#statusline").textContent = h.ffmpeg
      ? `ffmpeg: ${h.ffmpeg_version || "found"} · engines: ${installed.map((e) => e.name).join(", ")}`
      : "ffmpeg NOT found — install it before generating";
    $("#statusline").classList.toggle("warn", !h.ffmpeg);
  } catch (e) {
    $("#statusline").textContent = `Server error: ${e.message}`;
    $("#statusline").classList.add("warn");
  }
}

function jobCard(job) {
  const total = job.total || 0;
  const done = job.done || 0;
  const pct = total ? Math.round((done / total) * 100) : 0;
  const running = job.status === "running" || job.status === "queued" || job.status === "cancelling";
  const canResume = job.status === "failed" || job.status === "cancelled";
  const canDownload = job.status === "done";

  const meta = [
    job.engine,
    `${done}/${total} chunks`,
    job.duration ? fmtClock(job.duration) : "",
    job.status === "running" && job.elapsed ? `${fmtClock(job.elapsed)} elapsed` : "",
    job.eta ? `~${fmtClock(job.eta)} left` : "",
  ]
    .filter(Boolean)
    .join(" · ");

  return `
    <article class="job ${esc(job.status)}">
      <div class="job-head">
        <div>
          <div class="job-name">${esc(job.name)}</div>
          <div class="job-meta">${esc(meta)}</div>
        </div>
        <span class="pill">${esc(job.status)}</span>
      </div>
      <div class="bar"><span style="width:${pct}%"></span></div>
      <div class="job-stage">${esc(job.stage || "")}${
        job.error ? ` — <span class="error">${esc(job.error)}</span>` : ""
      }</div>
      <div class="job-actions">
        ${canDownload ? `<button data-action="preview" data-id="${job.id}">Preview</button>` : ""}
        ${
          canDownload
            ? `<a class="button" href="/api/jobs/${job.id}/audio?format=mp3">Download MP3</a>
               <a class="button ghost" href="/api/jobs/${job.id}/audio?format=wav">WAV</a>`
            : ""
        }
        ${running ? `<button data-action="cancel" data-id="${job.id}">Cancel</button>` : ""}
        ${canResume ? `<button data-action="resume" data-id="${job.id}">Resume</button>` : ""}
        <button data-action="delete" data-id="${job.id}" class="ghost">Delete</button>
      </div>
    </article>`;
}

function renderJobs(jobs) {
  const root = $("#jobs");
  if (!jobs.length) {
    root.innerHTML = `<p class="empty">No jobs yet. Paste text above and start a batch.</p>`;
    return;
  }
  root.innerHTML = jobs.map(jobCard).join("");
}

async function loadJobs() {
  try {
    renderJobs(await api("/api/jobs"));
    if (Date.now() - lastHealth > 10000) loadHealth().catch(() => {});
  } catch (e) {
    /* keep the last render */
  }
}

async function startJob(event) {
  event.preventDefault();
  const text = $("#text").value.trim();
  const file = $("#text-file").files?.[0];
  if (!text && !file) {
    toast("Paste text or choose a file first", true);
    return;
  }
  const voice = $("#voice").value;
  const engine = $("#engine").value;
  if (engine !== "dummy" && !voice) {
    toast("Upload a reference voice first", true);
    return;
  }

  const fd = new FormData();
  fd.append("text", text);
  fd.append("name", $("#job-name").value || file?.name?.replace(/\.[^.]+$/, "") || "Untitled");
  fd.append("engine", engine);
  fd.append("voice_id", voice);
  fd.append("language", $("#language").value);
  fd.append("ref_text", $("#ref-text").value);
  fd.append("speed", $("#speed").value);
  fd.append("temperature", $("#temperature").value);
  fd.append("nfe_step", $("#nfe").value);
  fd.append("max_chars", $("#max-chars").value);
  if (file) fd.append("file", file);

  $("#generate").disabled = true;
  try {
    await api("/api/jobs", { method: "POST", body: fd });
    $("#text").value = "";
    $("#text-file").value = "";
    $("#text-file-name").textContent = "";
    updateCharCount();
    toast("Job queued");
    await loadJobs();
  } catch (e) {
    toast(e.message, true);
  } finally {
    $("#generate").disabled = false;
    updateEngineUI();
  }
}

async function uploadRecordedVoice(blob) {
  const fd = new FormData();
  fd.append("name", "My voice");
  fd.append("ref_text", $("#record-ref-text").value || $("#voice-ref-text").value || "");
  fd.append("file", new File([blob], "voice.webm", { type: blob.type || "audio/webm" }));
  const voice = await api("/api/voices", { method: "POST", body: fd });
  await loadVoices(voice.id);
  $("#record-status").textContent = "";
  toast("Voice sample saved");
}

async function recordVoice() {
  if (recorder) {
    recorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    toast("Recording is not available here — upload an audio file instead", true);
    return;
  }

  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    toast(`Microphone permission denied: ${e.message}`, true);
    return;
  }

  recordChunks = [];
  const mime = MediaRecorder.isTypeSupported?.("audio/webm;codecs=opus")
    ? "audio/webm;codecs=opus"
    : "";
  const rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
  recorder = rec;

  rec.ondataavailable = (event) => {
    if (event.data && event.data.size) recordChunks.push(event.data);
  };
  rec.onstop = async () => {
    stream.getTracks().forEach((track) => track.stop());
    clearInterval(recordTimer);
    recordTimer = null;
    recorder = null;
    $("#record-voice").classList.remove("recording");
    $("#record-voice").textContent = "● Record a 10-second voice sample";
    if (!recordChunks.length) {
      $("#record-status").textContent = "";
      return;
    }
    const blob = new Blob(recordChunks, { type: rec.mimeType || "audio/webm" });
    $("#record-status").textContent = "Saving voice sample…";
    try {
      await uploadRecordedVoice(blob);
    } catch (e) {
      $("#record-status").textContent = "";
      toast(e.message, true);
    }
  };

  rec.start();
  let left = 10;
  $("#record-voice").classList.add("recording");
  $("#record-voice").textContent = "Stop recording";
  $("#record-status").textContent = `Recording… ${left}s (speak clearly)`;
  recordTimer = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      if (recorder) recorder.stop();
    } else {
      $("#record-status").textContent = `Recording… ${left}s`;
    }
  }, 1000);
}

async function uploadVoice(event) {
  event.preventDefault();
  const file = $("#voice-file").files?.[0];
  if (!file) {
    toast("Choose a reference audio file", true);
    return;
  }
  const fd = new FormData();
  fd.append("name", $("#voice-name").value || file.name);
  fd.append("ref_text", $("#voice-ref-text").value);
  fd.append("file", file);
  $("#voice-upload").disabled = true;
  try {
    const voice = await api("/api/voices", { method: "POST", body: fd });
    await loadVoices(voice.id);
    $("#voice-name").value = "";
    $("#voice-file").value = "";
    $("#voice-ref-text").value = "";
    toast("Voice added");
  } catch (e) {
    toast(e.message, true);
  } finally {
    $("#voice-upload").disabled = false;
  }
}

async function onJobAction(event) {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const { action, id } = button.dataset;
  if (action === "preview") {
    $("#player").src = `/api/jobs/${id}/audio?format=mp3&t=${Date.now()}`;
    const job = (await api("/api/jobs")).find((j) => j.id === id);
    $("#player-title").textContent = job?.name || "Preview";
    $("#player-wrap").classList.remove("hidden");
    $("#player").play().catch(() => {});
    return;
  }
  if (action === "delete" && !confirm("Delete this job and its audio files?")) return;
  try {
    if (action === "cancel") await api(`/api/jobs/${id}/cancel`, { method: "POST" });
    else if (action === "resume") await api(`/api/jobs/${id}/resume`, { method: "POST" });
    else if (action === "delete") await api(`/api/jobs/${id}`, { method: "DELETE" });
    await loadJobs();
  } catch (e) {
    toast(e.message, true);
  }
}

function updateCharCount() {
  const n = $("#text").value.length;
  const file = $("#text-file").files?.[0];
  $("#char-count").textContent = file
    ? `file: ${file.name}`
    : `${n.toLocaleString()} chars`;
}

function bind() {
  $("#engine").addEventListener("change", updateEngineUI);
  $("#generate").addEventListener("click", startJob);
  $("#record-voice").addEventListener("click", recordVoice);
  $("#voice-upload").addEventListener("click", uploadVoice);
  $("#voice").addEventListener("change", () => {
    const voice = voices.find((v) => v.id === $("#voice").value);
    $("#ref-text").value = voice?.ref_text || "";
  });
  $("#text").addEventListener("input", updateCharCount);
  $("#text-file").addEventListener("change", updateCharCount);
  $("#jobs").addEventListener("click", onJobAction);
  $("#player-close").addEventListener("click", () => {
    $("#player").pause();
    $("#player-wrap").classList.add("hidden");
  });
  $("#refresh").addEventListener("click", loadJobs);
}

async function init() {
  bind();
  await loadHealth();
  await loadEngines();
  await loadVoices();
  await loadJobs();
  updateCharCount();
  pollTimer = setInterval(loadJobs, 1500);
}

init().catch((e) => toast(e.message, true));
