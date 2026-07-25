const THEME_KEY = "theme-preference";

// Path data mirrors app/icons.py — Material Symbols (outlined), 24px/960 grid.
const ICON_PATHS = {
  light_mode: "M480-360q50 0 85-35t35-85q0-50-35-85t-85-35q-50 0-85 35t-35 85q0 50 35 85t85 35Zm0 80q-83 0-141.5-58.5T280-480q0-83 58.5-141.5T480-680q83 0 141.5 58.5T680-480q0 83-58.5 141.5T480-280ZM200-440H40v-80h160v80Zm720 0H760v-80h160v80ZM440-760v-160h80v160h-80Zm0 720v-160h80v160h-80ZM256-650l-101-97 57-59 96 100-52 56Zm492 496-97-101 53-55 101 97-57 59Zm-98-550 97-101 59 57-100 96-56-52ZM154-212l101-97 55 53-97 101-59-57Zm326-268Z",
  dark_mode: "M480-120q-150 0-255-105T120-480q0-150 105-255t255-105q14 0 27.5 1t26.5 3q-41 29-65.5 75.5T444-660q0 90 63 153t153 63q55 0 101-24.5t75-65.5q2 13 3 26.5t1 27.5q0 150-105 255T480-120Zm0-80q88 0 158-48.5T740-375q-20 5-40 8t-40 3q-123 0-209.5-86.5T364-660q0-20 3-40t8-40q-78 32-126.5 102T200-480q0 116 82 198t198 82Zm-10-270Z",
  brightness_auto: "M312-320h64l32-92h146l32 92h62L512-680h-64L312-320Zm114-144 52-150h4l52 150H426Zm54 436L346-160H160v-186L28-480l132-134v-186h186l134-132 134 132h186v186l132 134-132 134v186H614L480-28Zm0-112 100-100h140v-140l100-100-100-100v-140H580L480-820 380-720H240v140L140-480l100 100v140h140l100 100Zm0-340Z",
  close: "m256-200-56-56 224-224-224-224 56-56 224 224 224-224 56 56-224 224 224 224-56 56-224-224-224 224Z",
};

function iconMarkup(name, size = 24) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 -960 960 960" fill="currentColor" aria-hidden="true" focusable="false"><path d="${ICON_PATHS[name]}"/></svg>`;
}

function getStoredTheme() {
  return localStorage.getItem(THEME_KEY); // "light" | "dark" | null (null = system)
}

function updateThemeToggleLabel() {
  const btn = document.getElementById("theme-toggle-btn");
  if (!btn) return;
  const stored = getStoredTheme();
  const iconName = stored === "light" ? "light_mode" : stored === "dark" ? "dark_mode" : "brightness_auto";
  btn.innerHTML = iconMarkup(iconName);
}

function applyTheme(theme) {
  if (theme === "light" || theme === "dark") {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_KEY, theme);
  } else {
    document.documentElement.removeAttribute("data-theme");
    localStorage.removeItem(THEME_KEY);
  }
  updateThemeToggleLabel();
}

document.getElementById("theme-toggle-btn")?.addEventListener("click", () => {
  const stored = getStoredTheme();
  const next = stored === null ? "light" : stored === "light" ? "dark" : null;
  applyTheme(next);
});

updateThemeToggleLabel();

function wireRowControls(row) {
  row.querySelector(".remove-row").addEventListener("click", () => row.remove());
  row.querySelector(".move-up").addEventListener("click", () => {
    const prev = row.previousElementSibling;
    if (prev) row.parentElement.insertBefore(row, prev);
  });
  row.querySelector(".move-down").addEventListener("click", () => {
    const next = row.nextElementSibling;
    if (next) row.parentElement.insertBefore(next, row);
  });
}

function addIngredientRow(data) {
  data = data || {};
  const tbody = document.getElementById("ingredients-body");
  const row = document.createElement("tr");
  row.className = "ingredient-row";
  row.innerHTML = `
    <td><input type="number" step="any" class="ing-qty"></td>
    <td><input type="text" class="ing-unit"></td>
    <td><input type="text" class="ing-name"></td>
    <td><input type="text" class="ing-note"></td>
    <td class="row-controls">
      <button type="button" class="move-up">↑</button>
      <button type="button" class="move-down">↓</button>
      <button type="button" class="remove-row">${iconMarkup("close", 16)}</button>
    </td>
  `;
  row.querySelector(".ing-qty").value = data.quantity ?? "";
  row.querySelector(".ing-unit").value = data.unit ?? "";
  row.querySelector(".ing-name").value = data.name ?? "";
  row.querySelector(".ing-note").value = data.note ?? "";
  wireRowControls(row);
  tbody.appendChild(row);
}

function addStepRow(text) {
  const list = document.getElementById("steps-list");
  const li = document.createElement("li");
  li.className = "step-row";
  li.innerHTML = `
    <textarea class="step-text" rows="2"></textarea>
    <div class="row-controls">
      <button type="button" class="move-up">↑</button>
      <button type="button" class="move-down">↓</button>
      <button type="button" class="remove-row">${iconMarkup("close", 16)}</button>
    </div>
  `;
  li.querySelector(".step-text").value = text || "";
  wireRowControls(li);
  list.appendChild(li);
}

function getSourcePhotos() {
  return JSON.parse(document.getElementById("f-source-photos").value || "[]");
}

function setSourcePhotos(paths) {
  document.getElementById("f-source-photos").value = JSON.stringify(paths);
  renderThumbnails(paths);
}

function renderThumbnails(paths) {
  const container = document.getElementById("source-photos-thumbs");
  if (!container) return;
  container.innerHTML = "";
  (paths || []).forEach((path) => {
    const url = "/photos/" + path.split("/").pop();

    const wrapper = document.createElement("div");
    wrapper.className = "source-thumb-wrapper";

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "thumb-remove-btn";
    removeBtn.innerHTML = iconMarkup("close", 14);
    removeBtn.setAttribute("aria-label", "Remove photo");
    removeBtn.addEventListener("click", () => {
      setSourcePhotos(getSourcePhotos().filter((p) => p !== path));
    });

    const link = document.createElement("a");
    link.href = url;
    link.target = "_blank";
    const img = document.createElement("img");
    img.src = url;
    img.className = "source-thumb";
    link.appendChild(img);

    const imgWrapper = document.createElement("div");
    imgWrapper.className = "source-thumb-img-wrapper";
    imgWrapper.appendChild(link);
    imgWrapper.appendChild(removeBtn);
    wrapper.appendChild(imgWrapper);

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "thumb-select-btn";
    btn.textContent = "Set as thumbnail";
    btn.addEventListener("click", () => {
      const recipeIdRaw = document.getElementById("f-recipe-id").value;
      const targetId = recipeIdRaw ? parseInt(recipeIdRaw, 10) : null;
      openCropModal(path, "recipe_thumbnail", targetId, (newPath) => {
        document.getElementById("f-thumbnail").value = newPath;
        renderThumbnailPreview();
      });
    });
    wrapper.appendChild(btn);

    container.appendChild(wrapper);
  });
}

document.getElementById("add-photo-input")?.addEventListener("change", async (event) => {
  const files = Array.from(event.target.files || []);
  event.target.value = "";
  if (files.length === 0) return;

  const status = document.getElementById("photo-upload-status");
  status?.classList.remove("hidden");

  try {
    for (const file of files) {
      const formData = new FormData();
      formData.append("photo", file);
      const resp = await fetch("/api/photos/upload", { method: "POST", body: formData });
      const data = await resp.json();
      if (!resp.ok) {
        alert(data.detail || "Could not upload that photo.");
        continue;
      }
      setSourcePhotos([...getSourcePhotos(), data.path]);
    }
  } finally {
    status?.classList.add("hidden");
  }
});

function renderThumbnailPreview() {
  const wrapper = document.getElementById("thumbnail-preview-wrapper");
  if (!wrapper) return;
  const thumbnail = document.getElementById("f-thumbnail")?.value || "";
  wrapper.innerHTML = "";
  if (!thumbnail) return;
  const label = document.createElement("div");
  label.className = "hint";
  label.textContent = "Current thumbnail:";
  wrapper.appendChild(label);
  const img = document.createElement("img");
  img.src = "/photos/" + thumbnail.split("/").pop();
  img.className = "source-thumb";
  wrapper.appendChild(img);
}

// onChange, if given, fires only on a user click (not when setStarRating is called
// programmatically elsewhere, e.g. populateForm or a caller reverting a failed save) --
// it's called as onChange(nextValue, previousValue).
function wireStarRating(containerId, onChange) {
  const container = document.getElementById(containerId);
  if (!container) return;
  container.querySelectorAll(".star").forEach((star) => {
    star.addEventListener("click", () => {
      const value = parseInt(star.dataset.star, 10);
      const current = container.dataset.value ? parseInt(container.dataset.value, 10) : null;
      const nextValue = current === value ? null : value;
      setStarRating(container, nextValue);
      if (container.classList.contains("auto-submit")) {
        container.closest("form")?.requestSubmit();
      }
      onChange?.(nextValue, current);
    });
  });
}

function setStarRating(container, value) {
  container.dataset.value = value == null ? "" : String(value);
  container.querySelectorAll(".star").forEach((star) => {
    star.classList.toggle("filled", value != null && parseInt(star.dataset.star, 10) <= value);
  });
  // Some star-rating widgets (e.g. the recipes-list minimum-rating filter) carry their
  // value in a plain hidden form field rather than being read out via serializeForm().
  const hiddenInput = container.querySelector('input[type="hidden"]');
  if (hiddenInput) hiddenInput.value = value == null ? "" : String(value);
}

// A single-thumb 1-5 effort slider. The thumb always sits *somewhere* (there's no
// "no thumb" state for a native range input), so "unset" is tracked separately via
// container.dataset.value ("" when unrated) and an `.unset` class that mutes the track
// until the user actually drags/taps it or a value is loaded in. "input" fires
// continuously while dragging (live label only); "change" fires once on release/tap,
// which is when the value is committed via onChange(nextValue, previousValue).
function wireEffortSlider(containerId, onChange) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const input = container.querySelector(".effort-slider-input");
  const clearBtn = container.querySelector(".effort-slider-clear");
  if (!input) return;

  input.addEventListener("input", () => {
    container.classList.remove("unset");
    updateEffortSliderLabel(container, parseInt(input.value, 10));
  });

  input.addEventListener("change", () => {
    const value = parseInt(input.value, 10);
    const current = container.dataset.value ? parseInt(container.dataset.value, 10) : null;
    setEffortSlider(container, value);
    onChange?.(value, current);
  });

  clearBtn?.addEventListener("click", () => {
    const current = container.dataset.value ? parseInt(container.dataset.value, 10) : null;
    setEffortSlider(container, null);
    onChange?.(null, current);
  });
}

function updateEffortSliderLabel(container, value) {
  const label = container.querySelector(".range-value-label");
  if (label) label.textContent = value == null ? "Not rated" : EFFORT_RANGE_LABELS[value] || value;
}

function setEffortSlider(container, value) {
  const input = container.querySelector(".effort-slider-input");
  const clearBtn = container.querySelector(".effort-slider-clear");
  container.dataset.value = value == null ? "" : String(value);
  container.classList.toggle("unset", value == null);
  if (input) input.value = value == null ? "3" : String(value);
  if (clearBtn) clearBtn.hidden = value == null;
  updateEffortSliderLabel(container, value);
}

wireStarRating("f-overall-rating");
wireStarRating("f-taste-rating");
wireStarRating("filter-rating-stars");
wireEffortSlider("f-effort-rating");

function setDietChipState(chip, state) {
  chip.dataset.state = state;
  chip.classList.toggle("active", state !== "none");
  chip.classList.toggle("modified", state === "modified");
  chip.textContent = state === "modified" ? `${chip.dataset.label} (if modified)` : chip.dataset.label;
}

document.querySelectorAll("#f-diets .diet-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const next = { none: "compatible", compatible: "modified", modified: "none" }[chip.dataset.state];
    setDietChipState(chip, next);
  });
});

function populateForm(data) {
  data = data || {};
  document.getElementById("f-title").value = data.title || "";
  document.getElementById("f-servings").value = data.servings ?? "";
  document.getElementById("f-page-number").value = data.page_number ?? "";
  document.getElementById("f-cook-time").value = data.cook_time_minutes ?? "";
  document.getElementById("f-cookbook-id").value = data.cookbook_id ?? "";
  document.getElementById("f-tags").value = (data.tags || data.suggested_tags || []).join(", ");
  document.getElementById("f-notes").value = data.notes || "";
  document.getElementById("f-cooked").checked = !!data.cooked;
  document.getElementById("f-recipe-id").value = data.id || "";
  document.getElementById("f-source-photos").value = JSON.stringify(data.source_photos || []);
  document.getElementById("f-thumbnail").value = data.thumbnail || "";
  renderThumbnails(data.source_photos || []);
  renderThumbnailPreview();
  setStarRating(document.getElementById("f-overall-rating"), data.overall_rating ?? null);
  setStarRating(document.getElementById("f-taste-rating"), data.taste_rating ?? null);
  setEffortSlider(document.getElementById("f-effort-rating"), data.effort_rating ?? null);

  const dietsBySlug = new Map((data.diets || []).map((d) => [d.diet, d]));
  document.querySelectorAll("#f-diets .diet-chip").forEach((chip) => {
    const entry = dietsBySlug.get(chip.dataset.diet);
    setDietChipState(chip, entry ? (entry.modified ? "modified" : "compatible") : "none");
  });

  const ingredientsBody = document.getElementById("ingredients-body");
  ingredientsBody.innerHTML = "";
  const ingredients = data.ingredients || [];
  ingredients.forEach(addIngredientRow);
  if (ingredients.length === 0) addIngredientRow();

  const stepsList = document.getElementById("steps-list");
  stepsList.innerHTML = "";
  const steps = data.steps || [];
  steps.forEach(addStepRow);
  if (steps.length === 0) addStepRow("");
}

function serializeForm() {
  const toFloat = (v) => (v === "" ? null : parseFloat(v));
  const toInt = (v) => (v === "" ? null : parseInt(v, 10));

  const ingredients = Array.from(document.querySelectorAll("#ingredients-body .ingredient-row"))
    .map((row) => ({
      quantity: toFloat(row.querySelector(".ing-qty").value),
      unit: row.querySelector(".ing-unit").value.trim() || null,
      name: row.querySelector(".ing-name").value.trim(),
      note: row.querySelector(".ing-note").value.trim() || null,
    }))
    .filter((ingredient) => ingredient.name);

  const steps = Array.from(document.querySelectorAll("#steps-list .step-text"))
    .map((el) => el.value.trim())
    .filter(Boolean);

  const tags = document
    .getElementById("f-tags")
    .value.split(",")
    .map((t) => t.trim())
    .filter(Boolean);

  const cookbookRaw = document.getElementById("f-cookbook-id").value;
  const ratingValue = (containerId) => {
    const container = document.getElementById(containerId);
    return container && container.dataset.value ? parseInt(container.dataset.value, 10) : null;
  };

  const diets = Array.from(document.querySelectorAll("#f-diets .diet-chip"))
    .filter((chip) => chip.dataset.state !== "none")
    .map((chip) => ({ diet: chip.dataset.diet, modified: chip.dataset.state === "modified" }));

  return {
    title: document.getElementById("f-title").value.trim(),
    servings: toInt(document.getElementById("f-servings").value),
    page_number: toInt(document.getElementById("f-page-number").value),
    cook_time_minutes: toInt(document.getElementById("f-cook-time").value),
    cookbook_id: cookbookRaw === "" ? null : parseInt(cookbookRaw, 10),
    notes: document.getElementById("f-notes").value.trim() || null,
    cooked: document.getElementById("f-cooked").checked,
    tags: tags,
    ingredients: ingredients,
    steps: steps,
    source_photos: JSON.parse(document.getElementById("f-source-photos").value || "[]"),
    thumbnail: document.getElementById("f-thumbnail").value || null,
    overall_rating: ratingValue("f-overall-rating"),
    taste_rating: ratingValue("f-taste-rating"),
    effort_rating: ratingValue("f-effort-rating"),
    diets: diets,
  };
}

async function handleSave() {
  const payload = serializeForm();
  if (!payload.title) {
    alert("Title is required.");
    return;
  }
  const recipeId = document.getElementById("f-recipe-id").value;
  const url = recipeId ? `/api/recipes/${recipeId}` : "/api/recipes";
  const method = recipeId ? "PUT" : "POST";
  const resp = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    alert("Could not save the recipe. Please try again.");
    return;
  }
  const data = await resp.json();
  window.location.href = `/recipes/${data.id}/edit`;
}

// --- Continuous multi-recipe scan capture -------------------------------
//
// Flow: tap "Start scanning" opens the camera (needs a real user gesture --
// browsers won't let us auto-open it on page load). Each photo taken adds to
// the *current* recipe's group and shows three choices:
//   - Next image:  another page of this same recipe -> reopen camera
//   - Next recipe: this recipe's photos are done -> fire off /api/scan in
//     the background (not awaited) and reopen the camera for a fresh group
//   - Done:        same as "Next recipe" but ends the capture session and
//     shows the queue of scanned recipes to review/save
//
// Scanning never blocks capturing: each group is queued and processed
// independently, so the user can keep taking photos while earlier groups
// are still being sent to Claude.

let currentGroupPhotos = [];
let scanQueue = [];
let queueIdCounter = 0;
let activeQueueItemId = null;

function openCamera() {
  document.getElementById("photo-input")?.click();
}

function renderCurrentGroupStrip() {
  const strip = document.getElementById("current-group-strip");
  if (!strip) return;
  strip.innerHTML = "";
  currentGroupPhotos.forEach((file, index) => {
    const wrapper = document.createElement("div");
    wrapper.className = "thumb";
    const img = document.createElement("img");
    img.src = URL.createObjectURL(file);
    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.innerHTML = iconMarkup("close", 14);
    removeBtn.addEventListener("click", () => {
      currentGroupPhotos.splice(index, 1);
      renderCurrentGroupStrip();
      if (currentGroupPhotos.length === 0) {
        document.getElementById("start-scan-prompt")?.classList.remove("hidden");
        document.getElementById("capture-in-progress")?.classList.add("hidden");
      }
    });
    wrapper.appendChild(img);
    wrapper.appendChild(removeBtn);
    strip.appendChild(wrapper);
  });
}

document.getElementById("start-scan-btn")?.addEventListener("click", openCamera);
document.getElementById("scan-more-btn")?.addEventListener("click", openCamera);

document.getElementById("photo-input")?.addEventListener("change", (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return; // camera cancelled
  currentGroupPhotos.push(file);
  renderCurrentGroupStrip();
  document.getElementById("queue-section")?.classList.add("hidden");
  document.getElementById("start-scan-prompt")?.classList.add("hidden");
  document.getElementById("capture-in-progress")?.classList.remove("hidden");
  document.getElementById("capture-section")?.classList.remove("hidden");
});

document.getElementById("next-image-btn")?.addEventListener("click", openCamera);

function queueLabel(item) {
  if (item.status === "processing") return "Processing…";
  if (item.status === "error") return `Failed: ${item.errorMessage}`;
  if (item.status === "saved") return `${item.parsed?.title || "Saved recipe"} — saved`;
  return item.parsed?.title || "Untitled recipe";
}

function renderQueueList() {
  const list = document.getElementById("queue-list");
  if (!list) return;
  list.innerHTML = "";
  scanQueue.forEach((item) => {
    const li = document.createElement("li");
    li.className = `scan-queue-item scan-queue-item-${item.status}`;

    const thumb = document.createElement("img");
    thumb.className = "scan-queue-thumb";
    thumb.src = item.thumbUrl;
    li.appendChild(thumb);

    const label = document.createElement("span");
    label.className = "scan-queue-label";
    label.textContent = queueLabel(item);
    li.appendChild(label);

    if (item.status === "ready" || item.status === "error") {
      const reviewBtn = document.createElement("button");
      reviewBtn.type = "button";
      reviewBtn.className = "btn-secondary";
      reviewBtn.textContent = item.status === "error" ? "Enter manually" : "Review";
      reviewBtn.addEventListener("click", () => openReviewForItem(item.id));
      li.appendChild(reviewBtn);
    }

    list.appendChild(li);
  });

  const hint = document.getElementById("queue-hint");
  if (hint) {
    const pending = scanQueue.filter((i) => i.status !== "saved").length;
    hint.textContent = scanQueue.length === 0
      ? "No recipes scanned yet."
      : pending === 0
        ? "All scanned recipes have been saved."
        : `${pending} recipe${pending === 1 ? "" : "s"} waiting for review.`;
  }
}

function finalizeCurrentGroup({ continueCapturing }) {
  if (currentGroupPhotos.length > 0) {
    const photos = currentGroupPhotos;
    currentGroupPhotos = [];
    renderCurrentGroupStrip();

    const queueId = ++queueIdCounter;
    scanQueue.push({
      id: queueId,
      thumbUrl: URL.createObjectURL(photos[0]),
      status: "processing",
      parsed: null,
      sourcePhotos: null,
      errorMessage: null,
      cookbookId: window.DEFAULT_COOKBOOK_ID ?? null,
    });

    const formData = new FormData();
    photos.forEach((file) => formData.append("photos", file));
    fetch("/api/scan", { method: "POST", body: formData })
      .then(async (resp) => {
        const data = await resp.json();
        const item = scanQueue.find((q) => q.id === queueId);
        if (!item) return;
        if (!resp.ok) {
          item.status = "error";
          item.errorMessage = data.detail || "Scan failed.";
          item.sourcePhotos = data.source_photos || [];
        } else {
          item.status = "ready";
          item.parsed = data.parsed;
          item.sourcePhotos = data.source_photos;
        }
        renderQueueList();
      })
      .catch(() => {
        const item = scanQueue.find((q) => q.id === queueId);
        if (!item) return;
        item.status = "error";
        item.errorMessage = "Could not reach the server.";
        renderQueueList();
      });
  }

  renderQueueList();
  if (continueCapturing) {
    document.getElementById("start-scan-prompt")?.classList.remove("hidden");
    document.getElementById("capture-in-progress")?.classList.add("hidden");
    openCamera();
  } else {
    document.getElementById("capture-section")?.classList.add("hidden");
    document.getElementById("queue-section")?.classList.remove("hidden");
  }
}

document.getElementById("next-recipe-btn")?.addEventListener("click", () => {
  finalizeCurrentGroup({ continueCapturing: true });
});

document.getElementById("done-scanning-btn")?.addEventListener("click", () => {
  finalizeCurrentGroup({ continueCapturing: false });
});

function openReviewForItem(id) {
  const item = scanQueue.find((q) => q.id === id);
  if (!item) return;
  activeQueueItemId = id;
  document.getElementById("queue-section")?.classList.add("hidden");
  document.getElementById("review-section")?.classList.remove("hidden");
  populateForm({
    ...(item.parsed || {}),
    source_photos: item.sourcePhotos || [],
    cookbook_id: item.cookbookId ?? (window.DEFAULT_COOKBOOK_ID ?? null),
  });
}

function backToQueue() {
  document.getElementById("review-section")?.classList.add("hidden");
  document.getElementById("queue-section")?.classList.remove("hidden");
  activeQueueItemId = null;
  renderQueueList();
}

document.getElementById("save-review-btn")?.addEventListener("click", async () => {
  const payload = serializeForm();
  if (!payload.title) {
    alert("Title is required.");
    return;
  }
  const resp = await fetch("/api/recipes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    alert("Could not save the recipe. Please try again.");
    return;
  }
  const item = scanQueue.find((q) => q.id === activeQueueItemId);
  if (item) item.status = "saved";
  showToast(`Saved "${payload.title}".`);
  backToQueue();
});

document.getElementById("back-to-queue-btn")?.addEventListener("click", backToQueue);

window.addEventListener("beforeunload", (event) => {
  const hasPending = scanQueue.some((item) => item.status !== "saved");
  if (hasPending) {
    event.preventDefault();
    event.returnValue = "";
  }
});

document.getElementById("add-ingredient-btn")?.addEventListener("click", () => addIngredientRow());
document.getElementById("add-step-btn")?.addEventListener("click", () => addStepRow(""));
document.getElementById("save-btn")?.addEventListener("click", handleSave);

document.addEventListener("DOMContentLoaded", () => {
  const initialDataEl = document.getElementById("initial-data");
  if (initialDataEl) {
    populateForm(JSON.parse(initialDataEl.textContent || "{}"));
  }
});

function prepareSearchForm(form) {
  const field = document.getElementById("search-field").value;
  const text = document.getElementById("search-text").value.trim();
  document.getElementById("hidden-q").value = field === "q" ? text : "";
  document.getElementById("hidden-ingredient").value = field === "ingredient" ? text : "";
  return true;
}

document.querySelectorAll(".filter-dropdown").forEach((dropdown) => {
  const btn = dropdown.querySelector(".filter-dropdown-btn");
  const menu = dropdown.querySelector(".filter-dropdown-menu");
  btn?.addEventListener("click", (event) => {
    event.stopPropagation();
    const isOpen = !menu.classList.contains("hidden");
    document.querySelectorAll(".filter-dropdown-menu").forEach((m) => m.classList.add("hidden"));
    if (!isOpen) menu.classList.remove("hidden");
  });
  menu?.addEventListener("click", (event) => event.stopPropagation());
});

document.addEventListener("click", () => {
  document.querySelectorAll(".filter-dropdown-menu").forEach((m) => m.classList.add("hidden"));
});

document.querySelectorAll(".filter-clear-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const form = btn.closest("form");
    (btn.dataset.clear || "").split(",").filter(Boolean).forEach((name) => {
      const field = form.elements.namedItem(name);
      if (field) field.value = "";
    });
    (btn.dataset.clearCheckboxes || "").split(",").filter(Boolean).forEach((name) => {
      form.querySelectorAll(`input[type="checkbox"][name="${name}"]`).forEach((cb) => {
        cb.checked = false;
      });
    });
    // requestSubmit() (not submit()) so the form's onsubmit/prepareSearchForm still
    // runs and syncs the hidden q/ingredient fields before navigating.
    form.requestSubmit();
  });
});

document.querySelectorAll(".auto-submit").forEach((el) => {
  el.addEventListener("change", () => el.form.requestSubmit());
});

// Free-text search fields auto-submit too, but debounced -- submitting on every
// keystroke would reload the page mid-word, so wait for a short pause in typing instead.
// The submit is a full page navigation, which drops focus -- so remember that this field
// had it, and restore focus (cursor at the end) once the reloaded page comes back up.
document.querySelectorAll(".debounce-submit").forEach((el) => {
  let timer = null;
  el.addEventListener("input", () => {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => {
      sessionStorage.setItem("refocus-field", el.id);
      el.form.requestSubmit();
    }, 400);
  });
});

(() => {
  const refocusId = sessionStorage.getItem("refocus-field");
  if (!refocusId) return;
  sessionStorage.removeItem("refocus-field");
  const field = document.getElementById(refocusId);
  if (field) {
    field.focus();
    const end = field.value.length;
    field.setSelectionRange(end, end);
  }
})();

const EFFORT_RANGE_LABELS = { 1: "Low", 2: "Medium-Low", 3: "Medium", 4: "Medium-High", 5: "High" };

// Double-ended range slider: two overlapping <input type=range> (min/max) whose thumbs
// are independently draggable via CSS (see .dual-range-input). At the full default range
// (min at its floor, max at its ceiling) the underlying hidden fields are left blank --
// same "empty means no filter" convention used everywhere else on this page -- so leaving
// a slider untouched doesn't filter anything.
document.querySelectorAll(".dual-range").forEach((container) => {
  const format = container.dataset.format;
  const minInput = container.querySelector(".dual-range-min");
  const maxInput = container.querySelector(".dual-range-max");
  const fill = container.querySelector(".dual-range-fill");
  const minLabel = container.querySelector(".dual-range-label-min");
  const maxLabel = container.querySelector(".dual-range-label-max");
  const form = container.closest("form");
  const hiddenMin = form?.elements.namedItem(container.dataset.minName);
  const hiddenMax = form?.elements.namedItem(container.dataset.maxName);
  const trackMin = parseInt(minInput.min, 10);
  const trackMax = parseInt(minInput.max, 10);

  function formatValue(value) {
    if (format === "effort") return EFFORT_RANGE_LABELS[value] || value;
    return value == trackMax ? `${value}+ min` : `${value} min`;
  }

  function render() {
    const minVal = parseInt(minInput.value, 10);
    const maxVal = parseInt(maxInput.value, 10);
    const span = trackMax - trackMin;
    const minPct = ((minVal - trackMin) / span) * 100;
    const maxPct = ((maxVal - trackMin) / span) * 100;
    fill.style.left = `${minPct}%`;
    fill.style.right = `${100 - maxPct}%`;
    if (hiddenMin) hiddenMin.value = minVal <= trackMin ? "" : String(minVal);
    if (hiddenMax) hiddenMax.value = maxVal >= trackMax ? "" : String(maxVal);
    if (minLabel) minLabel.textContent = formatValue(minVal);
    if (maxLabel) maxLabel.textContent = formatValue(maxVal);
    // Keep whichever thumb is past the midpoint on top, so it stays grabbable once the
    // two thumbs are close together or overlapping.
    const nearMax = (minVal - trackMin) / span > 0.5;
    minInput.style.zIndex = nearMax ? 2 : 1;
    maxInput.style.zIndex = nearMax ? 1 : 2;
  }

  minInput.addEventListener("input", () => {
    if (parseInt(minInput.value, 10) > parseInt(maxInput.value, 10)) {
      minInput.value = maxInput.value;
    }
    render();
  });
  maxInput.addEventListener("input", () => {
    if (parseInt(maxInput.value, 10) < parseInt(minInput.value, 10)) {
      maxInput.value = minInput.value;
    }
    render();
  });
  // "input" (above) drives the live fill-bar/label while dragging; "change" fires once,
  // when the drag ends, which is when the filter should actually apply -- submitting on
  // every "input" tick would reload the page mid-drag.
  minInput.addEventListener("change", () => form?.requestSubmit());
  maxInput.addEventListener("change", () => form?.requestSubmit());

  render();
});

const UNIT_ALIASES = {
  tsp: "tsp",
  teaspoon: "tsp",
  teaspoons: "tsp",
  tbsp: "tbsp",
  tablespoon: "tbsp",
  tablespoons: "tbsp",
  t: "tbsp",
  cup: "cup",
  cups: "cup",
  c: "cup",
  "fl oz": "fl oz",
  pint: "pint",
  quart: "quart",
  l: "l",
  liter: "l",
  liters: "l",
  litre: "l",
  litres: "l",
  ml: "ml",
  milliliter: "ml",
  milliliters: "ml",
  g: "g",
  gram: "g",
  grams: "g",
  kg: "kg",
  kilogram: "kg",
  kilograms: "kg",
  oz: "oz",
  ounce: "oz",
  ounces: "oz",
  lb: "lb",
  lbs: "lb",
  pound: "lb",
  pounds: "lb",
};
const METRIC_UNITS = new Set(["g", "kg", "ml", "l"]);

function canonicalUnit(unit) {
  if (!unit) return null;
  const lowered = unit.trim().toLowerCase().replace(/\s+/g, " ");
  return UNIT_ALIASES[lowered] || null;
}

function gcd(a, b) {
  return b === 0 ? a : gcd(b, a % b);
}

function formatMetricJs(q) {
  const rounded = Math.round(q * 10) / 10;
  if (Number.isInteger(rounded)) return String(rounded);
  return rounded.toFixed(1);
}

function formatFractionJs(q) {
  const eighths = Math.round(q * 8);
  const whole = Math.floor(eighths / 8);
  const remainder = eighths - whole * 8;
  if (remainder === 0) return String(whole);
  const divisor = gcd(remainder, 8);
  const fracStr = `${remainder / divisor}/${8 / divisor}`;
  return whole === 0 ? fracStr : `${whole} ${fracStr}`;
}

function formatQuantityJs(q, unit) {
  const canonical = canonicalUnit(unit);
  if (canonical && METRIC_UNITS.has(canonical)) {
    return formatMetricJs(q);
  }
  return formatFractionJs(q);
}

let currentMultiplier = 1;

function rescaleIngredients(multiplier) {
  currentMultiplier = multiplier;
  document.querySelectorAll(".ing-qty-display").forEach((el) => {
    const raw = el.dataset.qty;
    if (raw === "") return;
    const scaled = parseFloat(raw) * multiplier;
    el.textContent = formatQuantityJs(scaled, el.dataset.unit || null);
  });
}

document.querySelectorAll(".scale-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const multiplier = parseFloat(btn.dataset.multiplier);
    rescaleIngredients(multiplier);
    document.querySelectorAll(".scale-btn").forEach((b) => {
      b.classList.toggle("active", b === btn);
    });
    const targetInput = document.getElementById("target-servings");
    if (targetInput) targetInput.value = "";
  });
});

document.getElementById("target-servings")?.addEventListener("input", (event) => {
  const detailRoot = document.getElementById("recipe-detail");
  const baseServings = detailRoot ? parseFloat(detailRoot.dataset.baseServings) : NaN;
  const target = parseFloat(event.target.value);
  if (!target || !baseServings) return;
  rescaleIngredients(target / baseServings);
  document.querySelectorAll(".scale-btn").forEach((btn) => btn.classList.remove("active"));
});

function showToast(message) {
  const toast = document.getElementById("toast");
  if (!toast) return;
  toast.textContent = message;
  toast.classList.remove("hidden");
  setTimeout(() => toast.classList.add("hidden"), 2000);
}

// --- recipe detail: inline rating/effort editing ---------------------------
//
// Tap-to-set/tap-to-clear stars and the effort slider, same widgets as the edit
// form, but each change PATCHes straight to the server instead of waiting for a
// form save. The endpoint takes all three current values at once, so every
// change resends whatever the other two widgets currently hold. On failure the
// widget that was touched is reverted to its previous value.
(function wireDetailRatings() {
  const overall = document.getElementById("detail-overall-rating");
  const taste = document.getElementById("detail-taste-rating");
  const effort = document.getElementById("detail-effort-rating");
  if (!overall && !taste && !effort) return;

  const ratingsRoot = (overall || taste || effort).closest(".ratings-display");
  const recipeId = ratingsRoot?.dataset.recipeId;
  if (!recipeId) return;

  const valueOf = (container) =>
    container && container.dataset.value ? parseInt(container.dataset.value, 10) : null;

  async function saveRatings(changedContainer, previousValue, isSlider) {
    const payload = {
      overall_rating: valueOf(overall),
      taste_rating: valueOf(taste),
      effort_rating: valueOf(effort),
    };
    let ok = false;
    try {
      const resp = await fetch(`/api/recipes/${recipeId}/ratings`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      ok = resp.ok;
    } catch (err) {
      ok = false;
    }
    if (!ok) {
      showToast("Could not save rating.");
      if (isSlider) {
        setEffortSlider(changedContainer, previousValue);
      } else {
        setStarRating(changedContainer, previousValue);
      }
      return;
    }
    showToast("Saved.");
  }

  wireStarRating("detail-overall-rating", (_value, previous) => saveRatings(overall, previous, false));
  wireStarRating("detail-taste-rating", (_value, previous) => saveRatings(taste, previous, false));
  wireEffortSlider("detail-effort-rating", (_value, previous) => saveRatings(effort, previous, true));
})();

// Recipe detail: inline "Cooked" toggle. Flips the flag straight to the server (like the
// inline ratings above), showing a toast and reverting the checkbox if the request fails.
(function wireDetailCooked() {
  const container = document.getElementById("detail-cooked");
  const checkbox = container?.querySelector('input[type="checkbox"]');
  const recipeId = container?.dataset.recipeId;
  if (!checkbox || !recipeId) return;

  checkbox.addEventListener("change", async () => {
    const desired = checkbox.checked;
    let ok = false;
    try {
      const resp = await fetch(`/api/recipes/${recipeId}/cooked`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cooked: desired }),
      });
      ok = resp.ok;
    } catch (err) {
      ok = false;
    }
    if (!ok) {
      checkbox.checked = !desired;
      showToast("Could not update.");
      return;
    }
    showToast(desired ? "Marked as cooked." : "Marked as not cooked.");
  });
})();

document.getElementById("add-to-shopping-btn")?.addEventListener("click", async () => {
  const detailRoot = document.getElementById("recipe-detail");
  const recipeId = detailRoot ? parseInt(detailRoot.dataset.recipeId, 10) : null;
  if (!recipeId) return;
  const resp = await fetch("/api/shopping-list/add", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ recipe_id: recipeId, multiplier: currentMultiplier }),
  });
  showToast(resp.ok ? "Added to shopping list." : "Could not add to shopping list.");
});

async function buildShoppingListText(prefix = "") {
  const resp = await fetch("/api/shopping-list/text");
  const text = await resp.text();
  if (!prefix) return text;
  return text
    .split("\n")
    .map((line) => (line ? `${prefix}${line}` : line))
    .join("\n");
}

async function copyShoppingList(prefix = "") {
  const text = await buildShoppingListText(prefix);
  const modal = document.getElementById("copy-modal");
  const textarea = document.getElementById("copy-textarea");

  if (navigator.clipboard && navigator.clipboard.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      showToast("Copied to clipboard.");
      return;
    } catch (err) {
      // Fall through to the textarea fallback below.
    }
  }

  textarea.value = text;
  modal.classList.remove("hidden");
  textarea.focus();
  textarea.select();
}

document.getElementById("copy-text-btn")?.addEventListener("click", () => copyShoppingList());

// --- shopping list: "Copy for Apple Reminders" ------------------------------
//
// iOS splits multi-line PLAIN text pasted into a reminder title into
// separate reminders -- but only if the clipboard carries nothing rich
// (no HTML/RTF flavor) and the lines are bare. So this path copies plain
// "name — qty" lines only: no "- [ ] " prefix, no text/html flavor, ever.
//
// The item list is read straight from the rendered DOM (no fetch) and the
// copy itself runs synchronously inside the click handler, because iOS
// Safari only honors document.execCommand("copy") / clipboard writes issued
// during the original user-gesture callback -- awaiting a fetch first (as
// the old handler did) loses that gesture.
function collectUncheckedShoppingItems() {
  return Array.from(document.querySelectorAll(".shopping-item"))
    .filter((row) => !row.classList.contains("checked"))
    .map((row) => {
      const name = row.querySelector(".item-name")?.textContent.trim() ?? "";
      const qty = row.querySelector(".item-qty")?.textContent.trim() ?? "";
      // Mirrors export_text()'s "name — qty unit" formatting in app/shopping.py.
      return qty ? `${name} — ${qty}` : name;
    });
}

function remindersFallbackToModal(plainText) {
  const modal = document.getElementById("copy-modal");
  const textarea = document.getElementById("copy-textarea");
  textarea.value = plainText;
  modal.classList.remove("hidden");
  textarea.focus();
  textarea.select();
}

// Path B: the realistic LAN path -- plain HTTP means an insecure context, so
// navigator.clipboard is typically unavailable. Use a hidden <textarea>
// (position fixed off-screen, not display:none -- that can't be selected),
// select its contents, and let execCommand("copy") capture it. A textarea
// selection only ever yields the plain-text flavor, unlike a contenteditable
// node, which is exactly what keeps Reminders' line-split behavior intact.
function copyForRemindersLegacy(plainText) {
  const textarea = document.createElement("textarea");
  textarea.value = plainText;
  textarea.style.position = "fixed";
  textarea.style.top = "0";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);

  textarea.focus();
  textarea.select();

  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch (err) {
    copied = false;
  }

  document.body.removeChild(textarea);

  if (copied) {
    showToast("Copied.");
  } else {
    remindersFallbackToModal(plainText);
  }
}

function copyForReminders() {
  const items = collectUncheckedShoppingItems();
  const plainText = items.join("\n");

  // Path A: secure contexts (e.g. if this is ever served over HTTPS) can
  // write plain text directly via the async Clipboard API. writeText is
  // plain-only, which is exactly what we want here.
  if (window.isSecureContext && navigator.clipboard?.writeText) {
    navigator.clipboard
      .writeText(plainText)
      .then(() => showToast("Copied."))
      .catch(() => copyForRemindersLegacy(plainText));
    return;
  }

  copyForRemindersLegacy(plainText);
}

document.getElementById("copy-reminders-btn")?.addEventListener("click", copyForReminders);

document.getElementById("select-all-btn")?.addEventListener("click", () => {
  const textarea = document.getElementById("copy-textarea");
  textarea.focus();
  textarea.select();
});

document.getElementById("close-modal-btn")?.addEventListener("click", () => {
  document.getElementById("copy-modal").classList.add("hidden");
});

// --- crop/rotate modal -------------------------------------------------------

const CROP_MAX_DISPLAY = 320;

const cropState = {
  img: null,
  naturalWidth: 0,
  naturalHeight: 0,
  rotation: 0,
  scale: 1,
  selection: null,
  sourcePath: null,
  target: null,
  targetId: null,
  onApply: null,
};

function openCropModal(sourcePath, target, targetId, onApply) {
  cropState.sourcePath = sourcePath;
  cropState.target = target;
  cropState.targetId = targetId;
  cropState.rotation = 0;
  cropState.selection = null;
  cropState.onApply = onApply;

  const img = new Image();
  img.onload = () => {
    cropState.img = img;
    cropState.naturalWidth = img.naturalWidth;
    cropState.naturalHeight = img.naturalHeight;
    drawCropCanvas();
  };
  img.src = "/photos/" + sourcePath.split("/").pop();

  document.getElementById("crop-modal")?.classList.remove("hidden");
}

function rotatedDimensions() {
  const swapped = cropState.rotation === 90 || cropState.rotation === 270;
  return swapped
    ? { width: cropState.naturalHeight, height: cropState.naturalWidth }
    : { width: cropState.naturalWidth, height: cropState.naturalHeight };
}

function drawBaseImage() {
  const canvas = document.getElementById("crop-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.save();
  ctx.translate(canvas.width / 2, canvas.height / 2);
  ctx.rotate((cropState.rotation * Math.PI) / 180);
  const drawW = cropState.naturalWidth * cropState.scale;
  const drawH = cropState.naturalHeight * cropState.scale;
  ctx.drawImage(cropState.img, -drawW / 2, -drawH / 2, drawW, drawH);
  ctx.restore();
}

function drawSelectionOverlay() {
  if (!cropState.selection) return;
  const canvas = document.getElementById("crop-canvas");
  const ctx = canvas.getContext("2d");
  const { x, y, w, h } = cropState.selection;
  ctx.save();
  ctx.strokeStyle = "#2a6f4f";
  ctx.lineWidth = 2;
  ctx.strokeRect(x, y, w, h);
  ctx.fillStyle = "rgba(42, 111, 79, 0.15)";
  ctx.fillRect(x, y, w, h);
  ctx.restore();
}

function redrawCropCanvas() {
  drawBaseImage();
  drawSelectionOverlay();
}

function drawCropCanvas() {
  const canvas = document.getElementById("crop-canvas");
  const { width, height } = rotatedDimensions();
  const scale = Math.min(CROP_MAX_DISPLAY / width, CROP_MAX_DISPLAY / height, 1);
  cropState.scale = scale;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  redrawCropCanvas();
}

function getCanvasPoint(canvas, event) {
  const rect = canvas.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

(function wireCropCanvasDrag() {
  const canvas = document.getElementById("crop-canvas");
  if (!canvas) return;
  let dragStart = null;

  canvas.addEventListener("pointerdown", (event) => {
    dragStart = getCanvasPoint(canvas, event);
    canvas.setPointerCapture(event.pointerId);
  });

  canvas.addEventListener("pointermove", (event) => {
    if (!dragStart) return;
    const current = getCanvasPoint(canvas, event);
    cropState.selection = {
      x: Math.min(dragStart.x, current.x),
      y: Math.min(dragStart.y, current.y),
      w: Math.abs(current.x - dragStart.x),
      h: Math.abs(current.y - dragStart.y),
    };
    redrawCropCanvas();
  });

  canvas.addEventListener("pointerup", () => {
    dragStart = null;
  });
})();

document.getElementById("crop-rotate-left-btn")?.addEventListener("click", () => {
  cropState.rotation = (cropState.rotation + 270) % 360;
  cropState.selection = null;
  drawCropCanvas();
});

document.getElementById("crop-rotate-right-btn")?.addEventListener("click", () => {
  cropState.rotation = (cropState.rotation + 90) % 360;
  cropState.selection = null;
  drawCropCanvas();
});

document.getElementById("crop-cancel-btn")?.addEventListener("click", () => {
  document.getElementById("crop-modal").classList.add("hidden");
});

document.getElementById("crop-apply-btn")?.addEventListener("click", async () => {
  const selection = cropState.selection;
  if (!selection || selection.w < 5 || selection.h < 5) {
    alert("Drag a rectangle on the photo to select the crop area.");
    return;
  }
  const scale = cropState.scale;
  const box = [
    Math.round(selection.x / scale),
    Math.round(selection.y / scale),
    Math.round((selection.x + selection.w) / scale),
    Math.round((selection.y + selection.h) / scale),
  ];

  const resp = await fetch("/api/photos/crop", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      source_path: cropState.sourcePath,
      box: box,
      angle: cropState.rotation,
      target: cropState.target,
      target_id: cropState.targetId,
    }),
  });
  if (!resp.ok) {
    alert("Could not crop the photo. Please try again.");
    return;
  }
  const data = await resp.json();
  document.getElementById("crop-modal").classList.add("hidden");
  if (cropState.onApply) cropState.onApply(data.path);
});

document.getElementById("crop-cover-btn")?.addEventListener("click", () => {
  const btn = document.getElementById("crop-cover-btn");
  const sourcePath = btn.dataset.source;
  const cookbookId = parseInt(btn.dataset.cookbookId, 10);
  openCropModal(sourcePath, "cookbook_cover", cookbookId, (newPath) => {
    document.getElementById("current-cover-img").src = "/photos/" + newPath.split("/").pop();
    btn.dataset.source = newPath;
  });
});

// --- recipes list/thumbnail view toggle --------------------------------------

const RECIPES_VIEW_KEY = "recipes-view-mode";

function applyRecipesViewMode(mode) {
  const listView = document.getElementById("recipes-list-view");
  const thumbView = document.getElementById("recipes-thumb-view");
  if (!listView || !thumbView) return;
  const isThumb = mode === "thumbnail";
  listView.classList.toggle("hidden", isThumb);
  thumbView.classList.toggle("hidden", !isThumb);
  document.getElementById("view-list-btn")?.classList.toggle("active", !isThumb);
  document.getElementById("view-thumb-btn")?.classList.toggle("active", isThumb);
}

document.getElementById("view-list-btn")?.addEventListener("click", () => {
  localStorage.setItem(RECIPES_VIEW_KEY, "list");
  applyRecipesViewMode("list");
});

document.getElementById("view-thumb-btn")?.addEventListener("click", () => {
  localStorage.setItem(RECIPES_VIEW_KEY, "thumbnail");
  applyRecipesViewMode("thumbnail");
});

applyRecipesViewMode(localStorage.getItem(RECIPES_VIEW_KEY) || "list");

// --- cooking mode --------------------------------------------------------------

(function initCookingMode() {
  const container = document.getElementById("cooking-mode");
  if (!container) return;

  const steps = Array.from(document.querySelectorAll(".cooking-step"));
  const stepDisplay = document.getElementById("step-display");
  const indicator = document.getElementById("cooking-step-indicator");
  const prevBtn = document.getElementById("cooking-prev-btn");
  const nextBtn = document.getElementById("cooking-next-btn");
  if (steps.length === 0) return;

  let currentIndex = 0;

  function showStep(index) {
    currentIndex = Math.max(0, Math.min(index, steps.length - 1));
    steps.forEach((el, i) => el.classList.toggle("hidden", i !== currentIndex));
    if (indicator) indicator.textContent = `${currentIndex + 1} / ${steps.length}`;
    if (prevBtn) prevBtn.disabled = currentIndex === 0;
    if (nextBtn) nextBtn.disabled = currentIndex === steps.length - 1;
    history.replaceState(null, "", `#step-${currentIndex + 1}`);
  }

  prevBtn?.addEventListener("click", () => showStep(currentIndex - 1));
  nextBtn?.addEventListener("click", () => showStep(currentIndex + 1));

  document.getElementById("toggle-ingredients-btn")?.addEventListener("click", () => {
    document.getElementById("ingredients-panel")?.classList.toggle("hidden");
  });

  if (stepDisplay) {
    const SWIPE_THRESHOLD = 50;
    const TAP_MOVE_THRESHOLD = 10; // below this, sensor jitter still counts as a tap
    let touchStartX = null;
    let suppressNextClick = false;

    stepDisplay.addEventListener("touchstart", (event) => {
      touchStartX = event.touches[0].clientX;
    });

    stepDisplay.addEventListener("touchend", (event) => {
      if (touchStartX === null) return;
      const deltaX = event.changedTouches[0].clientX - touchStartX;
      touchStartX = null;
      if (Math.abs(deltaX) > SWIPE_THRESHOLD) {
        showStep(deltaX < 0 ? currentIndex + 1 : currentIndex - 1);
        suppressNextClick = true;
      } else if (Math.abs(deltaX) > TAP_MOVE_THRESHOLD) {
        // A partial drag that didn't clear the swipe threshold - not a deliberate tap.
        suppressNextClick = true;
      }
    });

    // Large tap zones as a non-swipe fallback: tap the right half to advance,
    // the left half to go back. Ignored if this tap was actually a swipe/drag.
    stepDisplay.addEventListener("click", (event) => {
      if (suppressNextClick) {
        suppressNextClick = false;
        return;
      }
      const rect = stepDisplay.getBoundingClientRect();
      const tappedRight = event.clientX - rect.left > rect.width / 2;
      showStep(tappedRight ? currentIndex + 1 : currentIndex - 1);
    });
  }

  const hashMatch = window.location.hash.match(/^#step-(\d+)$/);
  const initialIndex = hashMatch ? parseInt(hashMatch[1], 10) - 1 : 0;
  showStep(initialIndex);
})();

// --- settings: export/import ---------------------------------------------------

let pendingImportFile = null;

document.getElementById("import-file-input")?.addEventListener("change", (event) => {
  pendingImportFile = event.target.files[0] || null;
  document.getElementById("import-preview-btn").disabled = !pendingImportFile;
  document.getElementById("import-summary")?.classList.add("hidden");
});

async function postImport(dryRun) {
  const formData = new FormData();
  formData.append("archive", pendingImportFile);
  formData.append("dry_run", dryRun ? "true" : "false");
  const resp = await fetch("/api/import", { method: "POST", body: formData });
  const data = await resp.json();
  if (!resp.ok) {
    alert(data.detail || "Import failed.");
    return null;
  }
  return data;
}

document.getElementById("import-preview-btn")?.addEventListener("click", async () => {
  if (!pendingImportFile) return;
  const data = await postImport(true);
  if (!data) return;
  document.getElementById("import-summary-text").textContent =
    `${data.cookbooks_created} cookbook(s), ${data.tags_created} tag(s), and ` +
    `${data.recipes_created} recipe(s) will be added. ${data.recipes_skipped} recipe(s) ` +
    "already exist and will be skipped.";
  document.getElementById("import-summary").classList.remove("hidden");
});

document.getElementById("import-confirm-btn")?.addEventListener("click", async () => {
  const data = await postImport(false);
  if (!data) return;
  alert("Import complete.");
  window.location.href = "/";
});

document.getElementById("import-cancel-btn")?.addEventListener("click", () => {
  pendingImportFile = null;
  const fileInput = document.getElementById("import-file-input");
  fileInput.value = "";
  document.getElementById("import-preview-btn").disabled = true;
  document.getElementById("import-summary")?.classList.add("hidden");
});
