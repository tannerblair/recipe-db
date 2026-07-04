const THEME_KEY = "theme-preference";

function getStoredTheme() {
  return localStorage.getItem(THEME_KEY); // "light" | "dark" | null (null = system)
}

function updateThemeToggleLabel() {
  const btn = document.getElementById("theme-toggle-btn");
  if (!btn) return;
  const stored = getStoredTheme();
  btn.textContent = stored === "light" ? "☀️ Light" : stored === "dark" ? "🌙 Dark" : "🖥️ System";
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
      <button type="button" class="remove-row">✕</button>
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
      <button type="button" class="remove-row">✕</button>
    </div>
  `;
  li.querySelector(".step-text").value = text || "";
  wireRowControls(li);
  list.appendChild(li);
}

function renderThumbnails(paths) {
  const container = document.getElementById("source-photos-thumbs");
  if (!container) return;
  container.innerHTML = "";
  (paths || []).forEach((path) => {
    const url = "/photos/" + path.split("/").pop();
    const link = document.createElement("a");
    link.href = url;
    link.target = "_blank";
    const img = document.createElement("img");
    img.src = url;
    img.className = "source-thumb";
    link.appendChild(img);
    container.appendChild(link);
  });
}

function wireStarRating(containerId) {
  const container = document.getElementById(containerId);
  if (!container) return;
  container.querySelectorAll(".star").forEach((star) => {
    star.addEventListener("click", () => {
      const value = parseInt(star.dataset.star, 10);
      const current = container.dataset.value ? parseInt(container.dataset.value, 10) : null;
      setStarRating(container, current === value ? null : value);
    });
  });
}

function setStarRating(container, value) {
  container.dataset.value = value == null ? "" : String(value);
  container.querySelectorAll(".star").forEach((star) => {
    star.classList.toggle("filled", value != null && parseInt(star.dataset.star, 10) <= value);
  });
}

function wireSegmentedControl(containerId) {
  const container = document.getElementById(containerId);
  if (!container) return;
  container.querySelectorAll(".segment").forEach((segment) => {
    segment.addEventListener("click", () => {
      const value = parseInt(segment.dataset.value, 10);
      const current = container.dataset.value ? parseInt(container.dataset.value, 10) : null;
      setSegmentedControl(container, current === value ? null : value);
    });
  });
}

function setSegmentedControl(container, value) {
  container.dataset.value = value == null ? "" : String(value);
  container.querySelectorAll(".segment").forEach((segment) => {
    segment.classList.toggle("active", value != null && parseInt(segment.dataset.value, 10) === value);
  });
}

wireStarRating("f-overall-rating");
wireStarRating("f-taste-rating");
wireSegmentedControl("f-effort-rating");

function populateForm(data) {
  data = data || {};
  document.getElementById("f-title").value = data.title || "";
  document.getElementById("f-servings").value = data.servings ?? "";
  document.getElementById("f-page-number").value = data.page_number ?? "";
  document.getElementById("f-cook-time").value = data.cook_time_minutes ?? "";
  document.getElementById("f-cookbook-id").value = data.cookbook_id ?? "";
  document.getElementById("f-tags").value = (data.tags || []).join(", ");
  document.getElementById("f-notes").value = data.notes || "";
  document.getElementById("f-recipe-id").value = data.id || "";
  document.getElementById("f-source-photos").value = JSON.stringify(data.source_photos || []);
  renderThumbnails(data.source_photos || []);
  setStarRating(document.getElementById("f-overall-rating"), data.overall_rating ?? null);
  setStarRating(document.getElementById("f-taste-rating"), data.taste_rating ?? null);
  setSegmentedControl(document.getElementById("f-effort-rating"), data.effort_rating ?? null);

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

  return {
    title: document.getElementById("f-title").value.trim(),
    servings: toInt(document.getElementById("f-servings").value),
    page_number: toInt(document.getElementById("f-page-number").value),
    cook_time_minutes: toInt(document.getElementById("f-cook-time").value),
    cookbook_id: cookbookRaw === "" ? null : parseInt(cookbookRaw, 10),
    notes: document.getElementById("f-notes").value.trim() || null,
    tags: tags,
    ingredients: ingredients,
    steps: steps,
    source_photos: JSON.parse(document.getElementById("f-source-photos").value || "[]"),
    overall_rating: ratingValue("f-overall-rating"),
    taste_rating: ratingValue("f-taste-rating"),
    effort_rating: ratingValue("f-effort-rating"),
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

let selectedPhotos = [];

function renderThumbnailStrip() {
  const strip = document.getElementById("thumbnail-strip");
  strip.innerHTML = "";
  selectedPhotos.forEach((file, index) => {
    const wrapper = document.createElement("div");
    wrapper.className = "thumb";
    const img = document.createElement("img");
    img.src = URL.createObjectURL(file);
    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.textContent = "✕";
    removeBtn.addEventListener("click", () => {
      selectedPhotos.splice(index, 1);
      renderThumbnailStrip();
    });
    wrapper.appendChild(img);
    wrapper.appendChild(removeBtn);
    strip.appendChild(wrapper);
  });
  document.getElementById("scan-btn").disabled = selectedPhotos.length === 0;
}

document.getElementById("photo-input")?.addEventListener("change", (event) => {
  selectedPhotos.push(...event.target.files);
  event.target.value = "";
  renderThumbnailStrip();
});

document.getElementById("scan-btn")?.addEventListener("click", async () => {
  const spinner = document.getElementById("scan-spinner");
  const errorBox = document.getElementById("scan-error");
  errorBox.classList.add("hidden");
  spinner.classList.remove("hidden");

  const formData = new FormData();
  selectedPhotos.forEach((file) => formData.append("photos", file));

  try {
    const resp = await fetch("/api/scan", { method: "POST", body: formData });
    const data = await resp.json();
    spinner.classList.add("hidden");
    if (!resp.ok) {
      document.getElementById("scan-error-message").textContent = data.detail || "Scan failed.";
      errorBox.dataset.sourcePhotos = JSON.stringify(data.source_photos || []);
      errorBox.classList.remove("hidden");
      return;
    }
    document.getElementById("capture-section").classList.add("hidden");
    document.getElementById("review-section").classList.remove("hidden");
    populateForm({ ...data.parsed, source_photos: data.source_photos });
  } catch (err) {
    spinner.classList.add("hidden");
    document.getElementById("scan-error-message").textContent =
      "Could not reach the server. Check your connection.";
    errorBox.classList.remove("hidden");
  }
});

document.getElementById("enter-manually-btn")?.addEventListener("click", () => {
  const errorBox = document.getElementById("scan-error");
  const sourcePhotos = JSON.parse(errorBox.dataset.sourcePhotos || "[]");
  document.getElementById("capture-section").classList.add("hidden");
  document.getElementById("review-section").classList.remove("hidden");
  populateForm({ source_photos: sourcePhotos });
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

document.getElementById("copy-text-btn")?.addEventListener("click", async () => {
  const resp = await fetch("/api/shopping-list/text");
  const text = await resp.text();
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
});

document.getElementById("select-all-btn")?.addEventListener("click", () => {
  const textarea = document.getElementById("copy-textarea");
  textarea.focus();
  textarea.select();
});

document.getElementById("close-modal-btn")?.addEventListener("click", () => {
  document.getElementById("copy-modal").classList.add("hidden");
});
