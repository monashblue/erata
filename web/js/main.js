import {
  analyzeText,
  exportDocument,
  fetchHealth,
  uploadDocument,
} from "./api.js";
import { createDictionaryUI } from "./dictionary_ui.js";
import { createEditorController } from "./editor.js";
import { createInspectorController } from "./inspector.js";

const DEFAULT_CONFIG = {
  max_sentence_words: 30,
  max_paragraph_words: 150,
  min_word_repetition: 3,
  min_repetition_word_length: 4,
};

const ANALYZE_DEBOUNCE_MS = 380;

const els = {
  docFilename: document.getElementById("doc-filename"),
  syncStatus: document.getElementById("sync-status"),
  fileInput: document.getElementById("file-input"),
  btnUpload: document.getElementById("btn-upload"),
  btnUndo: document.getElementById("btn-undo"),
  btnRedo: document.getElementById("btn-redo"),
  btnOpenDict: document.getElementById("btn-open-dict"),
  dictBadgeCount: document.getElementById("dict-badge-count"),
  btnOpenSettings: document.getElementById("btn-open-settings"),
  btnCopy: document.getElementById("btn-copy"),
  exportDropdown: document.getElementById("export-dropdown"),
  btnExportToggle: document.getElementById("btn-export-toggle"),
  exportMenu: document.getElementById("export-menu"),
  globalError: document.getElementById("global-error"),
  globalErrorText: document.getElementById("global-error-text"),
  btnDismissError: document.getElementById("btn-dismiss-error"),
  editorDropzone: document.getElementById("editor-dropzone"),
  dropOverlay: document.getElementById("drop-overlay"),
  editorScroll: document.getElementById("editor-scroll"),
  editorBackdrop: document.getElementById("editor-backdrop"),
  editorTextarea: document.getElementById("editor-textarea"),
  btnClearText: document.getElementById("btn-clear-text"),
  statWords: document.getElementById("stat-words"),
  statSentences: document.getElementById("stat-sentences"),
  statParagraphs: document.getElementById("stat-paragraphs"),
  statReading: document.getElementById("stat-reading"),
  inspectorTotal: document.getElementById("inspector-total"),
  btnApplyAllSafe: document.getElementById("btn-apply-all-safe"),
  categoryFilters: document.getElementById("category-filters"),
  confidenceFilter: document.getElementById("confidence-filter"),
  btnRestoreDismissed: document.getElementById("btn-restore-dismissed"),
  inspectorList: document.getElementById("inspector-list"),
  dictionaryModal: document.getElementById("dictionary-modal"),
  btnCloseDict: document.getElementById("btn-close-dict"),
  dictTabs: document.getElementById("dict-tabs"),
  panelWhitelist: document.getElementById("panel-whitelist"),
  panelCustom: document.getElementById("panel-custom"),
  formAddWhitelist: document.getElementById("form-add-whitelist"),
  inputWhitelistWord: document.getElementById("input-whitelist-word"),
  searchWhitelist: document.getElementById("search-whitelist"),
  whitelistItems: document.getElementById("whitelist-items"),
  formAddCustom: document.getElementById("form-add-custom"),
  inputCustomSource: document.getElementById("input-custom-source"),
  inputCustomSuggestion: document.getElementById("input-custom-suggestion"),
  searchCustom: document.getElementById("search-custom"),
  customItems: document.getElementById("custom-items"),
  dictBuiltinSummary: document.getElementById("dict-builtin-summary"),
  settingsModal: document.getElementById("settings-modal"),
  btnCloseSettings: document.getElementById("btn-close-settings"),
  formSettings: document.getElementById("form-settings"),
  cfgMaxSentence: document.getElementById("cfg-max-sentence"),
  cfgMaxParagraph: document.getElementById("cfg-max-paragraph"),
  cfgMinRepetition: document.getElementById("cfg-min-repetition"),
  cfgMinWordLen: document.getElementById("cfg-min-word-len"),
  btnResetSettings: document.getElementById("btn-reset-settings"),
  toastContainer: document.getElementById("toast-container"),
};

const appState = {
  filename: null,
  config: { ...DEFAULT_CONFIG },
  allIssues: [],
  dismissedKeys: new Set(),
  activeIssueId: null,
  isAnalyzing: false,
  debounceTimer: null,
  abortController: null,
  requestSeq: 0,
};

function makeDismissKey(issue) {
  return `${issue.rule_id}|${issue.paragraph_index}|${(issue.original || "").trim().toLowerCase()}`;
}

function setSyncStatus(state, label) {
  els.syncStatus.dataset.state = state;
  els.syncStatus.textContent = label;
}

function showError(message) {
  els.globalErrorText.textContent = message;
  els.globalError.hidden = false;
}

function clearError() {
  els.globalError.hidden = true;
  els.globalErrorText.textContent = "";
}

function showToast(message, variant = "info") {
  const toast = document.createElement("div");
  toast.className =
    variant === "error"
      ? "toast toast-error"
      : variant === "success"
      ? "toast toast-success"
      : "toast";
  toast.textContent = message;
  els.toastContainer.appendChild(toast);

  window.setTimeout(() => {
    toast.remove();
  }, 3200);
}

function updateStats(stats) {
  if (!stats) {
    els.statWords.textContent = "0";
    els.statSentences.textContent = "0";
    els.statParagraphs.textContent = "0";
    els.statReading.textContent = "0.0";
    return;
  }
  els.statWords.textContent = String(stats.word_count ?? 0);
  els.statSentences.textContent = String(stats.sentence_count ?? 0);
  els.statParagraphs.textContent = String(stats.paragraph_count ?? 0);
  els.statReading.textContent = Number(stats.reading_time_minutes ?? 0).toFixed(1);
}

function updateDocumentButtons(hasText) {
  els.btnCopy.disabled = !hasText;
  els.btnExportToggle.disabled = !hasText;
  els.btnClearText.disabled = !hasText;
  if (!hasText) {
    closeExportMenu();
  }
}

function getActiveAndVisibleIssues() {
  const activeIssues = [];
  let dismissedCount = 0;

  for (const issue of appState.allIssues) {
    if (appState.dismissedKeys.has(makeDismissKey(issue))) {
      dismissedCount += 1;
    } else {
      activeIssues.push(issue);
    }
  }

  const { category, confidence } = inspector.getFilters();
  const visibleIssues = activeIssues.filter((issue) => {
    if (category !== "all" && issue.category !== category) {
      return false;
    }
    if (confidence !== "all" && issue.confidence !== confidence) {
      return false;
    }
    return true;
  });

  return { activeIssues, visibleIssues, dismissedCount };
}

function renderAnalysisViews() {
  const hasText = editor.getText().trim().length > 0;
  const { activeIssues, visibleIssues, dismissedCount } =
    getActiveAndVisibleIssues();

  if (
    appState.activeIssueId &&
    !activeIssues.some((item) => item.id === appState.activeIssueId)
  ) {
    appState.activeIssueId = null;
  }

  editor.renderHighlights(visibleIssues, appState.activeIssueId);
  inspector.render({
    hasText,
    isLoading: appState.isAnalyzing,
    activeIssues,
    visibleIssues,
    activeIssueId: appState.activeIssueId,
    dismissedCount,
  });
}

function selectIssue(issueId, { fromEditor = false, fromInspector = false } = {}) {
  appState.activeIssueId = issueId;
  const { visibleIssues } = getActiveAndVisibleIssues();

  // Jika pengguna mengklik kata di editor yang tersembunyi oleh filter, tetap sorot di editor.
  editor.renderHighlights(visibleIssues, appState.activeIssueId);
  inspector.setActiveCard(issueId, { scrollIntoView: fromEditor });

  if (fromInspector) {
    editor.scrollToIssue(issueId);
  }
}

function cancelPendingAnalysis() {
  if (appState.debounceTimer !== null) {
    window.clearTimeout(appState.debounceTimer);
    appState.debounceTimer = null;
  }
  if (appState.abortController) {
    appState.abortController.abort();
    appState.abortController = null;
  }
}

async function runAnalysisNow() {
  cancelPendingAnalysis();

  const text = editor.getText();
  const hasText = text.trim().length > 0;
  updateDocumentButtons(hasText);

  if (!hasText) {
    appState.allIssues = [];
    appState.activeIssueId = null;
    appState.isAnalyzing = false;
    updateStats(null);
    setSyncStatus("idle", "Siap");
    renderAnalysisViews();
    return;
  }

  const seq = ++appState.requestSeq;
  const controller = new AbortController();
  appState.abortController = controller;
  appState.isAnalyzing = true;
  setSyncStatus("loading", "Memeriksa...");
  renderAnalysisViews();

  try {
    const result = await analyzeText(text, appState.config, controller.signal);
    if (seq !== appState.requestSeq) {
      return;
    }
    clearError();
    appState.allIssues = Array.isArray(result.issues) ? result.issues : [];
    appState.isAnalyzing = false;
    updateStats(result.stats);
    setSyncStatus("synced", "Tersinkron");
    renderAnalysisViews();
  } catch (err) {
    if (controller.signal.aborted || seq !== appState.requestSeq) {
      return;
    }
    appState.isAnalyzing = false;
    setSyncStatus("error", "Gagal");
    showError(err.message || "Terjadi kesalahan saat menganalisis naskah.");
    renderAnalysisViews();
  }
}

function scheduleAnalysis({ immediate = false } = {}) {
  const hasText = editor.getText().trim().length > 0;
  updateDocumentButtons(hasText);

  if (!hasText || immediate) {
    runAnalysisNow();
    return;
  }

  if (appState.debounceTimer !== null) {
    window.clearTimeout(appState.debounceTimer);
  }
  setSyncStatus("loading", "Mengetik...");
  appState.debounceTimer = window.setTimeout(() => {
    appState.debounceTimer = null;
    runAnalysisNow();
  }, ANALYZE_DEBOUNCE_MS);
}

const editor = createEditorController({
  textareaEl: els.editorTextarea,
  backdropEl: els.editorBackdrop,
  scrollEl: els.editorScroll,
  onTextChange: (_nextText, { immediate }) => {
    scheduleAnalysis({ immediate });
  },
  onSelectIssue: (issueId) => {
    selectIssue(issueId, { fromEditor: true });
  },
  onHistoryChange: ({ canUndo, canRedo }) => {
    els.btnUndo.disabled = !canUndo;
    els.btnRedo.disabled = !canRedo;
  },
});

const inspector = createInspectorController({
  listEl: els.inspectorList,
  totalBadgeEl: els.inspectorTotal,
  applyAllSafeBtn: els.btnApplyAllSafe,
  categoryFiltersEl: els.categoryFilters,
  confidenceFilterEl: els.confidenceFilter,
  restoreDismissedBtn: els.btnRestoreDismissed,
  onSelectIssue: (issueId) => {
    selectIssue(issueId, { fromInspector: true });
  },
  onApplyIssue: (issue) => {
    if (typeof issue.suggestion !== "string") {
      return;
    }
    const updated = editor.applyReplacement(
      issue.start,
      issue.end,
      issue.suggestion,
      issue.original
    );
    if (updated !== null) {
      showToast("Perbaikan diterapkan.", "success");
    } else {
      showToast("Teks sudah berubah. Tunggu pemeriksaan ulang lalu coba lagi.", "info");
    }
  },
  onDismissIssue: (issue) => {
    appState.dismissedKeys.add(makeDismissKey(issue));
    if (appState.activeIssueId === issue.id) {
      appState.activeIssueId = null;
    }
    renderAnalysisViews();
  },
  onWhitelistIssue: async (word) => {
    try {
      await dictionaryUI.addWordToWhitelist(word);
    } catch (err) {
      showError(err.message || "Gagal menambahkan kata ke whitelist.");
    }
  },
  onApplyAllSafe: () => {
    const { activeIssues } = getActiveAndVisibleIssues();
    const safeIssues = activeIssues.filter(
      (item) => item.replacement_safe && typeof item.suggestion === "string"
    );
    if (safeIssues.length === 0) {
      return;
    }
    const { appliedCount } = editor.applyBatchReplacements(safeIssues);
    if (appliedCount > 0) {
      showToast(`${appliedCount} perbaikan aman diterapkan.`, "success");
    }
  },
  onRestoreDismissed: () => {
    appState.dismissedKeys.clear();
    renderAnalysisViews();
    showToast("Semua temuan yang diabaikan ditampilkan kembali.", "info");
  },
  onFilterChange: () => {
    renderAnalysisViews();
  },
});

const dictionaryUI = createDictionaryUI({
  modalEl: els.dictionaryModal,
  closeBtn: els.btnCloseDict,
  tabsEl: els.dictTabs,
  panelWhitelistEl: els.panelWhitelist,
  panelCustomEl: els.panelCustom,
  formWhitelistEl: els.formAddWhitelist,
  inputWhitelistEl: els.inputWhitelistWord,
  searchWhitelistEl: els.searchWhitelist,
  listWhitelistEl: els.whitelistItems,
  formCustomEl: els.formAddCustom,
  inputCustomSourceEl: els.inputCustomSource,
  inputCustomSuggestionEl: els.inputCustomSuggestion,
  searchCustomEl: els.searchCustom,
  listCustomEl: els.customItems,
  builtinSummaryEl: els.dictBuiltinSummary,
  badgeCountEl: els.dictBadgeCount,
  onChanged: () => {
    if (editor.getText().trim().length > 0) {
      runAnalysisNow();
    }
  },
  onNotify: (message, variant) => showToast(message, variant),
  onError: (message) => showError(message),
});

/* Upload & Drag-and-Drop */
async function handleUploadFile(file) {
  if (!file) {
    return;
  }
  clearError();
  setSyncStatus("loading", "Membaca file...");
  try {
    const res = await uploadDocument(file);
    appState.filename = res.filename;
    appState.dismissedKeys.clear();
    appState.activeIssueId = null;
    els.docFilename.textContent = res.filename;

    editor.resetHistory(res.text);
    editor.setText(res.text, {
      recordHistory: false,
      cursorPos: 0,
      triggerChange: true,
      immediateAnalyze: true,
    });
    showToast(`File "${res.filename}" dimuat (${res.word_count} kata).`, "success");
  } catch (err) {
    setSyncStatus("error", "Gagal unggah");
    showError(err.message || "File tidak dapat dibaca.");
  }
}

els.btnUpload.addEventListener("click", () => {
  els.fileInput.click();
});

els.fileInput.addEventListener("change", () => {
  const file = els.fileInput.files && els.fileInput.files[0];
  els.fileInput.value = "";
  handleUploadFile(file);
});

let dragCounter = 0;

els.editorDropzone.addEventListener("dragenter", (event) => {
  event.preventDefault();
  dragCounter += 1;
  els.dropOverlay.hidden = false;
});

els.editorDropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
});

els.editorDropzone.addEventListener("dragleave", (event) => {
  event.preventDefault();
  dragCounter = Math.max(0, dragCounter - 1);
  if (dragCounter === 0) {
    els.dropOverlay.hidden = true;
  }
});

els.editorDropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  dragCounter = 0;
  els.dropOverlay.hidden = true;
  const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
  if (file) {
    handleUploadFile(file);
  }
});

/* Undo / Redo & Clear */
els.btnUndo.addEventListener("click", () => {
  editor.undo();
  editor.focus();
});

els.btnRedo.addEventListener("click", () => {
  editor.redo();
  editor.focus();
});

els.btnClearText.addEventListener("click", () => {
  if (!editor.getText()) {
    return;
  }
  appState.filename = null;
  appState.dismissedKeys.clear();
  appState.activeIssueId = null;
  els.docFilename.textContent = "Naskah baru";
  editor.setText("", {
    recordHistory: true,
    cursorPos: 0,
    triggerChange: true,
    immediateAnalyze: true,
  });
  editor.focus();
  showToast("Area naskah dibersihkan.", "info");
});

/* Copy & Export */
els.btnCopy.addEventListener("click", async () => {
  const text = editor.getText();
  if (!text.trim()) {
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
    showToast("Teks hasil suntingan disalin ke clipboard.", "success");
  } catch {
    els.editorTextarea.select();
    document.execCommand("copy");
    showToast("Teks disalin ke clipboard.", "success");
  }
});

function closeExportMenu() {
  els.exportMenu.hidden = true;
  els.btnExportToggle.setAttribute("aria-expanded", "false");
}

els.btnExportToggle.addEventListener("click", (event) => {
  event.stopPropagation();
  const nextHidden = !els.exportMenu.hidden;
  els.exportMenu.hidden = nextHidden;
  els.btnExportToggle.setAttribute("aria-expanded", String(!nextHidden));
});

els.exportMenu.addEventListener("click", async (event) => {
  const item = event.target.closest("button[data-export-format]");
  if (!item) {
    return;
  }
  closeExportMenu();

  const format = item.dataset.exportFormat;
  const text = editor.getText();
  if (!text.trim()) {
    return;
  }

  clearError();
  setSyncStatus("loading", "Menyiapkan file...");
  try {
    const { blob, filename } = await exportDocument({
      text,
      format,
      filename: appState.filename,
      config: appState.config,
    });

    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);

    setSyncStatus("synced", "Tersinkron");
    showToast(`Berhasil mengunduh "${filename}".`, "success");
  } catch (err) {
    setSyncStatus("error", "Gagal ekspor");
    showError(err.message || "Gagal menyiapkan file unduhan.");
  }
});

document.addEventListener("click", (event) => {
  if (!els.exportMenu.hidden && !els.exportDropdown.contains(event.target)) {
    closeExportMenu();
  }
});

/* Modals: Dictionary & Settings */
els.btnOpenDict.addEventListener("click", () => {
  dictionaryUI.open("whitelist");
});

function syncSettingsInputs() {
  els.cfgMaxSentence.value = String(appState.config.max_sentence_words);
  els.cfgMaxParagraph.value = String(appState.config.max_paragraph_words);
  els.cfgMinRepetition.value = String(appState.config.min_word_repetition);
  els.cfgMinWordLen.value = String(appState.config.min_repetition_word_length);
}

function openSettingsModal() {
  syncSettingsInputs();
  els.settingsModal.hidden = false;
  els.cfgMaxSentence.focus();
}

function closeSettingsModal() {
  els.settingsModal.hidden = true;
}

els.btnOpenSettings.addEventListener("click", openSettingsModal);
els.btnCloseSettings.addEventListener("click", closeSettingsModal);
els.settingsModal.addEventListener("click", (event) => {
  if (event.target === els.settingsModal) {
    closeSettingsModal();
  }
});

els.btnResetSettings.addEventListener("click", () => {
  appState.config = { ...DEFAULT_CONFIG };
  syncSettingsInputs();
  showToast("Pengaturan dikembalikan ke nilai bawaan.", "info");
});

els.formSettings.addEventListener("submit", (event) => {
  event.preventDefault();
  appState.config = {
    max_sentence_words: Number(els.cfgMaxSentence.value) || DEFAULT_CONFIG.max_sentence_words,
    max_paragraph_words: Number(els.cfgMaxParagraph.value) || DEFAULT_CONFIG.max_paragraph_words,
    min_word_repetition: Number(els.cfgMinRepetition.value) || DEFAULT_CONFIG.min_word_repetition,
    min_repetition_word_length:
      Number(els.cfgMinWordLen.value) || DEFAULT_CONFIG.min_repetition_word_length,
  };
  closeSettingsModal();
  showToast("Pengaturan aturan diperbarui.", "success");
  if (editor.getText().trim().length > 0) {
    runAnalysisNow();
  }
});

els.btnDismissError.addEventListener("click", clearError);

/* Global Keyboard Shortcuts */
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (!els.exportMenu.hidden) {
      closeExportMenu();
    }
    if (dictionaryUI.isOpen()) {
      dictionaryUI.close();
    }
    if (!els.settingsModal.hidden) {
      closeSettingsModal();
    }
    return;
  }

  const isMod = event.ctrlKey || event.metaKey;
  if (!isMod || document.activeElement !== els.editorTextarea) {
    return;
  }

  const key = event.key.toLowerCase();
  if (key === "z" && !event.shiftKey) {
    event.preventDefault();
    editor.undo();
  } else if (key === "y" || (key === "z" && event.shiftKey)) {
    event.preventDefault();
    editor.redo();
  }
});

/* Initial Boot */
async function bootstrap() {
  updateDocumentButtons(false);
  updateStats(null);
  renderAnalysisViews();

  try {
    await fetchHealth();
    await dictionaryUI.refresh();
    setSyncStatus("idle", "Siap");
  } catch (err) {
    setSyncStatus("error", "Offline");
    showError(
      err.message ||
        "Server lokal Erata belum aktif. Jalankan uvicorn terlebih dahulu."
    );
  }
}

bootstrap();