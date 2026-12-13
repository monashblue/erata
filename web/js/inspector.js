const CATEGORY_META = {
  kbbi: { label: "KBBI", badgeClass: "badge-kbbi" },
  eyd: { label: "EYD", badgeClass: "badge-eyd" },
  ejaan_mekanis: { label: "Mekanis", badgeClass: "badge-ejaan_mekanis" },
  gaya: { label: "Gaya", badgeClass: "badge-gaya" },
};

function formatVisibleToken(value) {
  if (value === "") {
    return "(hapus)";
  }
  const hasEdgeOrOnlySpace = /^\s|\s$| {2,}/.test(value);
  if (hasEdgeOrOnlySpace) {
    return value.replace(/ /g, "␣");
  }
  return value;
}

function isWhitelistEligible(issue) {
  const trimmed = (issue.original || "").trim();
  if (!trimmed || trimmed.length > 60) {
    return false;
  }
  return (
    issue.category === "kbbi" ||
    issue.category === "eyd" ||
    issue.rule_id === "style_word_repetition"
  );
}

function createEmptyState(title, description) {
  const box = document.createElement("div");
  box.className = "empty-state";

  const heading = document.createElement("strong");
  heading.textContent = title;

  const text = document.createElement("p");
  text.textContent = description;

  box.append(heading, text);
  return box;
}

export function createInspectorController({
  listEl,
  totalBadgeEl,
  applyAllSafeBtn,
  categoryFiltersEl,
  confidenceFilterEl,
  restoreDismissedBtn,
  onSelectIssue,
  onApplyIssue,
  onDismissIssue,
  onWhitelistIssue,
  onApplyAllSafe,
  onRestoreDismissed,
  onFilterChange,
}) {
  let categoryFilter = "all";
  let confidenceFilter = "all";

  categoryFiltersEl.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-category]");
    if (!button) {
      return;
    }
    const nextCategory = button.dataset.category || "all";
    if (nextCategory === categoryFilter) {
      return;
    }
    categoryFilter = nextCategory;
    updateCategoryTabStyles();
    if (typeof onFilterChange === "function") {
      onFilterChange({ category: categoryFilter, confidence: confidenceFilter });
    }
  });

  confidenceFilterEl.addEventListener("change", () => {
    confidenceFilter = confidenceFilterEl.value || "all";
    if (typeof onFilterChange === "function") {
      onFilterChange({ category: categoryFilter, confidence: confidenceFilter });
    }
  });

  applyAllSafeBtn.addEventListener("click", () => {
    if (typeof onApplyAllSafe === "function") {
      onApplyAllSafe();
    }
  });

  restoreDismissedBtn.addEventListener("click", () => {
    if (typeof onRestoreDismissed === "function") {
      onRestoreDismissed();
    }
  });

  function updateCategoryTabStyles() {
    const buttons = categoryFiltersEl.querySelectorAll("button[data-category]");
    for (const btn of buttons) {
      btn.classList.toggle("is-active", btn.dataset.category === categoryFilter);
    }
  }

  function updateCounts(activeIssues, dismissedCount) {
    const counts = {
      all: activeIssues.length,
      kbbi: 0,
      eyd: 0,
      ejaan_mekanis: 0,
      gaya: 0,
    };

    let safeCount = 0;
    for (const issue of activeIssues) {
      if (Object.prototype.hasOwnProperty.call(counts, issue.category)) {
        counts[issue.category] += 1;
      }
      if (issue.replacement_safe && typeof issue.suggestion === "string") {
        safeCount += 1;
      }
    }

    totalBadgeEl.textContent = String(counts.all);

    const countBadges = categoryFiltersEl.querySelectorAll("[data-count-for]");
    for (const el of countBadges) {
      const key = el.dataset.countFor;
      if (key && Object.prototype.hasOwnProperty.call(counts, key)) {
        el.textContent = String(counts[key]);
      }
    }

    applyAllSafeBtn.textContent = `Terapkan Aman (${safeCount})`;
    applyAllSafeBtn.disabled = safeCount === 0;

    if (dismissedCount > 0) {
      restoreDismissedBtn.hidden = false;
      restoreDismissedBtn.textContent = `Tampilkan diabaikan (${dismissedCount})`;
    } else {
      restoreDismissedBtn.hidden = true;
    }
  }

  function buildIssueCard(issue, isActive) {
    const card = document.createElement("article");
    card.className = isActive ? "issue-card is-active" : "issue-card";
    card.dataset.category = issue.category;
    card.dataset.issueId = issue.id;
    card.tabIndex = 0;

    card.addEventListener("click", (event) => {
      if (event.target.closest("button")) {
        return;
      }
      if (typeof onSelectIssue === "function") {
        onSelectIssue(issue.id, { fromInspector: true });
      }
    });

    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        if (event.target.closest("button")) {
          return;
        }
        event.preventDefault();
        if (typeof onSelectIssue === "function") {
          onSelectIssue(issue.id, { fromInspector: true });
        }
      }
    });

    const metaRow = document.createElement("div");
    metaRow.className = "issue-meta";

    const badges = document.createElement("div");
    badges.className = "issue-badges";

    const catInfo = CATEGORY_META[issue.category] || {
      label: issue.category,
      badgeClass: "badge-gaya",
    };

    const catBadge = document.createElement("span");
    catBadge.className = `badge ${catInfo.badgeClass}`;
    catBadge.textContent = catInfo.label;

    const confBadge = document.createElement("span");
    const isHigh = issue.confidence === "high";
    confBadge.className = `badge ${isHigh ? "badge-conf-high" : "badge-conf-review"}`;
    confBadge.textContent = isHigh ? "Aman" : "Tinjau";

    badges.append(catBadge, confBadge);

    const paraLabel = document.createElement("span");
    paraLabel.className = "issue-para";
    paraLabel.textContent = `P${issue.paragraph_index}`;

    metaRow.append(badges, paraLabel);
    card.appendChild(metaRow);

    const hasSuggestion = typeof issue.suggestion === "string";
    if (hasSuggestion || (issue.original && issue.original.length <= 80)) {
      const changeRow = document.createElement("div");
      changeRow.className = "issue-change";

      const origToken = document.createElement("span");
      origToken.className = hasSuggestion ? "token-orig" : "token-orig-plain";
      origToken.textContent = formatVisibleToken(issue.original || "");
      changeRow.appendChild(origToken);

      if (hasSuggestion) {
        const arrow = document.createElement("span");
        arrow.className = "token-arrow";
        arrow.textContent = "→";

        const suggToken = document.createElement("span");
        suggToken.className = "token-sugg";
        suggToken.textContent = formatVisibleToken(issue.suggestion);

        changeRow.append(arrow, suggToken);
      }

      card.appendChild(changeRow);
    }

    const msgEl = document.createElement("p");
    msgEl.className = "issue-message";
    msgEl.textContent = issue.message;
    card.appendChild(msgEl);

    if (issue.context_before) {
      const previewBox = document.createElement("div");
      previewBox.className = "issue-preview";

      const beforeRow = document.createElement("div");
      beforeRow.className = "preview-row";

      const beforeLabel = document.createElement("span");
      beforeLabel.className = "preview-label";
      beforeLabel.textContent = "Sebelum";

      const beforeText = document.createElement("span");
      beforeText.className = "preview-text";
      beforeText.textContent = issue.context_before;

      beforeRow.append(beforeLabel, beforeText);
      previewBox.appendChild(beforeRow);

      if (typeof issue.context_after === "string") {
        const afterRow = document.createElement("div");
        afterRow.className = "preview-row";

        const afterLabel = document.createElement("span");
        afterLabel.className = "preview-label";
        afterLabel.textContent = "Sesudah";

        const afterText = document.createElement("span");
        afterText.className = "preview-text preview-after";
        afterText.textContent = issue.context_after;

        afterRow.append(afterLabel, afterText);
        previewBox.appendChild(afterRow);
      }

      card.appendChild(previewBox);
    }

    const actionsRow = document.createElement("div");
    actionsRow.className = "issue-actions";

    if (hasSuggestion) {
      const applyBtn = document.createElement("button");
      applyBtn.type = "button";
      applyBtn.className = "btn btn-primary";
      applyBtn.textContent = "Terapkan";
      applyBtn.addEventListener("click", () => {
        if (typeof onApplyIssue === "function") {
          onApplyIssue(issue);
        }
      });
      actionsRow.appendChild(applyBtn);
    }

    const dismissBtn = document.createElement("button");
    dismissBtn.type = "button";
    dismissBtn.className = "btn btn-ghost";
    dismissBtn.textContent = "Abaikan";
    dismissBtn.addEventListener("click", () => {
      if (typeof onDismissIssue === "function") {
        onDismissIssue(issue);
      }
    });
    actionsRow.appendChild(dismissBtn);

    if (isWhitelistEligible(issue)) {
      const wlBtn = document.createElement("button");
      wlBtn.type = "button";
      wlBtn.className = "btn btn-ghost";
      wlBtn.textContent = "+ Whitelist";
      wlBtn.title = "Kecualikan kata/frasa ini dari pemeriksaan berikutnya";
      wlBtn.addEventListener("click", () => {
        if (typeof onWhitelistIssue === "function") {
          onWhitelistIssue(issue.original.trim());
        }
      });
      actionsRow.appendChild(wlBtn);
    }

    card.appendChild(actionsRow);
    return card;
  }

  function render({
    hasText,
    isLoading,
    activeIssues,
    visibleIssues,
    activeIssueId,
    dismissedCount,
  }) {
    updateCounts(activeIssues, dismissedCount);

    if (!hasText) {
      listEl.replaceChildren(
        createEmptyState(
          "Belum ada naskah",
          "Unggah file atau ketik teks di panel kiri untuk memulai pemeriksaan ejaan, EYD, KBBI, dan gaya bahasa."
        )
      );
      return;
    }

    if (isLoading && activeIssues.length === 0) {
      listEl.replaceChildren(
        createEmptyState(
          "Memeriksa naskah...",
          "Menjalankan pemeriksaan ejaan mekanis, EYD, KBBI, dan gaya bahasa secara lokal."
        )
      );
      return;
    }

    if (activeIssues.length === 0) {
      listEl.replaceChildren(
        createEmptyState(
          "Naskah bersih",
          "Tidak ada temuan berdasarkan aturan dan kamus aktif saat ini."
        )
      );
      return;
    }

    if (visibleIssues.length === 0) {
      listEl.replaceChildren(
        createEmptyState(
          "Tidak ada temuan pada filter ini",
          "Ubah tab kategori atau filter keyakinan di atas untuk melihat temuan lainnya."
        )
      );
      return;
    }

    const frag = document.createDocumentFragment();
    for (const issue of visibleIssues) {
      frag.appendChild(buildIssueCard(issue, issue.id === activeIssueId));
    }
    listEl.replaceChildren(frag);
  }

  function setActiveCard(issueId, { scrollIntoView = false } = {}) {
    const cards = listEl.querySelectorAll(".issue-card");
    let activeCard = null;
    for (const card of cards) {
      const match = card.dataset.issueId === issueId;
      card.classList.toggle("is-active", match);
      if (match) {
        activeCard = card;
      }
    }
    if (scrollIntoView && activeCard) {
      activeCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  function getFilters() {
    return { category: categoryFilter, confidence: confidenceFilter };
  }

  function resetFilters() {
    categoryFilter = "all";
    confidenceFilter = "all";
    confidenceFilterEl.value = "all";
    updateCategoryTabStyles();
  }

  return {
    render,
    setActiveCard,
    getFilters,
    resetFilters,
  };
}