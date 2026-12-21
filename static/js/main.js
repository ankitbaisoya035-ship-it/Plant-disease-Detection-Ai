document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("upload-form");
  const fileInput = document.getElementById("leaf-input");
  const dropZone = document.getElementById("drop-zone");
  const previewBox = document.getElementById("preview-box");
  const previewImg = document.getElementById("preview-img");
  const fileNameLabel = document.getElementById("file-name-label");
  const clearBtn = document.getElementById("clear-btn");
  const statusMsg = document.getElementById("status-msg");
  const submitBtn = document.getElementById("submit-btn");
  const btnSpinner = document.getElementById("btn-spinner");
  const btnText = document.getElementById("btn-text");

  const resultCard = document.getElementById("result-card");
  const diseaseName = document.getElementById("disease-name");
  const healthPill = document.getElementById("health-pill");
  const plantTypeVal = document.getElementById("plant-type-val");
  const problemTypeVal = document.getElementById("problem-type-val");
  const careDurationShort = document.getElementById("care-duration-short");
  const confidenceVal = document.getElementById("confidence-val");
  const confidenceBar = document.getElementById("confidence-bar");
  const symptomsVal = document.getElementById("symptoms-val");
  const medicineVal = document.getElementById("medicine-val");
  const careDurationVal = document.getElementById("care-duration-val");
  const careVal = document.getElementById("care-val");
  const preventionVal = document.getElementById("prevention-val");

  const askAiForm = document.getElementById("ask-ai-form");
  const askAiInput = document.getElementById("ask-ai-input");
  const askAiBtn = document.getElementById("ask-ai-btn");
  const askAiReply = document.getElementById("ask-ai-reply");
  const quickChips = Array.from(document.querySelectorAll(".chip-btn"));

  const tabButtons = Array.from(document.querySelectorAll(".tab-btn"));
  const infoBoxes = Array.from(document.querySelectorAll(".info-box[data-section]"));
  const clickableCards = Array.from(document.querySelectorAll(".clickable-card"));

  let latestAnalysisContext = null;

  function showPreview(file) {
    if (!file) {
      previewBox.classList.add("hidden");
      previewImg.src = "";
      return;
    }

    if (fileNameLabel) {
      fileNameLabel.textContent = file.name;
    }

    const reader = new FileReader();
    reader.onload = (e) => {
      previewImg.src = e.target.result;
      previewBox.classList.remove("hidden");
    };
    reader.readAsDataURL(file);
  }

  function setLoading(isLoading) {
    submitBtn.disabled = isLoading;
    if (btnSpinner) btnSpinner.classList.toggle("hidden", !isLoading);
    if (btnText) btnText.textContent = isLoading ? "Analyzing Leaf..." : "Analyze Leaf";
  }

  function applyTabFilter(tabName) {
    tabButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });

    infoBoxes.forEach((box) => {
      const section = box.dataset.section;
      const shouldShow =
        tabName === "all" ||
        section === tabName ||
        (tabName === "medicine" && section === "symptoms");
      box.classList.toggle("hidden", !shouldShow);
    });
  }

  function highlightCard(cardEl) {
    clickableCards.forEach((c) => c.classList.remove("selected-box"));
    if (cardEl) {
      cardEl.classList.add("selected-box");
    }
  }

  function buildLocalAiAnswer(query, ctx) {
    const q = (query || "").trim();
    const ql = q.toLowerCase();
    const c = ctx || {};
    const d = c.disease || "Detected Leaf Condition";
    const p = c.plant_type || "Identified Plant Leaf";
    const pType = c.problem_type || "Leaf Condition";
    const sym = c.symptoms || "Leaf surface changes observed.";
    const dur =
      c.care_duration ||
      "2 to 4 weeks active care — inspect every 2–3 days and monitor new leaf growth.";
    const med =
      c.medicine ||
      "Use targeted treatment or neem/organic care as per local agricultural guidance.";
    const care =
      c.care ||
      "Prune heavily damaged leaves, water near the root base, and keep good airflow.";
    const prev =
      c.prevention ||
      "Keep proper plant spacing, good airflow, and inspect leaves regularly.";

    if (
      ql.includes("kya haal") ||
      ql.includes("kaise ho") ||
      ql.includes("how are you") ||
      ql.includes("whats up") ||
      ["hi", "hii", "hello", "hey", "namaste"].includes(ql)
    ) {
      return `Badhiya hoon! '${p}' (${d}) ke baare mein koi bhi sawal pooch sakte ho.`;
    }

    if (
      ql.includes("category") ||
      ql.includes("kis category") ||
      ql.includes("type") ||
      ql.includes("species") ||
      ql.includes("kism") ||
      ql.includes("kaun sa plant") ||
      ql.includes("kaunsi plant")
    ) {
      return `Plant & Category: Identified plant is '${p}', and condition category is '${pType}' (${d}).`;
    }

    if (
      ql.includes("fail") ||
      ql.includes("failega") ||
      ql.includes("spread") ||
      ql.includes("dusre") ||
      ql.includes("khatra") ||
      ql.includes("danger")
    ) {
      return `Spread & safety for ${d} (${p}): ${care} Prevention: ${prev}`;
    }

    if (
      ql.includes("time") ||
      ql.includes("day") ||
      ql.includes("week") ||
      ql.includes("recover") ||
      ql.includes("kitne") ||
      ql.includes("duration") ||
      ql.includes("timeline") ||
      ql.includes("naye patte")
    ) {
      return `For ${d} (${p}): ${dur}`;
    }

    if (
      ql.includes("dawai") ||
      ql.includes("medicine") ||
      ql.includes("spray") ||
      ql.includes("neem") ||
      ql.includes("treatment") ||
      ql.includes("best") ||
      ql.includes("ilaj")
    ) {
      return `Treatment guidance for ${d}: ${med} Care tip: ${care}`;
    }

    if (
      ql.includes("soil") ||
      ql.includes("mitti") ||
      ql.includes("khad") ||
      ql.includes("fertilizer") ||
      ql.includes("compost")
    ) {
      return `Mitti & Khad (${p}): Keep well-draining soil and add mild organic compost only during active growth. ${care}`;
    }

    if (
      ql.includes("paani") ||
      ql.includes("pani") ||
      ql.includes("water") ||
      ql.includes("dhoop") ||
      ql.includes("sun") ||
      ql.includes("care")
    ) {
      return `Care for ${p} (${d}): ${care} Prevention: ${prev}`;
    }

    if (ql.includes("kyun") || ql.includes("why") || ql.includes("wajah") || ql.includes("symptom")) {
      return `Symptoms for ${d}: ${sym} Care step: ${care}`;
    }

    return `For '${q}' on ${p} (${d}): ${care}`;
  }

  async function submitAiQuery(questionText) {
    const query = (questionText || "").trim();
    if (!query) return;

    askAiBtn.disabled = true;
    askAiBtn.textContent = "Asking...";
    askAiReply.classList.remove("hidden");
    askAiReply.textContent = "Thinking...";

    try {
      const res = await fetch("/ask-ai", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: query,
          context: latestAnalysisContext,
        }),
      });
      const payload = await res.json();
      if (!res.ok || !payload.answer) {
        askAiReply.textContent = buildLocalAiAnswer(query, latestAnalysisContext);
        return;
      }
      askAiReply.textContent = payload.answer;
    } catch (err) {
      console.error(err);
      askAiReply.textContent = buildLocalAiAnswer(query, latestAnalysisContext);
    } finally {
      askAiBtn.disabled = false;
      askAiBtn.textContent = "Ask AI";
    }
  }

  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTabFilter(btn.dataset.tab || "all");
    });
  });

  clickableCards.forEach((card) => {
    card.addEventListener("click", () => {
      highlightCard(card);
      const targetSection = card.dataset.section;
      if (targetSection) {
        const box = document.querySelector(`.info-box[data-section="${targetSection}"]`);
        if (box) {
          box.classList.remove("hidden");
          box.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      }
    });

    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        card.click();
      }
    });
  });

  quickChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const q = chip.dataset.q || "";
      askAiInput.value = q;
      submitAiQuery(q);
    });
  });

  if (askAiForm) {
    askAiForm.addEventListener("submit", (e) => {
      e.preventDefault();
      submitAiQuery(askAiInput.value);
    });
  }

  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    showPreview(file);
    statusMsg.textContent = "";
  });

  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      fileInput.value = "";
      showPreview(null);
      resultCard.classList.add("hidden");
      askAiReply.classList.add("hidden");
      askAiReply.textContent = "";
      statusMsg.textContent = "";
      latestAnalysisContext = null;
      highlightCard(null);
    });
  }

  if (dropZone) {
    ["dragenter", "dragover"].forEach((eventName) => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        dropZone.classList.add("drag-over");
      });
    });

    ["dragleave", "drop"].forEach((eventName) => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        dropZone.classList.remove("drag-over");
      });
    });

    dropZone.addEventListener("drop", (e) => {
      const droppedFiles = e.dataTransfer && e.dataTransfer.files;
      if (droppedFiles && droppedFiles.length > 0) {
        fileInput.files = droppedFiles;
        showPreview(droppedFiles[0]);
        statusMsg.textContent = "";
      }
    });
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      statusMsg.textContent = "Please choose a leaf image first.";
      return;
    }

    const formData = new FormData();
    formData.append("leaf_image", file);

    setLoading(true);
    statusMsg.textContent = "Running leaf analysis...";
    resultCard.classList.add("hidden");
    askAiReply.classList.add("hidden");
    askAiReply.textContent = "";
    highlightCard(null);

    try {
      const response = await fetch("/predict", {
        method: "POST",
        body: formData,
      });
      const data = await response.json();

      if (!response.ok) {
        statusMsg.textContent = data.error || "Prediction failed.";
        return;
      }

      latestAnalysisContext = data;

      const confNum = Math.max(0, Math.min(100, Number(data.confidence) || 0));
      const diseaseStr = String(data.disease || "");
      const isUnidentified =
        diseaseStr.toLowerCase().includes("unidentified") ||
        diseaseStr.toLowerCase().includes("non-leaf");
      const isHealthy = !isUnidentified && diseaseStr.toLowerCase().includes("healthy");

      const fullDuration = data.care_duration || "14–21 days recovery & care window";
      const shortDuration = fullDuration.split("—")[0].trim();

      diseaseName.textContent = data.disease;
      if (plantTypeVal) plantTypeVal.textContent = data.plant_type || "Crop Leaf";
      if (problemTypeVal) problemTypeVal.textContent = data.problem_type || data.disease;
      if (careDurationShort) careDurationShort.textContent = shortDuration;

      confidenceVal.textContent = confNum;
      symptomsVal.textContent = data.symptoms || "";
      if (medicineVal) medicineVal.textContent = data.medicine || "";
      if (careDurationVal) careDurationVal.textContent = fullDuration;
      careVal.textContent = data.care || "";
      if (preventionVal) preventionVal.textContent = data.prevention || "";

      if (healthPill) {
        if (isUnidentified) {
          healthPill.textContent = "Not a Leaf";
          healthPill.classList.remove("healthy");
          healthPill.classList.add("warning");
        } else {
          healthPill.textContent = isHealthy ? "Healthy" : "Attention Needed";
          healthPill.classList.toggle("healthy", isHealthy);
          healthPill.classList.toggle("warning", !isHealthy);
        }
      }

      applyTabFilter("all");
      resultCard.classList.remove("hidden");
      requestAnimationFrame(() => {
        if (confidenceBar) confidenceBar.style.width = `${confNum}%`;
      });

      statusMsg.textContent = "Analysis complete. Click cards, tabs, or use Ask AI below.";
    } catch (err) {
      console.error(err);
      statusMsg.textContent = "Network or server error while analyzing image.";
    } finally {
      setLoading(false);
    }
  });
});