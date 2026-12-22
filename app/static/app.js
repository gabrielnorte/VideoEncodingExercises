"use strict";

const $ = (selector) => document.querySelector(selector);
const videoFile = $("#video-file");
const imageFile = $("#image-file");
const resizeFields = [
  { name: "width", label: "Width (optional)", type: "number", min: 1, placeholder: "Keep source" },
  { name: "height", label: "Height (optional)", type: "number", min: 1, placeholder: "Keep source" },
  { name: "pixel_format", label: "Pixel format", type: "select", value: "yuv420p", options: ["yuv420p", "yuv422p", "yuv444p"] },
];
const videoActions = {
  "/video-info": { label: "Video information", fields: [] },
  "/resolution": { label: "Resize + chroma subsampling", fields: resizeFields },
  "/chroma-subsample": { label: "Change video chroma only", fields: resizeFields },
  "/package-bbb": { label: "Package video + 3 audio tracks", fields: [] },
  "/track-counter": { label: "Inspect MP4 tracks", fields: [] },
  "/macroblocks-motion-vectors": {
    label: "Visualize macroblocks + motion vectors",
    fields: [
      { name: "duration_seconds", label: "Limit duration (seconds)", type: "number", min: 1, placeholder: "Full video" },
      { name: "macroblock_size", label: "Grid size", type: "select", value: "16", options: ["8", "16", "24", "32", "48", "64"] },
    ],
  },
  "/yuv-histogram": {
    label: "Generate YUV histogram",
    fields: [
      { name: "duration_seconds", label: "Limit duration (seconds)", type: "number", min: 1, placeholder: "Full video" },
      { name: "display_mode", label: "Display mode", type: "select", value: "stack", options: ["stack", "parade", "overlay"] },
    ],
  },
  "/encode-bbb": {
    label: "Explore GOP / frame types",
    fields: [
      { name: "g", label: "GOP size (-g)", type: "number", min: 1, max: 1000, value: "60" },
      { name: "bf", label: "Max B-frames (-bf)", type: "number", min: 0, max: 16, value: "3" },
      { name: "duration_seconds", label: "Limit duration (seconds)", type: "number", min: 1, placeholder: "Full video" },
    ],
  },
  "/convert-codec": {
    label: "Convert codec",
    fields: [{ name: "codec", label: "Target codec", type: "select", value: "vp9", options: ["vp8", "vp9", "h265", "av1"] }],
  },
  "/compare-codecs": {
    label: "Compare codecs (VMAF)",
    fields: [{ name: "duration_seconds", label: "Compare first N seconds", type: "number", min: 1, value: "20" }],
  },
  "/encoding-ladder": { label: "Create HEVC 10-bit encoding ladder", fields: [] },
};

const imageActions = {
  resize: {
    endpoint: "/image/resize",
    fields: [
      { name: "width", label: "Width", type: "number", min: 1, max: 8192, value: "1280", required: true },
      { name: "height", label: "Height", type: "number", min: 1, max: 8192, value: "720", required: true },
    ],
  },
  chroma: {
    endpoint: "/image/chroma",
    fields: [{ name: "subsampling", label: "Subsampling", type: "select", value: "4:2:0", options: ["4:4:4", "4:2:2", "4:2:0"] }],
  },
  jpeg: {
    endpoint: "/jpeg/encode",
    fields: [{ name: "quality", label: "Quality (1–100)", type: "number", min: 1, max: 100, value: "50" }],
  },
  dwt: {
    endpoint: "/dwt/jpeg-battle",
    fields: [
      { name: "target_size_bytes", label: "Target encoded size (bytes)", type: "number", min: 128, max: 10485760, value: "20000", required: true },
      { name: "wavelet", label: "Wavelet", type: "select", value: "db2", options: ["db1", "db2", "db3", "db4", "haar"] },
    ],
  },
};

let lastLadder = null;
let mediaObjectUrl = null;
let imageObjectUrl = null;
let capabilities = null;

function formatHistorySize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

async function refreshHistory() {
  try {
    const response = await fetch("/processing-history");
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Could not load history");
    const entries = data.entries || [];
    const list = $("#history-list");
    const empty = $("#history-empty");
    const clear = $("#clear-history");
    list.replaceChildren();
    empty.hidden = entries.length > 0;
    clear.disabled = entries.length === 0;
    for (const entry of entries) {
      const item = document.createElement("article");
      item.className = "history-entry";
      const info = document.createElement("div");
      info.className = "history-entry-info";
      const name = document.createElement("strong");
      name.className = "history-entry-name";
      name.textContent = entry.filename;
      const meta = document.createElement("span");
      meta.className = "history-entry-meta";
      const when = new Date(entry.created_at);
      meta.textContent = `${entry.workflow} · ${formatHistorySize(entry.size_bytes)} · ${when.toLocaleString()}`;
      info.append(name, meta);
      const download = setDownloadLink(entry.download_url, entry.filename, "Download");
      download.removeAttribute("target");
      download.removeAttribute("rel");
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "history-delete";
      remove.textContent = "×";
      remove.setAttribute("aria-label", `Delete ${entry.filename}`);
      remove.addEventListener("click", async () => {
        await fetch(`/processing-history/${entry.id}`, { method: "DELETE" });
        refreshHistory();
      });
      item.append(info, download, remove);
      list.append(item);
    }
  } catch (error) {
    $("#history-empty").hidden = false;
    $("#history-empty").textContent = error.message;
  }
}

function fieldControl(field) {
  const label = document.createElement("label");
  label.textContent = field.label;
  const control = field.type === "select" ? document.createElement("select") : document.createElement("input");
  control.className = "control";
  control.name = field.name;
  control.id = `field-${field.name}`;
  if (field.type === "select") {
    for (const value of field.options) {
      const option = new Option(value, value);
      control.add(option);
    }
    control.value = field.value;
  } else {
    control.type = field.type || "text";
    for (const attribute of ["min", "max", "placeholder"]) {
      if (field[attribute] !== undefined) control.setAttribute(attribute, field[attribute]);
    }
    if (field.value !== undefined) control.value = field.value;
    control.required = Boolean(field.required);
  }
  label.append(control);
  return label;
}

function renderFields(container, fields) {
  container.replaceChildren(...fields.map(fieldControl));
}

function resetResult(title = "Ready when you are") {
  $("#result-title").textContent = title;
  $("#result-kind").textContent = "PREVIEW";
  $("#empty-state").hidden = false;
  $("#result-video").hidden = true;
  $("#result-image").hidden = true;
  $("#dwt-subbands").hidden = true;
  $("#dwt-subbands").replaceChildren();
  $("#result-controls").hidden = true;
  $("#result-controls").replaceChildren();
  $("#result-json").hidden = true;
  $("#result-meta").hidden = true;
  $("#result-meta").textContent = "";
  if (mediaObjectUrl) URL.revokeObjectURL(mediaObjectUrl);
  if (imageObjectUrl) URL.revokeObjectURL(imageObjectUrl);
  mediaObjectUrl = null;
  imageObjectUrl = null;
}

function showJSON(data, title, kind = "JSON") {
  resetResult(title);
  $("#result-kind").textContent = kind;
  $("#empty-state").hidden = true;
  $("#result-json").textContent = JSON.stringify(data, null, 2);
  $("#result-json").hidden = false;
}

function setDownloadLink(url, name, label = "Download output") {
  const link = document.createElement("a");
  link.href = url;
  link.textContent = label;
  link.download = name || "";
  link.target = "_blank";
  link.rel = "noreferrer";
  return link;
}

function showVideoBlob(blob, title, filename, metadata) {
  resetResult(title);
  $("#result-kind").textContent = "VIDEO";
  $("#empty-state").hidden = true;
  mediaObjectUrl = URL.createObjectURL(blob);
  const player = $("#result-video");
  player.src = mediaObjectUrl;
  player.hidden = false;
  const controls = $("#result-controls");
  controls.append(setDownloadLink(mediaObjectUrl, filename));
  controls.hidden = false;
  if (metadata) {
    $("#result-meta").textContent = `FFprobe: ${metadata}`;
    $("#result-meta").hidden = false;
  }
}

function showImageBlob(blob, title) {
  resetResult(title);
  $("#result-kind").textContent = "IMAGE";
  $("#empty-state").hidden = true;
  imageObjectUrl = URL.createObjectURL(blob);
  $("#result-image").src = imageObjectUrl;
  $("#result-image").hidden = false;
  const controls = $("#result-controls");
  controls.append(setDownloadLink(imageObjectUrl, "processed-image.png"));
  controls.hidden = false;
}

function showLadder(data) {
  lastLadder = data;
  $("#build-dash").disabled = false;
  showJSON(data, "HEVC encoding ladder", "LADDER");
  const controls = $("#result-controls");
  const select = document.createElement("select");
  select.className = "control";
  select.setAttribute("aria-label", "Choose ladder rendition to preview");
  for (const rendition of data.renditions || []) {
    select.add(new Option(`${rendition.name} · ${rendition.width}×${rendition.height} · ${rendition.bitrate_kbps} kb/s`, rendition.download_url));
  }
  if (select.options.length) {
    const preview = document.createElement("button");
    preview.type = "button";
    preview.className = "button secondary";
    preview.textContent = "Preview rendition";
    preview.addEventListener("click", () => {
      resetResult("Ladder rendition");
      $("#result-kind").textContent = "VIDEO";
      $("#empty-state").hidden = true;
      const player = $("#result-video");
      player.src = select.value;
      player.hidden = false;
      const resultControls = $("#result-controls");
      resultControls.append(setDownloadLink(select.value, "", "Download rendition"));
      resultControls.hidden = false;
    });
    controls.append(select, preview);
  }
  controls.hidden = false;
}

function showDwt(data) {
  showJSON({
    filename: data.filename,
    image: data.image,
    dwt: {
      wavelet: data.dwt.wavelet,
      reconstruction_mae: data.dwt.reconstruction_mae,
    },
    comparison: data.comparison,
    seminar_mini_jpeg_reference: data.seminar_mini_jpeg_reference,
  }, "DWT / JPEG comparison", "ANALYSIS");
  const subbands = $("#dwt-subbands");
  for (const [name, band] of Object.entries(data.dwt.subbands || {})) {
    const figure = document.createElement("figure");
    const image = document.createElement("img");
    image.src = `data:image/png;base64,${band.png_base64}`;
    image.alt = `${name} wavelet subband`;
    const caption = document.createElement("figcaption");
    caption.textContent = `${name} · ${band.width}×${band.height}`;
    figure.append(image, caption);
    subbands.append(figure);
  }
  subbands.hidden = false;
}

function progressStart(prefix) {
  const progress = $(`#${prefix}-progress`);
  progress.hidden = false;
  $(`#${prefix}-progress-label`).textContent = "Uploading…";
  $(`#${prefix}-progress-value`).textContent = "0%";
  const bar = $(`#${prefix}-progress-bar`);
  bar.classList.remove("indeterminate");
  bar.style.width = "0%";
}

function progressUploading(prefix, event) {
  if (!event.lengthComputable) return;
  const percent = Math.round((event.loaded / event.total) * 100);
  $(`#${prefix}-progress-label`).textContent = "Uploading…";
  $(`#${prefix}-progress-value`).textContent = `${percent}%`;
  $(`#${prefix}-progress-bar`).style.width = `${percent}%`;
}

function progressProcessing(prefix) {
  $(`#${prefix}-progress-label`).textContent = "Upload complete · processing…";
  $(`#${prefix}-progress-value`).textContent = "";
  const bar = $(`#${prefix}-progress-bar`);
  bar.style.width = "";
  bar.classList.add("indeterminate");
}

function progressDone(prefix) {
  $(`#${prefix}-progress`).hidden = true;
  $(`#${prefix}-progress-bar`).classList.remove("indeterminate");
}

function showError(prefix, message) {
  const element = $(`#${prefix}-error`);
  element.textContent = message;
  element.hidden = false;
}

function clearError(prefix) {
  const element = $(`#${prefix}-error`);
  element.textContent = "";
  element.hidden = true;
}

async function responseError(blob, status) {
  const text = await blob.text();
  try {
    const data = JSON.parse(text);
    const detail = data.detail;
    return `${status}: ${typeof detail === "string" ? detail : JSON.stringify(detail || data)}`;
  } catch {
    return `${status}: ${text || "Request failed"}`;
  }
}

function postUpload(prefix, endpoint, formData, title, expected = "auto") {
  clearError(prefix);
  resetResult("Processing…");
  progressStart(prefix);
  const xhr = new XMLHttpRequest();
  xhr.open("POST", endpoint);
  xhr.responseType = "blob";
  xhr.upload.addEventListener("progress", (event) => progressUploading(prefix, event));
  xhr.upload.addEventListener("load", () => progressProcessing(prefix));
  xhr.addEventListener("load", async () => {
    progressDone(prefix);
    const contentType = xhr.getResponseHeader("content-type") || "";
    if (xhr.status < 200 || xhr.status >= 300) {
      showError(prefix, await responseError(xhr.response, xhr.status));
      resetResult("Request failed");
      return;
    }
    refreshHistory();
    try {
      if (contentType.includes("application/json") || contentType.includes("text/json")) {
        const data = JSON.parse(await xhr.response.text());
        if (endpoint === "/encoding-ladder") {
          showLadder(data);
          return;
        }
        if (endpoint === "/dwt/jpeg-battle") {
          showDwt(data);
          return;
        }
        showJSON(data, title);
        if (data.encoded_video_url) {
          const url = data.encoded_video_url;
          $("#result-video").src = url;
          $("#result-video").hidden = false;
          $("#empty-state").hidden = true;
          $("#result-kind").textContent = "VIDEO";
          $("#result-controls").append(setDownloadLink(url, "encoded-video.mp4"));
          $("#result-controls").hidden = false;
        }
        if (data.results && endpoint === "/compare-codecs") {
          $("#result-kind").textContent = "VMAF";
        }
        return;
      }
      if (contentType.startsWith("image/") || expected === "image") {
        showImageBlob(xhr.response, title);
        return;
      }
      const disposition = xhr.getResponseHeader("content-disposition") || "";
      const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] || "processed-video";
      showVideoBlob(xhr.response, title, filename, xhr.getResponseHeader("x-ffprobe-json"));
    } catch (error) {
      showError(prefix, `Could not read the API response: ${error.message}`);
    }
  });
  xhr.addEventListener("error", () => {
    progressDone(prefix);
    showError(prefix, "Could not reach the API. Check that the server is running and try again.");
    resetResult("Connection failed");
  });
  xhr.send(formData);
}

function refreshVideoAction() {
  const action = $("#video-action").value;
  renderFields($("#video-fields"), videoActions[action].fields);
  const codecSelect = $("#field-codec");
  if (codecSelect && capabilities) {
    for (const option of codecSelect.options) option.disabled = !capabilities.optional_for_s3?.[option.value];
  }
}

function refreshImageAction() {
  renderFields($("#image-fields"), imageActions[$("#image-action").value].fields);
}

$("#video-action").replaceChildren(...Object.entries(videoActions).map(([route, action]) => new Option(action.label, route)));
refreshVideoAction();
refreshImageAction();
$("#video-action").addEventListener("change", refreshVideoAction);
$("#image-action").addEventListener("change", refreshImageAction);

for (const [tabId, panelId, otherTabId, otherPanelId] of [
  ["video-tab", "video-panel", "image-tab", "image-panel"],
  ["image-tab", "image-panel", "video-tab", "video-panel"],
]) {
  $(`#${tabId}`).addEventListener("click", () => {
    for (const [id, panel] of [
      ["video-tab", "video-panel"],
      ["image-tab", "image-panel"],
      ["history-tab", "history-panel"],
    ]) {
      const active = id === tabId;
      $(`#${id}`).classList.toggle("active", active);
      $(`#${id}`).setAttribute("aria-selected", String(active));
      $(`#${panel}`).hidden = !active;
    }
  });
}

for (const [tabId, panelId] of [
  ["history-tab", "history-panel"],
]) {
  $(`#${tabId}`).addEventListener("click", () => {
    for (const [id, panel] of [
      ["video-tab", "video-panel"],
      ["image-tab", "image-panel"],
      ["history-tab", "history-panel"],
    ]) {
      const active = id === tabId;
      $(`#${id}`).classList.toggle("active", active);
      $(`#${id}`).setAttribute("aria-selected", String(active));
      $(`#${panel}`).hidden = !active;
    }
    refreshHistory();
  });
}

function bindDropzone(input, filenameElement, prefix) {
  const dropzone = input.closest(".dropzone");
  input.addEventListener("change", () => {
    filenameElement.textContent = input.files[0]?.name || `No ${prefix} selected`;
    if (prefix === "video" && input.files[0]) {
      resetResult("Source video preview");
      $("#empty-state").hidden = true;
      mediaObjectUrl = URL.createObjectURL(input.files[0]);
      $("#result-video").src = mediaObjectUrl;
      $("#result-video").hidden = false;
      $("#result-kind").textContent = "SOURCE";
    }
  });
  for (const eventName of ["dragenter", "dragover"]) {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.add("drag-over");
    });
  }
  for (const eventName of ["dragleave", "drop"]) {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("drag-over");
    });
  }
  dropzone.addEventListener("drop", (event) => {
    if (event.dataTransfer.files.length) {
      input.files = event.dataTransfer.files;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }
  });
}

bindDropzone(videoFile, $("#video-filename"), "video");
bindDropzone(imageFile, $("#image-filename"), "image");

function addFormFields(formData, container) {
  for (const control of container.querySelectorAll("[name]")) {
    if (control.value !== "") formData.append(control.name, control.value);
  }
}

$("#video-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!videoFile.files[0]) return;
  const endpoint = $("#video-action").value;
  const data = new FormData();
  data.append("file", videoFile.files[0]);
  addFormFields(data, $("#video-fields"));
  postUpload("video", endpoint, data, videoActions[endpoint].label);
});

$("#image-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!imageFile.files[0]) return;
  const action = imageActions[$("#image-action").value];
  const data = new FormData();
  data.append("file", imageFile.files[0]);
  addFormFields(data, $("#image-fields"));
  postUpload("image", action.endpoint, data, videoActions[action.endpoint]?.label || $("#image-action option:checked").textContent, action.endpoint.startsWith("/image/") ? "image" : "json");
});

$("#build-dash").addEventListener("click", async () => {
  if (!lastLadder) return;
  clearError("video");
  $("#build-dash").disabled = true;
  $("#video-progress").hidden = false;
  $("#video-progress-label").textContent = "Packaging DASH streams…";
  $("#video-progress-value").textContent = "";
  $("#video-progress-bar").classList.add("indeterminate");
  try {
    const response = await fetch("/encoding-ladder/dash", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(lastLadder),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
    lastDASH = data;
    showJSON(data, "DASH package ready", "DASH");
    const controls = $("#result-controls");
    const playerLink = setDownloadLink(data.player_url, "", "Open adaptive DASH player");
    playerLink.target = "_blank";
    playerLink.removeAttribute("download");
    controls.append(playerLink, setDownloadLink(data.manifest_url, "manifest.mpd", "Open manifest"));
    controls.lastChild.removeAttribute("download");
    controls.hidden = false;
  } catch (error) {
    showError("video", error.message);
  } finally {
    $("#video-progress").hidden = true;
    $("#video-progress-bar").classList.remove("indeterminate");
    $("#build-dash").disabled = !lastLadder;
  }
});

$("#color-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const body = Object.fromEntries([...form.entries()].map(([key, value]) => [key, Number(value)]));
  resetResult("Converting pixel…");
  try {
    const response = await fetch("/color/rgb-to-yuv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
    showJSON(data, "RGB → YUV result", "COLOR");
  } catch (error) {
    $("#result-title").textContent = "Conversion failed";
    $("#result-json").textContent = error.message;
    $("#result-json").hidden = false;
    $("#empty-state").hidden = true;
  }
});

async function loadStatus() {
  const pill = $("#api-status");
  try {
    const response = await fetch("/health");
    if (!response.ok) throw new Error("API unavailable");
    pill.classList.add("online");
    pill.classList.remove("offline");
    pill.lastChild.textContent = " API online";
  } catch {
    pill.classList.add("offline");
    pill.classList.remove("online");
    pill.lastChild.textContent = " API unavailable";
  }
}

async function loadVersion() {
  const target = $("#ffmpeg-version");
  try {
    const response = await fetch("/ffmpeg/version");
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "FFmpeg service unavailable");
    target.textContent = `${data.version} · ${data.backend}${data.service_url ? ` · ${data.service_url}` : ""}`;
    target.title = target.textContent;
  } catch (error) {
    target.textContent = error.message;
  }
}

async function loadCapabilities() {
  const target = $("#capability-summary");
  try {
    const response = await fetch("/video-capabilities");
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Could not load capabilities");
    capabilities = data;
    const available = Object.entries(data.optional_for_s3 || {}).filter(([, enabled]) => enabled).map(([name]) => name);
    target.textContent = `${data.version} · Optional: ${available.join(", ") || "none available"}`;
    target.title = JSON.stringify(data, null, 2);
    refreshVideoAction();
  } catch (error) {
    target.textContent = error.message;
  }
}

$("#refresh-version").addEventListener("click", loadVersion);
$("#refresh-capabilities").addEventListener("click", loadCapabilities);
$("#clear-history").addEventListener("click", async () => {
  await fetch("/processing-history", { method: "DELETE" });
  refreshHistory();
});
loadStatus();
loadVersion();
loadCapabilities();
refreshHistory();
