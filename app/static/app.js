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

function populateForm(data) {
  data = data || {};
  document.getElementById("f-title").value = data.title || "";
  document.getElementById("f-servings").value = data.servings ?? "";
  document.getElementById("f-page-number").value = data.page_number ?? "";
  document.getElementById("f-cookbook-id").value = data.cookbook_id ?? "";
  document.getElementById("f-tags").value = (data.tags || []).join(", ");
  document.getElementById("f-notes").value = data.notes || "";
  document.getElementById("f-recipe-id").value = data.id || "";
  document.getElementById("f-source-photos").value = JSON.stringify(data.source_photos || []);
  renderThumbnails(data.source_photos || []);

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

  return {
    title: document.getElementById("f-title").value.trim(),
    servings: toInt(document.getElementById("f-servings").value),
    page_number: toInt(document.getElementById("f-page-number").value),
    cookbook_id: cookbookRaw === "" ? null : parseInt(cookbookRaw, 10),
    notes: document.getElementById("f-notes").value.trim() || null,
    tags: tags,
    ingredients: ingredients,
    steps: steps,
    source_photos: JSON.parse(document.getElementById("f-source-photos").value || "[]"),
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
