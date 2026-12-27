import { applyI18n, t } from "./i18n.js";

const byId = id => document.getElementById(id);
const workingInput = byId("working-dir-input");
const outputInput = byId("output-dir-input");
const g16Input = byId("g16-path-input");
const toast = byId("toast");
const log = byId("console-log");
const follow = byId("live-follow");
const svg = byId("irc-chart-svg");
const scrubber = byId("frame-scrubber");
const chartStage = byId("chart-stage");
const tooltip = byId("chart-tooltip");
const fileKinds = ["gjf", "out"];
const files = Object.fromEntries(fileKinds.map(kind => [kind, {
  select: byId(`${kind}-select`), input: byId(`${kind}-path-input`), scanned: new Set(),
}]));
const header = Object.fromEntries(["mem", "nproc", "chk", "route"].map(key => [key, byId(`${key}-input`)]));
const modes = document.querySelectorAll("#mode-switch button");
const stages = document.querySelectorAll("[data-stage]");
const criteria = document.querySelectorAll("[data-criterion]");
const manual = ":manual";
const missing = "—";
const svgNS = "http://www.w3.org/2000/svg";
const ROUTE_GAUXTB = "#p opt(nomicro,calcall,ts,noeigen) external='python runxtb.py'";
const NPROC_GAUXTB = "1";
const workbench = document.querySelector(".workbench");

let mode = "normal";
let activePage = "setup";
let savedNormalHeader = { route: "", nproc: "" };
let unit = "kcal";
let moleculeStyle = "ball";
let background = "white";
let workspace = "";
let scanVersion = 0;
let headerVersion = 0;
let viewVersion = 0;
let envInfo;
let envFailed = false;
let viewer;
let viewerProblem = window.$3Dmol ? "" : "viewerBundleMissing";
let displayedXyz = "";
let trajectory;
let frameIndex = 0;
let plotPoints = [];
let plotRing;
let playTimer;
let toastTimer;
let notice;
let job = { running: false, stages: {} };
let jobReady = false;
let stopping = false;
let jobWorkspace = "";
let stream;
let reconnectTimer;
let reconnectDelay = 1000;
let lastEventId = 0;
let lastStep;
let queuedStructure;
let liveAnimationFrame;
let liveJobId;
const pending = new Set();
const changedHeader = new Set();

function endpoint(path, params) {
  return params ? `${path}?${new URLSearchParams(params)}` : path;
}

class LocalError extends Error {
  constructor(key, values) {
    super(t(key, values));
    this.key = key;
    this.values = values;
  }
}

async function request(path, { params, body } = {}) {
  let response;
  try {
    response = await fetch(endpoint(path, params), body === undefined ? undefined : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new LocalError("networkError");
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    const message = Array.isArray(detail) ? detail.map(issue => issue.msg).join(" · ") : detail;
    const error = message ? new Error(message) : new LocalError("requestError", { status: response.status });
    error.status = response.status;
    throw error;
  }
  return response;
}

async function api(path, options) {
  return (await request(path, options)).json();
}

function showNotice(key, { values, detail, level = "info" } = {}) {
  notice = { key, values, detail };
  updateNotice();
  toast.dataset.level = level;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, level === "info" ? 4000 : 7300);
}

function updateNotice() {
  if (!notice) return;
  const { key, values, detail } = notice;
  toast.textContent = [t(key, values), detail].filter(Boolean).join(" ");
}

function showError(key, error) {
  if (error instanceof LocalError) {
    showNotice(error.key, { values: error.values, level: "error" });
  } else {
    showNotice(key, { detail: error.message, level: "error" });
  }
}

async function run(button, errorKey, action) {
  if (pending.has(button)) return;
  pending.add(button);
  syncControls();
  try {
    await action();
  } catch (error) {
    showError(errorKey, error);
  } finally {
    pending.delete(button);
    syncControls();
  }
}

function setText(element, key, values) {
  element.textContent = t(key, values);
}

function setDisabled(id, disabled = false) {
  const button = byId(id);
  button.disabled = disabled || pending.has(button);
}

function syncControls() {
  const gjf = selectedPath("gjf");
  const out = selectedPath("out");
  const work = workingInput.value.trim();
  const submitting = pending.has(byId("submit-btn"));
  const saving = pending.has(byId("save-gjf-btn"));
  const reading = pending.has(byId("read-route-btn"));
  const writing = job.running || submitting || saving || pending.has(byId("organize-btn")) || pending.has(byId("convert-btn"));

  for (const button of modes) button.disabled = job.running || submitting;
  setDisabled("browse-work-btn");
  setDisabled("browse-output-btn");
  setDisabled("browse-gjf-btn");
  setDisabled("browse-out-btn");
  setDisabled("browse-g16-btn");
  setDisabled("setup-browse-btn");
  setDisabled("env-save-btn", pending.has(byId("env-reset-btn")));
  setDisabled("env-reset-btn", pending.has(byId("env-save-btn")));
  setDisabled("read-route-btn", !gjf || saving || submitting);
  setDisabled("save-gjf-btn", !gjf || writing || reading);
  setDisabled("preview-gjf-btn", !gjf);
  setDisabled("preview-out-btn", !out);
  setDisabled("load-irc-btn", !out);
  setDisabled("submit-btn", !jobReady || !gjf || !work || writing || reading);
  setDisabled("stop-btn", !job.running || stopping);
  setDisabled("monitor-stop-btn", !job.running || stopping);
  byId("monitor-stop-btn").hidden = !job.running;
  setDisabled("organize-btn", !work || !(out || gjf) || writing);
  setDisabled("convert-btn", !out || writing);
  setDisabled("reset-view-btn", !displayedXyz || Boolean(viewerProblem));
  setDisabled("prev-frame-btn", !trajectory || frameIndex === 0);
  setDisabled("next-frame-btn", !trajectory || frameIndex === trajectory.frames.length - 1);
  setDisabled("play-btn", !trajectory || trajectory.frames.length < 2);
  setDisabled("export-csv-btn", !trajectory?.path);
  setDisabled("export-png-btn", !trajectory?.path);
  setDisabled("export-xyz-btn", !trajectory?.path || !trajectory.hasGeometry);
  byId("export-xyz-btn").title = trajectory && !trajectory.hasGeometry ? t("noGeometryExport") : "";
  scrubber.disabled = !trajectory || trajectory.frames.length < 2;
}

// Prefer the resolved workspace returned by the server for paths relative to it.
function pathJoin(directory, name) {
  const separator = directory.includes("\\") && !directory.includes("/") ? "\\" : "/";
  return directory.endsWith("/") || directory.endsWith("\\") ? directory + name : directory + separator + name;
}

function workspacePath(path) {
  const base = workspace || workingInput.value.trim();
  return !path || !base || /^(?:[/\\~]|[A-Za-z]:)/.test(path) ? path : pathJoin(base, path);
}

function outputDirectory() {
  const custom = outputInput.value.trim();
  if (custom) return workspacePath(custom);
  return workspace ? pathJoin(workspace, "outputs") : "";
}

function updateOutputPlaceholder() {
  outputInput.placeholder = workspace ? pathJoin(workspace, "outputs") : t("outputPlaceholder");
}

function selectedPath(kind) {
  const { select, input } = files[kind];
  return select.value === manual ? workspacePath(input.value.trim()) : select.value;
}

function basename(path) {
  return path.split(/[/\\]/).at(-1);
}

function appendFile(kind, path) {
  const { select } = files[kind];
  if (![...select.options].some(option => option.value === path)) {
    const name = basename(path);
    const option = new Option(name, path);
    option.title = path;
    select.insertBefore(option, select.lastElementChild);
  }
}

function showManualPath(kind) {
  const { select, input } = files[kind];
  input.hidden = select.value !== manual;
  if (!input.hidden) input.focus();
}

function selectFile(kind, path) {
  const previous = selectedPath(kind);
  if (path) appendFile(kind, path);
  files[kind].select.value = path;
  files[kind].input.hidden = path !== manual;
  if (kind === "gjf" && selectedPath(kind) !== previous) clearHeader();
  syncControls();
}

function updateFileList(kind, paths, preserve) {
  const { select, input, scanned } = files[kind];
  const previous = select.value;
  const external = preserve && previous && previous !== manual && !scanned.has(previous);
  select.replaceChildren(select.firstElementChild, select.lastElementChild);
  files[kind].scanned = new Set(paths);
  paths.forEach(path => appendFile(kind, path));
  if (external) appendFile(kind, previous);
  const keepPrevious = preserve && (previous === manual || external || paths.includes(previous));
  select.value = keepPrevious ? previous : (paths[0] ?? "");
  input.hidden = select.value !== manual;
  if (kind === "gjf" && select.value !== previous) clearHeader();
}

async function scanWorkspace(preserve = false) {
  const version = ++scanVersion;
  const path = workingInput.value.trim();
  if (!preserve) {
    workspace = "";
    updateOutputPlaceholder();
    for (const kind of fileKinds) updateFileList(kind, [], false);
    clearHeader();
  }
  syncControls();
  if (!path) return false;
  try {
    const result = await api("/api/workspace/scan", { params: { dir: path } });
    if (version !== scanVersion || workingInput.value.trim() !== path) return false;
    workspace = result.dir;
    workingInput.value = result.dir;
    updateOutputPlaceholder();
    for (const kind of fileKinds) updateFileList(kind, result[`${kind}_files`], preserve);
    return true;
  } catch (error) {
    if (version === scanVersion && workingInput.value.trim() === path) showError("scanFailed", error);
    return false;
  } finally {
    syncControls();
  }
}

async function browse(kind, target, onPicked, onUnsupported = () => target.focus()) {
  const result = await api("/api/dialog/browse", {
    body: { kind, initial_dir: workspace || workingInput.value.trim() },
  });
  if (result.unsupported) {
    onUnsupported();
    showNotice("browseUnsupported", { level: "warning" });
  } else if (!result.cancelled && result.path) {
    await onPicked(result.path);
  }
}

function browseFile(kind) {
  return browse(kind, files[kind].input, path => selectFile(kind, path), () => {
    const current = selectedPath(kind);
    files[kind].input.value = current;
    selectFile(kind, manual);
    showManualPath(kind);
    syncControls();
  });
}

function clearHeader() {
  headerVersion++;
  changedHeader.clear();
  savedNormalHeader = { route: "", nproc: "" };
  for (const input of Object.values(header)) input.value = "";
  if (mode === "gauxtb") {
    header.route.value = ROUTE_GAUXTB;
    header.nproc.value = NPROC_GAUXTB;
    changedHeader.add("route");
    changedHeader.add("nproc");
  }
  byId("backup-badge").hidden = true;
}

function headerFields() {
  const values = Object.fromEntries([...changedHeader].map(key => [key, header[key].value.trim()]));
  if (mode === "gauxtb") {
    values.route = ROUTE_GAUXTB;
    values.nproc = NPROC_GAUXTB;
  }
  if (values.route !== undefined && !values.route.startsWith("#")) throw new LocalError("routeInvalid");
  if (values.nproc && !/^\d*[1-9]\d*$/.test(values.nproc)) throw new LocalError("nprocInvalid");
  return values;
}

async function readHeader() {
  const path = selectedPath("gjf");
  const version = headerVersion;
  const result = await api("/api/gjf/read", { body: { gjf_path: path } });
  if (version !== headerVersion || path !== selectedPath("gjf")) return;
  changedHeader.clear();
  for (const [key, input] of Object.entries(header)) input.value = result[key] ?? "";
  savedNormalHeader = { route: result.route ?? "", nproc: result.nproc ?? "" };
  if (mode === "gauxtb") {
    header.route.value = ROUTE_GAUXTB;
    header.nproc.value = NPROC_GAUXTB;
    changedHeader.add("route");
    changedHeader.add("nproc");
  }
  byId("backup-badge").hidden = true;
  showNotice("routeRead", { values: { charge: result.charge ?? missing, mult: result.mult ?? missing } });
}

async function saveHeader() {
  const path = selectedPath("gjf");
  const version = headerVersion;
  const result = await api("/api/gjf/edit", { body: { gjf_path: path, mode, ...headerFields(), backup: true } });
  if (!result.ok) throw new Error(result.message);
  if (version === headerVersion && path === selectedPath("gjf")) {
    changedHeader.clear();
    const badge = byId("backup-badge");
    badge.hidden = !result.backup_path;
    badge.title = result.backup_path;
  }
  if (result.runxtb_path) appendLog("info", `Ensured runxtb.py -> ${result.runxtb_path}`);
  showNotice("routeSaved");
}

function toggleEnvironment(open, focus = false) {
  byId("env-popover").hidden = !open;
  byId("env-pill").setAttribute("aria-expanded", String(open));
  if (focus) (open ? g16Input : byId("env-pill")).focus();
}

function renderEnvironment() {
  const env = byId("env-pill");
  const health = !envInfo ? (envFailed ? "environmentUnavailable" : "environmentChecking")
    : (envInfo.critical_ok ? "environmentReady" : "environmentWarning");
  env.title = t(health);
  env.setAttribute("aria-label", t(health));
  byId("env-dot").dataset.status = envInfo?.critical_ok ? "ready" : (envInfo || envFailed ? "warning" : "");
  byId("setup-banner").hidden = !envInfo || Boolean(envInfo.paths.g16);
  const list = byId("env-checks");
  list.replaceChildren();
  if (envInfo) {
    for (const name of ["g16", "formchk", "xtb", "gauxtb", "python"]) {
      const found = envInfo.checks[name === "gauxtb" ? "gauxtb_pkg" : name];
      const label = document.createElement("dt");
      const detail = document.createElement("dd");
      const badge = document.createElement("span");
      label.textContent = name;
      badge.className = "badge";
      badge.dataset.status = found ? "ready" : "warning";
      setText(badge, found ? "available" : "missing");
      detail.append(badge);
      if (envInfo.paths[name]) {
        const path = document.createElement("code");
        path.textContent = envInfo.paths[name];
        detail.append(path);
      }
      list.append(label, detail);
    }
  }
  const note = byId("env-python-note");
  note.hidden = Boolean(envInfo && !envInfo.python_mismatch);
  setText(note, envInfo ? "pythonMismatch" : health);
  note.title = envInfo?.python_mismatch ?? "";
}

function setEnvironment(result) {
  envInfo = result;
  g16Input.value = result.saved_g16 && result.paths.g16 ? result.saved_g16 : result.override_g16;
  renderEnvironment();
}

async function detectEnvironment(reset) {
  const override = g16Input.value.trim();
  const result = await api("/api/env/detect", {
    body: { g16_override: reset ? "" : override, persist: !reset, clear_saved: reset },
  });
  setEnvironment(result);
  if (!result.paths.g16) {
    showNotice(result.override_g16 ? "g16Invalid" : "g16Missing", { level: "warning" });
    g16Input.focus();
  } else {
    showNotice(result.override_g16 ? "g16Saved" : "autoDetected");
  }
}

function isCurrentWorkspace(path) {
  return Boolean(path && path === (workspace || workingInput.value.trim()));
}

function retainJobOutputs(result) {
  if (result.out_path) appendFile("out", result.out_path);
  if (result.irc_out_path) appendFile("out", result.irc_out_path);
  const candidate = result.irc_out_path || result.out_path;
  if (candidate && !selectedPath("out")) selectFile("out", candidate);
}

async function refreshWorkspace(result, path) {
  if (isCurrentWorkspace(path) && await scanWorkspace(true) && result) retainJobOutputs(result);
  syncControls();
}

async function organizeFiles() {
  const path = workspace || workingInput.value.trim();
  const selectedOut = selectedPath("out");
  const stem = basename(selectedOut || selectedPath("gjf")).replace(/\.(gjf|out)$/i, "");
  const result = await api("/api/files/organize", {
    body: { working_dir: path, output_dir: outputDirectory(), base_name: stem, g16_override: envInfo?.override_g16 ?? "" },
  });
  const movedOut = result.moved.find(file => /\.out$/i.test(file));
  if (movedOut && selectedOut && trajectory?.path === selectedOut) trajectory.path = movedOut;
  if (isCurrentWorkspace(path)) {
    if (movedOut) selectFile("out", movedOut);
    await refreshWorkspace();
  }
  showNotice(result.ok || result.moved.length ? "organized" : "organizedEmpty", {
    values: { moved: result.moved.length, cleaned: result.cleaned_count },
    level: result.ok ? "info" : "warning",
  });
}

async function convertOutput() {
  const path = workspace || workingInput.value.trim();
  const nproc = header.nproc.value.trim();
  if (nproc && !/^\d*[1-9]\d*$/.test(nproc)) throw new LocalError("nprocInvalid");
  const result = await api("/api/convert/out-to-gjf", {
    body: {
      out_path: selectedPath("out"), original_gjf: selectedPath("gjf"), output_dir: outputDirectory(),
      target: "auto", mem: header.mem.value.trim() || undefined, nproc: nproc || undefined,
    },
  });
  if (!result.ok) throw new Error(result.message);
  if (isCurrentWorkspace(path)) {
    await refreshWorkspace();
    selectFile("gjf", result.gjf_path);
  }
  showNotice("converted", { values: { file: result.gjf_path } });
}

function addLog(message, level = "info") {
  if (!message) return;
  const line = document.createElement("div");
  const time = document.createElement("time");
  const now = new Date();
  line.className = "log-line";
  line.dataset.level = level;
  time.dateTime = now.toISOString();
  time.textContent = now.toLocaleTimeString(document.documentElement.lang, { hourCycle: "h23" });
  line.append(time, document.createTextNode(message));
  log.append(line);
  if (log.childElementCount > 500) log.firstElementChild.remove();
  if (byId("auto-scroll").checked) log.scrollTop = log.scrollHeight;
}

function setPage(page) {
  activePage = page === "monitor" ? "monitor" : "setup";
  workbench.dataset.page = activePage;
  byId("page-setup").hidden = activePage !== "setup";
  byId("page-monitor").hidden = activePage !== "monitor";
  const group = byId("page-switch");
  for (const button of group.querySelectorAll("button")) {
    const selected = button.dataset.value === activePage;
    button.setAttribute("aria-pressed", String(selected));
    button.setAttribute("aria-selected", String(selected));
  }
  measureSegment(group);
  if (activePage === "monitor") {
    requestAnimationFrame(() => {
      document.querySelectorAll("#page-monitor .segments").forEach(measureSegment);
      if (viewer) {
        viewer.resize();
        viewer.render();
      }
      if (mode === "gauxtb") drawChart();
    });
  }
}

function setMode(value) {
  const isGauxtb = value === "gauxtb";
  mode = isGauxtb ? "gauxtb" : "normal";
  workbench.dataset.mode = mode;
  setSegment(byId("mode-switch"), mode);
  byId("irc-chart-card").hidden = !isGauxtb;
  byId("load-irc-btn").hidden = !isGauxtb;
  byId("gauxtb-lock-note").hidden = !isGauxtb;
  if (isGauxtb) {
    if (header.route.value.trim() && header.route.value.trim() !== ROUTE_GAUXTB) {
      savedNormalHeader.route = header.route.value;
    }
    if (header.nproc.value.trim() && header.nproc.value.trim() !== NPROC_GAUXTB) {
      savedNormalHeader.nproc = header.nproc.value;
    }
    header.route.value = ROUTE_GAUXTB;
    header.nproc.value = NPROC_GAUXTB;
    header.route.disabled = true;
    header.nproc.disabled = true;
    changedHeader.add("route");
    changedHeader.add("nproc");
    if (activePage === "monitor") requestAnimationFrame(() => drawChart());
  } else {
    header.route.disabled = false;
    header.nproc.disabled = false;
    if (header.route.value === ROUTE_GAUXTB) {
      header.route.value = savedNormalHeader.route;
      changedHeader.delete("route");
    }
    if (header.nproc.value === NPROC_GAUXTB) {
      header.nproc.value = savedNormalHeader.nproc;
      changedHeader.delete("nproc");
    }
    if (trajectory) clearTrajectory();
  }
  renderJob();
}

function renderJob() {
  byId("pipeline").hidden = mode !== "gauxtb";
  for (const stage of stages) {
    const status = (job.mode === "gauxtb" && job.stages[stage.dataset.stage]) || "pending";
    stage.dataset.state = status;
    stage.title = t(status);
    if (status === "running") stage.setAttribute("aria-current", "step");
    else stage.removeAttribute("aria-current");
  }
  const state = job.running ? "running" : (job.stages[job.stage] || "idle");
  const statusKey = stopping && job.running ? "stopping" : state;
  for (const id of ["job-status", "monitor-job-status"]) {
    const label = byId(id);
    label.dataset.state = state;
    setText(label, statusKey);
  }
  const dot = byId("monitor-tab-dot");
  dot.hidden = state === "idle";
  dot.dataset.status = state === "running" ? "warning" : (state === "completed" ? "ready" : "");
  syncControls();
}

function renderStep(data = lastStep) {
  lastStep = data;
  const label = byId("step-label");
  if (!data) setText(label, "awaitingStep");
  else setText(label, data.kind === "irc" ? "ircPoint" : "stepNumber", data);
  byId("step-energy").textContent = Number.isFinite(data?.energy_ha) ? `E ${data.energy_ha.toFixed(8)} Ha` : "";
  for (const pill of criteria) {
    const criterion = data?.convergence?.[pill.dataset.criterion];
    const ok = criterion?.ok;
    const value = pill.querySelector("b");
    if (typeof ok === "boolean") {
      pill.dataset.status = ok ? "yes" : "no";
      setText(value, pill.dataset.status);
      pill.title = t("criterionDetail", criterion);
    } else {
      delete pill.dataset.status;
      value.textContent = missing;
      pill.removeAttribute("title");
    }
  }
}

function applyJob(snapshot) {
  if (snapshot.job_id !== job.job_id) {
    lastEventId = 0;
    stopping = false;
    renderStep(null);
  }
  job = snapshot;
  if (!job.running) stopping = false;
  renderJob();
}

function closeStream() {
  stream?.close();
  stream = undefined;
  clearTimeout(reconnectTimer);
}

function renderLiveStructure(data) {
  if (!follow.checked || !data?.xyz) return;
  queuedStructure = data;
  if (liveAnimationFrame !== undefined) return;
  // A new connection can replay many structures before the next browser paint.
  liveAnimationFrame = requestAnimationFrame(() => {
    liveAnimationFrame = undefined;
    if (!follow.checked || !queuedStructure) return;
    if (trajectory) clearTrajectory();
    showMolecule(queuedStructure.xyz, liveJobId !== job.job_id);
    liveJobId = job.job_id;
    queuedStructure = undefined;
  });
}

function finishJob(snapshot, failed = false) {
  closeStream();
  applyJob(snapshot);
  const key = failed ? "jobFailed" : (snapshot.status === "cancelled" ? "jobCancelled" : "jobCompleted");
  addLog(snapshot.last_error || t(key), failed ? "error" : "info");
  showNotice(key, { detail: snapshot.last_error, level: failed ? "error" : "info" });
  void refreshWorkspace(snapshot.status === "completed" ? snapshot : null, jobWorkspace);
}

async function restoreJob({ reportFailure = true } = {}) {
  const previous = job;
  try {
    const snapshot = await api("/api/jobs/status");
    if (job.job_id !== previous.job_id) return;
    applyJob(snapshot);
    if (snapshot.latest_step) renderStep(snapshot.latest_step);
    if (snapshot.running) {
      jobWorkspace ||= workspace;
      setMode(snapshot.mode);
      setPage("monitor");
      renderLiveStructure(snapshot.latest_structure);
      connectStream();
    } else if (previous.running && snapshot.job_id === previous.job_id) {
      const status = snapshot.stages[snapshot.stage];
      finishJob({ ...snapshot, status }, status === "failed");
    }
  } catch (error) {
    if (reportFailure) showError("statusFailed", error);
    if (!reportFailure || job.running) scheduleReconnect();
  } finally {
    jobReady = true;
    syncControls();
  }
}

function scheduleReconnect() {
  if (!job.running) return;
  reconnectTimer = setTimeout(() => void restoreJob({ reportFailure: false }), reconnectDelay);
  reconnectDelay = Math.min(8000, reconnectDelay * 2);
}

function connectStream() {
  closeStream();
  const source = new EventSource("/api/jobs/stream");
  stream = source;
  for (const kind of ["log", "step", "stage", "structure", "irc", "done", "error", "ping"]) {
    source.addEventListener(kind, event => {
      if (stream !== source) return;
      // Native EventSource transport errors do not carry SSE data.
      if (kind === "error" && typeof event.data !== "string") {
        closeStream();
        if (reconnectDelay === 1000) addLog(t("streamInterrupted"), "warning");
        scheduleReconnect();
        return;
      }
      const payload = JSON.parse(event.data);
      if (kind === "ping") {
        if (!payload.running) {
          closeStream();
          void restoreJob();
        }
        return;
      }
      const eventId = Number(event.lastEventId);
      if (payload.job_id !== job.job_id || eventId <= lastEventId) return;
      lastEventId = eventId;
      reconnectDelay = 1000;
      switch (kind) {
        case "log": addLog(payload.message, payload.level); break;
        case "step": renderStep(payload); break;
        case "stage": applyJob(payload); break;
        case "structure": renderLiveStructure(payload); break;
        case "irc":
          queuedStructure = undefined;
          openTrajectory(payload, payload.path);
          break;
        case "done": finishJob(payload); break;
        case "error": finishJob(payload, true); break;
      }
    });
  }
}

async function submitJob() {
  if (envInfo && !envInfo.paths.g16) {
    toggleEnvironment(true, true);
    throw new LocalError("g16Required");
  }
  const path = workspace || workingInput.value.trim();
  let result;
  try {
    result = await api("/api/jobs/submit", {
      body: {
        mode, working_dir: path, gjf_path: selectedPath("gjf"), output_dir: outputDirectory(),
        ...headerFields(), g16_override: envInfo?.override_g16 ?? "",
      },
    });
  } catch (error) {
    if (error.status === 409) {
      await restoreJob();
      throw new LocalError("jobBusy");
    }
    if (error.status === 400 && error.message.startsWith("g16 was not found")) {
      toggleEnvironment(true, true);
      throw new LocalError("g16Required");
    }
    throw error;
  }
  jobWorkspace = path;
  viewVersion++;
  reconnectDelay = 1000;
  const stage = mode === "gauxtb" ? "ts" : "normal";
  applyJob({ running: true, job_id: result.job_id, mode, stage, stages: { [stage]: result.status } });
  addLog(t("submitted"));
  setPage("monitor");
  connectStream();
}

async function stopJob() {
  const result = await api("/api/jobs/stop", { body: {} });
  if (result.status === "idle") {
    closeStream();
    await restoreJob();
  } else if (job.running) {
    stopping = true;
    renderJob();
  }
}

const moleculeStyles = {
  ball: { stick: { radius: 0.14 }, sphere: { scale: 0.26 } },
  stick: { stick: { radius: 0.19 } },
  spacefill: { sphere: {} },
};

function renderViewerMessage() {
  byId("viewer-empty").hidden = Boolean(displayedXyz && !viewerProblem);
  setText(byId("viewer-message"), viewerProblem || (trajectory ? "geometryMissing" : "viewerEmpty"));
}

function setCanvasBackground() {
  byId("molecule-stage").dataset.background = background;
  if (viewer) {
    viewer.setBackgroundColor(background === "dark" ? "#162331" : "#ffffff");
    viewer.render();
  }
}

function showMolecule(xyz, fit = false) {
  if (!viewerProblem) {
    try {
      if (xyz && !viewer) {
        viewer = window.$3Dmol.createViewer(byId("viewer-3d"), { antialias: true });
        setCanvasBackground();
        fit = true;
      }
      if (viewer && (xyz !== displayedXyz || fit)) {
        viewer.removeAllModels();
        if (xyz) {
          viewer.addModel(xyz, "xyz");
          viewer.setStyle({}, moleculeStyles[moleculeStyle]);
          if (fit) viewer.zoomTo();
        }
        viewer.render();
      }
    } catch {
      viewerProblem = "viewerUnavailable";
      viewer = undefined;
      byId("viewer-3d").replaceChildren();
    }
  }
  displayedXyz = xyz;
  renderViewerMessage();
  syncControls();
}

function takeViewerControl() {
  if (job.running) follow.checked = false;
  queuedStructure = undefined;
  liveJobId = undefined;
}

async function previewMolecule(kind) {
  const version = ++viewVersion;
  const path = selectedPath(kind);
  const result = await api("/api/preview/molecule", { params: { path, frame: -1 } });
  if (version !== viewVersion || path !== selectedPath(kind)) return;
  takeViewerControl();
  clearTrajectory();
  setPage("monitor");
  showMolecule(result.xyz, true);
}

function clearTrajectory() {
  if (!trajectory) return;
  stopPlayback();
  trajectory = undefined;
  byId("irc-player").hidden = true;
  drawChart();
}

async function loadTrajectory() {
  const version = ++viewVersion;
  const path = selectedPath("out");
  try {
    const result = await api("/api/irc/load", { params: { path } });
    if (version !== viewVersion || path !== selectedPath("out")) return;
    takeViewerControl();
    setPage("monitor");
    openTrajectory(result, path);
  } catch (error) {
    if (error.message.startsWith("IRC Summary table missing")) throw new LocalError("ircMissing");
    throw error;
  }
}

function openTrajectory(data, path) {
  viewVersion++;
  stopPlayback();
  trajectory = { ...data, path, hasGeometry: data.frames.some(frame => Boolean(frame.xyz)) };
  byId("irc-player").hidden = false;
  scrubber.max = data.frames.length - 1;
  const tsRatio = data.ts_index / Math.max(1, data.frames.length - 1);
  // The thumb center travels inside its own radius at both ends of the track.
  byId("ts-tick").style.setProperty("--ts-position", `calc(${tsRatio * 100}% + ${7 - 14 * tsRatio}px)`);
  frameIndex = data.ts_index;
  drawChart();
  setFrame(frameIndex, true);
  if (data.warning) {
    addLog(data.warning, "warning");
    showNotice("ircWarning", { level: "warning" });
  }
}

function energy(frame) {
  return unit === "ha" ? frame.energy_ha : frame.energy_kcal;
}

function energyUnit() {
  return unit === "ha" ? "Ha" : "kcal/mol";
}

function energyText(frame) {
  return energy(frame).toFixed(unit === "ha" ? 6 : 3);
}

function updateFrameReadout() {
  if (!trajectory) return;
  const frame = trajectory.frames[frameIndex];
  const readout = byId("frame-readout");
  const text = t("frameReadout", {
    current: frameIndex + 1, total: trajectory.frames.length,
    coordinate: frame.rxcoord.toFixed(4), energy: energyText(frame), unit: energyUnit(),
  });
  readout.textContent = text;
  if (frame.is_ts) {
    const mark = document.createElement("span");
    mark.className = "ts-label";
    mark.textContent = " · TS";
    readout.append(mark);
  }
  scrubber.setAttribute("aria-valuetext", readout.textContent);
}

function setFrame(index, fit = false) {
  if (!trajectory) return;
  frameIndex = Math.min(trajectory.frames.length - 1, Math.max(0, index));
  scrubber.value = frameIndex;
  updateFrameReadout();
  highlightFrame();
  showMolecule(trajectory.frames[frameIndex].xyz, fit);
}

function seekFrame(index) {
  takeViewerControl();
  stopPlayback();
  setFrame(index);
}

function stopPlayback() {
  clearInterval(playTimer);
  playTimer = undefined;
  setText(byId("play-btn"), "play");
  byId("play-btn").setAttribute("aria-pressed", "false");
}

function startPlayback() {
  if (!trajectory || trajectory.frames.length < 2) return;
  takeViewerControl();
  setText(byId("play-btn"), "pause");
  byId("play-btn").setAttribute("aria-pressed", "true");
  playTimer = setInterval(() => {
    setFrame((frameIndex + 1) % trajectory.frames.length);
  }, 480 / Number(byId("play-speed").value));
}

function svgNode(parent, tag, attributes, text) {
  const node = document.createElementNS(svgNS, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}

function axisRange(values, targetIntervals) {
  let min = Math.min(...values);
  let max = Math.max(...values);
  if (min === max) {
    const padding = Math.max(Math.abs(min) * 0.05, 0.001);
    min -= padding;
    max += padding;
  }
  const rough = (max - min) / targetIntervals;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const interval = magnitude * ([1, 2, 2.5, 5].find(value => value >= rough / magnitude) ?? 10);
  const first = Math.floor(min / interval);
  const last = Math.ceil(max / interval);
  const precision = Math.min(10, Math.max(0, -Math.floor(Math.log10(interval))) + (interval / magnitude === 2.5 ? 1 : 0));
  return {
    min: first * interval,
    max: last * interval,
    ticks: Array.from({ length: last - first + 1 }, (_, index) => (first + index) * interval),
    label: value => value.toFixed(precision),
  };
}

function scale(value, axis, start, end) {
  return start + (end - start) * (value - axis.min) / (axis.max - axis.min);
}

function curvePath(points) {
  function slope(a, b) {
    return b && a && b.x > a.x ? (b.y - a.y) / (b.x - a.x) : 0;
  }
  // Use bounded tangents so smoothing passes through every sample without
  // inventing barrier heights or overshooting between IRC points.
  const tangents = points.map((point, index) => {
    const incoming = slope(points[index - 1], point);
    const outgoing = slope(point, points[index + 1]);
    return Math.sign(incoming) === Math.sign(outgoing)
      ? Math.sign(incoming) * Math.min(Math.abs(incoming), Math.abs(outgoing)) : 0;
  });
  return points.reduce((path, point, index) => {
    if (index === 0) return `M ${point.x} ${point.y}`;
    const previous = points[index - 1];
    const third = (point.x - previous.x) / 3;
    if (third <= 0) return `${path} L ${point.x} ${point.y}`;
    return `${path} C ${previous.x + third} ${previous.y + third * tangents[index - 1]}, ${point.x - third} ${point.y - third * tangents[index]}, ${point.x} ${point.y}`;
  }, "");
}

function tooltipText(index) {
  const frame = trajectory.frames[index];
  const details = t("chartTooltip", {
    step: frame.step, frame: index + 1, coordinate: frame.rxcoord.toFixed(5),
    energy: energyText(frame), unit: energyUnit(),
  });
  return frame.is_ts ? `${details} · TS` : details;
}

function showTooltip(index) {
  const { x, y } = plotPoints[index];
  tooltip.textContent = tooltipText(index);
  tooltip.hidden = false;
  tooltip.style.left = `${Math.max(4, Math.min(x - tooltip.offsetWidth / 2, chartStage.clientWidth - tooltip.offsetWidth - 4))}px`;
  tooltip.style.top = `${y > tooltip.offsetHeight + 9 ? y - tooltip.offsetHeight - 9 : y + 9}px`;
}

function drawChart() {
  const width = svg.clientWidth;
  const height = svg.clientHeight;
  if (!width || !height) return;
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.replaceChildren();
  plotPoints = [];
  plotRing = undefined;
  tooltip.hidden = true;
  byId("chart-empty").hidden = Boolean(trajectory);
  const summary = byId("irc-summary");
  summary.textContent = trajectory ? t("chartSummary", {
    total: trajectory.total_points, reverse: trajectory.n_reverse, forward: trajectory.n_forward,
  }) : "";
  summary.title = trajectory?.warning ? t("ircWarning") : "";

  const frames = trajectory?.frames ?? [];
  const x = axisRange(frames.length ? frames.map(frame => frame.rxcoord) : [-2, 2], width < 430 ? 4 : 6);
  const y = axisRange(frames.length ? frames.map(energy) : [-4, 0], 4);
  const left = Math.max(49, ...y.ticks.map(tick => 31 + y.label(tick).length * 7));
  const right = width - 20;
  const top = 20;
  const bottom = height - 38;
  const midY = (top + bottom) / 2;
  const midX = (left + right) / 2;
  if (right <= left) return;

  const grid = svgNode(svg, "g", { "aria-hidden": "true" });
  for (const tick of x.ticks) {
    const pos = scale(tick, x, left, right);
    svgNode(grid, "line", { class: "chart-grid", x1: pos, x2: pos, y1: top, y2: bottom });
    if (trajectory) svgNode(grid, "text", { x: pos, y: bottom + 15, "text-anchor": "middle" }, x.label(tick));
  }
  for (const tick of y.ticks) {
    const pos = scale(tick, y, bottom, top);
    svgNode(grid, "line", { class: "chart-grid", x1: left, x2: right, y1: pos, y2: pos });
    if (trajectory) svgNode(grid, "text", { x: left - 8, y: pos + 4, "text-anchor": "end" }, y.label(tick));
  }
  svgNode(grid, "path", { class: "chart-axis", d: `M ${left} ${top} V ${bottom} H ${right}`, fill: "none" });
  svgNode(grid, "text", { x: midX, y: height - 7, "text-anchor": "middle" }, "RxCoord (amu½ Bohr)");
  svgNode(grid, "text", {
    x: 15, y: midY, transform: `rotate(-90 15 ${midY})`, "text-anchor": "middle",
  }, `ΔE (${energyUnit()})`);
  if (!trajectory) return;

  const defs = svgNode(svg, "defs", {});
  const fill = svgNode(defs, "linearGradient", { id: "irc-area-fill", x2: "0%", y2: "100%" });
  svgNode(fill, "stop", { offset: "0%", "stop-color": "#8ac3ea", "stop-opacity": 0.26 });
  svgNode(fill, "stop", { offset: "100%", "stop-color": "#bde4fb", "stop-opacity": 0.07 });
  plotPoints = frames.map(frame => ({
    x: scale(frame.rxcoord, x, left, right),
    y: scale(energy(frame), y, bottom, top),
  }));
  const path = curvePath(plotPoints);
  const first = plotPoints[0];
  const last = plotPoints.at(-1);
  svgNode(svg, "path", { class: "chart-area", d: `${path} L ${last.x} ${bottom} H ${first.x} Z` });
  const ts = plotPoints[trajectory.ts_index];
  svgNode(svg, "line", { class: "chart-ts-line", x1: ts.x, x2: ts.x, y1: top, y2: bottom });
  svgNode(svg, "path", { class: "chart-line", d: path });
  const markerX = Math.min(right - 1, Math.max(left + 13, ts.x));
  svgNode(svg, "text", { class: "chart-ts-label", x: markerX, y: Math.max(12, ts.y - 10), "text-anchor": "middle" }, "TS");

  plotPoints.forEach((point, index) => {
    const node = svgNode(svg, "g", {
      class: "chart-hit", tabindex: index === frameIndex ? 0 : -1,
      role: "button", "aria-label": tooltipText(index), "data-frame": index,
    });
    point.node = node;
    const adjacent = [plotPoints[index - 1], plotPoints[index + 1]].filter(Boolean);
    const hitRadius = Math.max(1, Math.min(10, ...adjacent.map(other => Math.hypot(point.x - other.x, point.y - other.y) / 2)));
    const isTs = frames[index].is_ts;
    svgNode(node, "circle", { cx: point.x, cy: point.y, r: hitRadius, fill: "transparent" });
    svgNode(node, "circle", {
      class: isTs ? "point-dot point-ts" : "point-dot", cx: point.x, cy: point.y, r: isTs ? 4.1 : 2.7,
      "pointer-events": "none",
    });
    node.addEventListener("click", () => seekFrame(index));
    node.addEventListener("pointerenter", () => showTooltip(index));
    node.addEventListener("pointerleave", () => { if (document.activeElement !== node) tooltip.hidden = true; });
    node.addEventListener("focus", () => showTooltip(index));
    node.addEventListener("blur", () => { tooltip.hidden = true; });
    node.addEventListener("keydown", event => {
      let next = index;
      if (event.key === "ArrowLeft") next--;
      else if (event.key === "ArrowRight") next++;
      else if (event.key === "Home") next = 0;
      else if (event.key === "End") next = frames.length - 1;
      else if (!["Enter", " "].includes(event.key)) return;
      event.preventDefault();
      seekFrame(next);
      plotPoints[frameIndex].node.focus();
    });
  });
  plotRing = svgNode(svg, "circle", { class: "active-point", r: 6.4, "aria-hidden": "true" });
  highlightFrame();
}

let highlightedPoint;

function highlightFrame() {
  if (!plotRing) return;
  if (highlightedPoint) {
    highlightedPoint.setAttribute("tabindex", "-1");
    highlightedPoint.removeAttribute("aria-current");
  }
  const point = plotPoints[frameIndex];
  highlightedPoint = point.node;
  highlightedPoint.setAttribute("tabindex", "0");
  highlightedPoint.setAttribute("aria-current", "true");
  plotRing.setAttribute("cx", point.x);
  plotRing.setAttribute("cy", point.y);
}

async function exportTrajectory(format) {
  const path = trajectory.path;
  const response = await request(`/api/irc/export/${format}`, { params: { path } });
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const quoted = disposition.match(/filename="([^"]+)"/i)?.[1];
  const filename = (encoded ? decodeURIComponent(encoded) : quoted) || `irc.${format}`;
  const download = document.createElement("a");
  const url = URL.createObjectURL(await response.blob());
  download.href = url;
  download.download = filename;
  document.body.append(download);
  download.click();
  download.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

function measureSegment(group) {
  const active = group.querySelector('button[aria-pressed="true"]');
  group.style.setProperty("--indicator-x", `${active.offsetLeft}px`);
  group.style.setProperty("--indicator-width", `${active.offsetWidth}px`);
  group.classList.add("measured");
}

function setSegment(group, selected) {
  for (const button of group.querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.value === selected));
  }
  measureSegment(group);
}

function bindSegment(id, handler) {
  const group = byId(id);
  group.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (button) handler(button.dataset.value);
  });
}

function changeLanguage(language) {
  setSegment(byId("lang-switch"), applyI18n(language));
  document.querySelectorAll(".segments").forEach(measureSegment);
  renderEnvironment();
  renderJob();
  renderStep();
  renderViewerMessage();
  updateFrameReadout();
  setText(byId("play-btn"), playTimer === undefined ? "play" : "pause");
  updateOutputPlaceholder();
  updateNotice();
  drawChart();
}

function bindAction(id, errorKey, action) {
  const button = byId(id);
  button.addEventListener("click", () => void run(button, errorKey, action));
}

for (const [kind, { input, select }] of Object.entries(files)) {
  select.addEventListener("change", () => {
    showManualPath(kind);
    if (kind === "gjf") clearHeader();
    syncControls();
  });
  input.addEventListener("input", () => {
    if (kind === "gjf") clearHeader();
    syncControls();
  });
  bindAction(`browse-${kind}-btn`, "browseFailed", () => browseFile(kind));
}
for (const [key, input] of Object.entries(header)) {
  input.addEventListener("input", () => {
    changedHeader.add(key);
    headerVersion++;
    byId("backup-badge").hidden = true;
  });
}
workingInput.addEventListener("input", syncControls);
workingInput.addEventListener("change", () => void scanWorkspace());
workingInput.addEventListener("keydown", event => {
  if (event.key === "Enter") {
    if (workingInput.value.trim() === workspace) void scanWorkspace(true);
    workingInput.blur();
  }
});
bindAction("browse-work-btn", "browseFailed", () => browse("dir", workingInput, async path => {
  workingInput.value = path;
  await scanWorkspace();
}));
bindAction("browse-output-btn", "browseFailed", () => browse("dir", outputInput, path => { outputInput.value = path; }));
bindAction("browse-g16-btn", "browseFailed", () => browse("g16", g16Input, path => { g16Input.value = path; }));
bindAction("setup-browse-btn", "browseFailed", () => {
  toggleEnvironment(true);
  return browse("g16", g16Input, path => { g16Input.value = path; });
});
byId("env-pill").addEventListener("click", () => toggleEnvironment(byId("env-popover").hidden));
document.addEventListener("click", event => {
  if (!event.target.closest(".environment, #setup-browse-btn")) toggleEnvironment(false);
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !byId("env-popover").hidden) toggleEnvironment(false, true);
});
bindAction("env-save-btn", "environmentUnavailable", () => detectEnvironment(false));
bindAction("env-reset-btn", "environmentUnavailable", () => detectEnvironment(true));
bindAction("read-route-btn", "routeReadFailed", readHeader);
bindAction("save-gjf-btn", "routeSaveFailed", saveHeader);
bindAction("preview-gjf-btn", "previewFailed", () => previewMolecule("gjf"));
bindAction("preview-out-btn", "previewFailed", () => previewMolecule("out"));
bindAction("load-irc-btn", "ircFailed", loadTrajectory);
bindAction("organize-btn", "organizeFailed", organizeFiles);
bindAction("convert-btn", "convertFailed", convertOutput);
bindAction("submit-btn", "submitFailed", submitJob);
bindAction("stop-btn", "stopFailed", stopJob);
bindAction("monitor-stop-btn", "stopFailed", stopJob);
for (const format of ["png", "csv", "xyz"]) {
  bindAction(`export-${format}-btn`, "exportFailed", () => exportTrajectory(format));
}

bindSegment("mode-switch", setMode);
bindSegment("page-switch", setPage);
bindSegment("lang-switch", changeLanguage);
bindSegment("style-switch", value => {
  moleculeStyle = value;
  setSegment(byId("style-switch"), value);
  if (viewer) {
    viewer.setStyle({}, moleculeStyles[value]);
    viewer.render();
  }
});
bindSegment("background-switch", value => {
  background = value;
  setSegment(byId("background-switch"), value);
  setCanvasBackground();
});
bindSegment("unit-switch", value => {
  unit = value;
  setSegment(byId("unit-switch"), value);
  updateFrameReadout();
  drawChart();
});

byId("reset-view-btn").addEventListener("click", () => {
  viewer.zoomTo();
  const camera = viewer.getView();
  camera.splice(4, 4, 0, 0, 0, 1);
  viewer.setView(camera);
  viewer.render();
});
byId("prev-frame-btn").addEventListener("click", () => seekFrame(frameIndex - 1));
byId("next-frame-btn").addEventListener("click", () => seekFrame(frameIndex + 1));
byId("play-btn").addEventListener("click", () => {
  if (playTimer === undefined) startPlayback();
  else stopPlayback();
});
byId("play-speed").addEventListener("change", () => {
  if (playTimer === undefined) return;
  stopPlayback();
  startPlayback();
});
scrubber.addEventListener("input", () => seekFrame(Number(scrubber.value)));
follow.addEventListener("change", async () => {
  if (!follow.checked || !job.running) return;
  const id = job.job_id;
  try {
    const result = await api("/api/jobs/status");
    if (id === job.job_id && result.job_id === id && result.running) renderLiveStructure(result.latest_structure);
  } catch (error) {
    showError("statusFailed", error);
  }
});
byId("clear-console-btn").addEventListener("click", () => log.replaceChildren());
byId("auto-scroll").addEventListener("change", event => {
  if (event.target.checked) log.scrollTop = log.scrollHeight;
});

const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
document.addEventListener("pointermove", event => {
  if (reduceMotion.matches || event.pointerType === "touch") return;
  const button = event.target.closest("button");
  const surface = event.target.closest(".glass");
  for (const element of [button, surface]) {
    if (!element) continue;
    const rect = element.getBoundingClientRect();
    element.style.setProperty("--mx", `${event.clientX - rect.left}px`);
    element.style.setProperty("--my", `${event.clientY - rect.top}px`);
  }
});

const layoutObserver = new ResizeObserver(entries => {
  for (const { target } of entries) {
    if (target === chartStage) drawChart();
    else if (target.id === "viewer-3d") viewer?.resize();
    else measureSegment(target);
  }
});
layoutObserver.observe(chartStage);
layoutObserver.observe(byId("viewer-3d"));
document.querySelectorAll(".segments").forEach(group => layoutObserver.observe(group));

window.addEventListener("pagehide", () => {
  closeStream();
  stopPlayback();
});
window.addEventListener("pageshow", event => {
  if (event.persisted) void restoreJob();
});

async function restorePreferences() {
  try {
    const prefs = await api("/api/prefs");
    if (prefs.g16_path && !envInfo && !g16Input.value) g16Input.value = prefs.g16_path;
    if (prefs.last_working_dir && !workingInput.value.trim()) {
      workingInput.value = prefs.last_working_dir;
      if (!jobWorkspace) jobWorkspace = prefs.last_working_dir;
      await scanWorkspace();
    }
  } catch (error) {
    showError("prefsFailed", error);
  }
}

setMode("normal");
setPage("setup");
changeLanguage();
void restorePreferences();
void restoreJob();
void api("/api/env").then(setEnvironment).catch(error => {
  envFailed = true;
  renderEnvironment();
  showError("environmentUnavailable", error);
});
