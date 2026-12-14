const MAX_HISTORY_ENTRIES = 100;

const BLOCK_STYLE_RULES = new Set([
  "style_dense_paragraph",
  "style_long_sentence",
]);

const CATEGORY_VISUAL_PRIORITY = {
  kbbi: 40,
  eyd: 30,
  ejaan_mekanis: 25,
  gaya: 10,
};

function getVisualRank(issue, activeIssueId) {
  if (issue.id === activeIssueId) {
    return 1000;
  }
  const base = CATEGORY_VISUAL_PRIORITY[issue.category] || 0;
  const blockPenalty = BLOCK_STYLE_RULES.has(issue.rule_id) ? -100 : 0;
  return base + blockPenalty;
}

function getClickRank(issue) {
  const spanLength = Math.max(1, issue.end - issue.start);
  const blockPenalty = BLOCK_STYLE_RULES.has(issue.rule_id) ? 1_000_000 : 0;
  return blockPenalty + spanLength;
}

export function createEditorController({
  textareaEl,
  backdropEl,
  scrollEl,
  onTextChange,
  onSelectIssue,
  onHistoryChange,
}) {
  let currentIssues = [];
  let activeIssueId = null;

  let history = [""];
  let historyIndex = 0;
  let lastTypedTimestamp = 0;

  function notifyHistory() {
    if (typeof onHistoryChange === "function") {
      onHistoryChange({
        canUndo: historyIndex > 0,
        canRedo: historyIndex < history.length - 1,
      });
    }
  }

  function pushHistory(text, { coalesceTyping = false } = {}) {
    if (history[historyIndex] === text) {
      return;
    }

    const now = Date.now();
    // Gabungkan ketikan berurutan cepat (< 700ms) agar Undo tidak per satu huruf.
    if (
      coalesceTyping &&
      historyIndex === history.length - 1 &&
      historyIndex > 0 &&
      now - lastTypedTimestamp < 700
    ) {
      history[historyIndex] = text;
      lastTypedTimestamp = now;
      notifyHistory();
      return;
    }

    history = history.slice(0, historyIndex + 1);
    history.push(text);
    if (history.length > MAX_HISTORY_ENTRIES) {
      history.shift();
    }
    historyIndex = history.length - 1;
    lastTypedTimestamp = coalesceTyping ? now : 0;
    notifyHistory();
  }

  function renderPlainBackdrop(text) {
    const frag = document.createDocumentFragment();
    frag.appendChild(document.createTextNode(text));
    // Tambah zero-width space agar baris kosong terakhir menyamakan tinggi textarea.
    if (text.endsWith("\n") || text.length === 0) {
      frag.appendChild(document.createTextNode("\u200b"));
    }
    backdropEl.replaceChildren(frag);
  }

  function renderHighlights(issues = [], nextActiveId = null) {
    currentIssues = Array.isArray(issues) ? issues : [];
    activeIssueId = nextActiveId;

    const text = textareaEl.value;
    if (!text || currentIssues.length === 0) {
      renderPlainBackdrop(text);
      return;
    }

    const validIssues = currentIssues.filter(
      (item) =>
        Number.isInteger(item.start) &&
        Number.isInteger(item.end) &&
        item.start >= 0 &&
        item.end > item.start &&
        item.end <= text.length
    );

    if (validIssues.length === 0) {
      renderPlainBackdrop(text);
      return;
    }

    const pointSet = new Set([0, text.length]);
    for (const issue of validIssues) {
      pointSet.add(issue.start);
      pointSet.add(issue.end);
    }
    const points = Array.from(pointSet).sort((a, b) => a - b);

    const frag = document.createDocumentFragment();

    for (let i = 0; i < points.length - 1; i += 1) {
      const segStart = points[i];
      const segEnd = points[i + 1];
      if (segEnd <= segStart) {
        continue;
      }

      const covering = validIssues.filter(
        (item) => item.start <= segStart && item.end >= segEnd
      );
      const sliceText = text.slice(segStart, segEnd);

      if (covering.length === 0) {
        frag.appendChild(document.createTextNode(sliceText));
        continue;
      }

      covering.sort(
        (a, b) => getVisualRank(b, activeIssueId) - getVisualRank(a, activeIssueId)
      );
      const winner = covering[0];

      const mark = document.createElement("mark");
      const isBlock = BLOCK_STYLE_RULES.has(winner.rule_id);
      const classes = [
        "hl",
        isBlock ? "hl-gaya-block" : `hl-${winner.category}`,
      ];
      if (winner.id === activeIssueId) {
        classes.push("hl-active");
      }

      mark.className = classes.join(" ");
      mark.dataset.issueId = winner.id;
      mark.textContent = sliceText;
      frag.appendChild(mark);
    }

    if (text.endsWith("\n")) {
      frag.appendChild(document.createTextNode("\u200b"));
    }

    backdropEl.replaceChildren(frag);
  }

  function findIssueAtOffset(pos) {
    if (currentIssues.length === 0) {
      return null;
    }
    const matches = currentIssues.filter(
      (item) => pos >= item.start && pos <= item.end
    );
    if (matches.length === 0) {
      return null;
    }
    matches.sort((a, b) => getClickRank(a) - getClickRank(b));
    return matches[0];
  }

  function handleCaretInspect() {
    if (textareaEl.selectionStart !== textareaEl.selectionEnd) {
      return;
    }
    const hit = findIssueAtOffset(textareaEl.selectionStart);
    if (hit && typeof onSelectIssue === "function") {
      onSelectIssue(hit.id, { fromEditor: true });
    }
  }

  textareaEl.addEventListener("input", () => {
    const nextText = textareaEl.value;
    pushHistory(nextText, { coalesceTyping: true });
    // Hapus sorotan lama sementara sampai hasil analisis baru tiba agar offset tidak meleset.
    currentIssues = [];
    renderPlainBackdrop(nextText);
    if (typeof onTextChange === "function") {
      onTextChange(nextText, { immediate: false });
    }
  });

  textareaEl.addEventListener("click", handleCaretInspect);
  textareaEl.addEventListener("keyup", (event) => {
    if (
      event.key === "ArrowLeft" ||
      event.key === "ArrowRight" ||
      event.key === "ArrowUp" ||
      event.key === "ArrowDown"
    ) {
      handleCaretInspect();
    }
  });

  function setText(
    nextText,
    {
      recordHistory = true,
      cursorPos = null,
      triggerChange = true,
      immediateAnalyze = true,
    } = {}
  ) {
    const safeText = typeof nextText === "string" ? nextText : "";
    textareaEl.value = safeText;
    if (recordHistory) {
      pushHistory(safeText, { coalesceTyping: false });
    }
    currentIssues = [];
    renderPlainBackdrop(safeText);

    if (typeof cursorPos === "number") {
      const clamped = Math.max(0, Math.min(safeText.length, cursorPos));
      textareaEl.setSelectionRange(clamped, clamped);
    }

    if (triggerChange && typeof onTextChange === "function") {
      onTextChange(safeText, { immediate: immediateAnalyze });
    }
  }

  function applyReplacement(start, end, suggestion, original) {
    const current = textareaEl.value;
    if (start < 0 || end < start || end > current.length) {
      return null;
    }
    // Tolak jika teks di posisi itu sudah berubah sejak analisis terakhir.
    if (typeof original === "string" && current.slice(start, end) !== original) {
      return null;
    }
    const nextText = `${current.slice(0, start)}${suggestion}${current.slice(end)}`;
    const nextCursor = start + suggestion.length;
    setText(nextText, {
      recordHistory: true,
      cursorPos: nextCursor,
      triggerChange: true,
      immediateAnalyze: true,
    });
    return nextText;
  }

  function applyBatchReplacements(replacements) {
    const current = textareaEl.value;
    const valid = replacements
      .filter(
        (item) =>
          item &&
          typeof item.suggestion === "string" &&
          item.start >= 0 &&
          item.end >= item.start &&
          item.end <= current.length &&
          current.slice(item.start, item.end) === item.original
      )
      .sort((a, b) => b.start - a.start || b.end - a.end);

    if (valid.length === 0) {
      return { text: current, appliedCount: 0 };
    }

    // Terapkan dari belakang ke depan agar offset lebih awal tidak bergeser.
    let updated = current;
    let lowestOccupiedStart = updated.length + 1;
    let appliedCount = 0;

    for (const item of valid) {
      if (item.end > lowestOccupiedStart) {
        continue;
      }
      updated = `${updated.slice(0, item.start)}${item.suggestion}${updated.slice(item.end)}`;
      lowestOccupiedStart = item.start;
      appliedCount += 1;
    }

    if (appliedCount > 0) {
      setText(updated, {
        recordHistory: true,
        triggerChange: true,
        immediateAnalyze: true,
      });
    }

    return { text: updated, appliedCount };
  }

  function undo() {
    if (historyIndex <= 0) {
      return false;
    }
    historyIndex -= 1;
    const restored = history[historyIndex];
    setText(restored, {
      recordHistory: false,
      triggerChange: true,
      immediateAnalyze: true,
    });
    notifyHistory();
    return true;
  }

  function redo() {
    if (historyIndex >= history.length - 1) {
      return false;
    }
    historyIndex += 1;
    const restored = history[historyIndex];
    setText(restored, {
      recordHistory: false,
      triggerChange: true,
      immediateAnalyze: true,
    });
    notifyHistory();
    return true;
  }

  function resetHistory(initialText = "") {
    history = [initialText];
    historyIndex = 0;
    lastTypedTimestamp = 0;
    notifyHistory();
  }

  function scrollToIssue(issueId) {
    if (!issueId || !scrollEl) {
      return;
    }
    const targetMark = backdropEl.querySelector(
      `mark[data-issue-id="${CSS.escape(issueId)}"]`
    );
    if (!targetMark) {
      return;
    }
    const containerRect = scrollEl.getBoundingClientRect();
    const markRect = targetMark.getBoundingClientRect();
    const relativeTop = markRect.top - containerRect.top + scrollEl.scrollTop;
    const desiredTop = Math.max(0, relativeTop - scrollEl.clientHeight * 0.35);
    scrollEl.scrollTo({ top: desiredTop, behavior: "smooth" });
  }

  const stageEl = textareaEl.closest(".editor-stage");
  if (stageEl) {
    stageEl.classList.add("is-enhanced");
  }
  renderPlainBackdrop(textareaEl.value);
  notifyHistory();

  return {
    getText: () => textareaEl.value,
    setText,
    applyReplacement,
    applyBatchReplacements,
    renderHighlights,
    scrollToIssue,
    undo,
    redo,
    resetHistory,
    canUndo: () => historyIndex > 0,
    canRedo: () => historyIndex < history.length - 1,
    focus: () => textareaEl.focus(),
  };
}