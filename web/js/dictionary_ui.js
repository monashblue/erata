import {
  addWhitelistWord,
  fetchDictionary,
  removeCustomEntry,
  removeWhitelistWord,
  upsertCustomEntry,
} from "./api.js";

export function createDictionaryUI({
  modalEl,
  closeBtn,
  tabsEl,
  panelWhitelistEl,
  panelCustomEl,
  formWhitelistEl,
  inputWhitelistEl,
  searchWhitelistEl,
  listWhitelistEl,
  formCustomEl,
  inputCustomSourceEl,
  inputCustomSuggestionEl,
  searchCustomEl,
  listCustomEl,
  builtinSummaryEl,
  badgeCountEl,
  onChanged,
  onNotify,
  onError,
}) {
  let state = {
    whitelist: [],
    user_dictionary: {},
    builtin_counts: null,
  };
  let activeTab = "whitelist";

  function updateBadge() {
    const total =
      state.whitelist.length + Object.keys(state.user_dictionary).length;
    badgeCountEl.textContent = String(total);
  }

  function renderBuiltinSummary() {
    const counts = state.builtin_counts;
    if (!counts) {
      builtinSummaryEl.textContent = "Kamus bawaan aktif di server lokal.";
      return;
    }
    builtinSummaryEl.textContent =
      `Kamus bawaan: ${counts.kbbi} KBBI · ` +
      `${counts.bound_forms_explicit} bentuk terikat · ` +
      `${counts.redundant_phrases} frasa mubazir · ` +
      `${counts.di_ke_prepositions + counts.di_ke_passive_verbs} pola di/ke`;
  }

  function renderWhitelist() {
    const query = searchWhitelistEl.value.trim().toLowerCase();
    const filtered = state.whitelist.filter((word) =>
      word.toLowerCase().includes(query)
    );

    if (filtered.length === 0) {
      const empty = document.createElement("li");
      empty.className = "dict-list-empty";
      empty.textContent = query
        ? "Tidak ada kata whitelist yang cocok dengan pencarian."
        : "Whitelist masih kosong. Tambahkan istilah khusus agar tidak ditandai.";
      listWhitelistEl.replaceChildren(empty);
      return;
    }

    const frag = document.createDocumentFragment();
    for (const word of filtered) {
      const item = document.createElement("li");
      item.className = "dict-list-item";

      const label = document.createElement("span");
      label.className = "token-orig-plain";
      label.textContent = word;

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-ghost";
      delBtn.textContent = "Hapus";
      delBtn.addEventListener("click", () => handleRemoveWhitelist(word));

      item.append(label, delBtn);
      frag.appendChild(item);
    }

    listWhitelistEl.replaceChildren(frag);
  }

  function renderCustomDictionary() {
    const query = searchCustomEl.value.trim().toLowerCase();
    const entries = Object.entries(state.user_dictionary).filter(
      ([source, suggestion]) =>
        source.toLowerCase().includes(query) ||
        suggestion.toLowerCase().includes(query)
    );

    if (entries.length === 0) {
      const empty = document.createElement("li");
      empty.className = "dict-list-empty";
      empty.textContent = query
        ? "Tidak ada entri kamus pribadi yang cocok dengan pencarian."
        : "Kamus pribadi masih kosong. Tambahkan pasangan kata sumber dan saran pilihan Anda.";
      listCustomEl.replaceChildren(empty);
      return;
    }

    const frag = document.createDocumentFragment();
    for (const [source, suggestion] of entries) {
      const item = document.createElement("li");
      item.className = "dict-list-item";

      const pair = document.createElement("div");
      pair.className = "issue-change";
      pair.style.marginBottom = "0";

      const srcSpan = document.createElement("span");
      srcSpan.className = "token-orig";
      srcSpan.textContent = source;

      const arrowSpan = document.createElement("span");
      arrowSpan.className = "token-arrow";
      arrowSpan.textContent = "→";

      const suggSpan = document.createElement("span");
      suggSpan.className = "token-sugg";
      suggSpan.textContent = suggestion;

      pair.append(srcSpan, arrowSpan, suggSpan);

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-ghost";
      delBtn.textContent = "Hapus";
      delBtn.addEventListener("click", () => handleRemoveCustom(source));

      item.append(pair, delBtn);
      frag.appendChild(item);
    }

    listCustomEl.replaceChildren(frag);
  }

  function renderAll() {
    updateBadge();
    renderBuiltinSummary();
    renderWhitelist();
    renderCustomDictionary();
  }

  async function refresh() {
    const data = await fetchDictionary();
    state = {
      whitelist: Array.isArray(data.whitelist) ? data.whitelist : [],
      user_dictionary:
        data.user_dictionary && typeof data.user_dictionary === "object"
          ? data.user_dictionary
          : {},
      builtin_counts: data.builtin_counts || null,
    };
    renderAll();
  }

  async function addWordToWhitelist(word) {
    const trimmed = word.trim();
    if (!trimmed) {
      return;
    }
    const res = await addWhitelistWord(trimmed);
    state.whitelist = Array.isArray(res.whitelist) ? res.whitelist : state.whitelist;
    renderAll();
    if (typeof onNotify === "function") {
      onNotify(`"${res.added}" ditambahkan ke whitelist.`, "success");
    }
    if (typeof onChanged === "function") {
      onChanged();
    }
  }

  async function handleRemoveWhitelist(word) {
    try {
      const res = await removeWhitelistWord(word);
      state.whitelist = Array.isArray(res.whitelist) ? res.whitelist : [];
      renderAll();
      if (typeof onNotify === "function") {
        onNotify(`"${res.removed}" dihapus dari whitelist.`, "info");
      }
      if (typeof onChanged === "function") {
        onChanged();
      }
    } catch (err) {
      if (typeof onError === "function") {
        onError(err.message || "Gagal menghapus kata dari whitelist.");
      }
    }
  }

  async function handleRemoveCustom(source) {
    try {
      const res = await removeCustomEntry(source);
      state.user_dictionary =
        res.user_dictionary && typeof res.user_dictionary === "object"
          ? res.user_dictionary
          : {};
      renderAll();
      if (typeof onNotify === "function") {
        onNotify(`Entri "${res.removed}" dihapus dari kamus pribadi.`, "info");
      }
      if (typeof onChanged === "function") {
        onChanged();
      }
    } catch (err) {
      if (typeof onError === "function") {
        onError(err.message || "Gagal menghapus entri kamus pribadi.");
      }
    }
  }

  function setActiveTab(tabName) {
    activeTab = tabName === "custom" ? "custom" : "whitelist";
    const tabButtons = tabsEl.querySelectorAll("button[data-dict-tab]");
    for (const btn of tabButtons) {
      btn.classList.toggle("is-active", btn.dataset.dictTab === activeTab);
    }
    panelWhitelistEl.hidden = activeTab !== "whitelist";
    panelCustomEl.hidden = activeTab !== "custom";
  }

  function open(initialTab = "whitelist") {
    setActiveTab(initialTab);
    modalEl.hidden = false;
    refresh().catch((err) => {
      if (typeof onError === "function") {
        onError(err.message || "Gagal memuat data kamus.");
      }
    });
    if (activeTab === "whitelist") {
      inputWhitelistEl.focus();
    } else {
      inputCustomSourceEl.focus();
    }
  }

  function close() {
    modalEl.hidden = true;
  }

  function isOpen() {
    return !modalEl.hidden;
  }

  tabsEl.addEventListener("click", (event) => {
    const btn = event.target.closest("button[data-dict-tab]");
    if (!btn) {
      return;
    }
    setActiveTab(btn.dataset.dictTab);
  });

  closeBtn.addEventListener("click", close);
  modalEl.addEventListener("click", (event) => {
    if (event.target === modalEl) {
      close();
    }
  });

  searchWhitelistEl.addEventListener("input", renderWhitelist);
  searchCustomEl.addEventListener("input", renderCustomDictionary);

  formWhitelistEl.addEventListener("submit", async (event) => {
    event.preventDefault();
    const word = inputWhitelistEl.value.trim();
    if (!word) {
      return;
    }
    try {
      await addWordToWhitelist(word);
      inputWhitelistEl.value = "";
      inputWhitelistEl.focus();
    } catch (err) {
      if (typeof onError === "function") {
        onError(err.message || "Gagal menambahkan kata ke whitelist.");
      }
    }
  });

  formCustomEl.addEventListener("submit", async (event) => {
    event.preventDefault();
    const source = inputCustomSourceEl.value.trim();
    const suggestion = inputCustomSuggestionEl.value.trim();
    if (!source || !suggestion) {
      return;
    }
    try {
      const res = await upsertCustomEntry(source, suggestion);
      state.user_dictionary =
        res.user_dictionary && typeof res.user_dictionary === "object"
          ? res.user_dictionary
          : state.user_dictionary;
      renderAll();
      inputCustomSourceEl.value = "";
      inputCustomSuggestionEl.value = "";
      inputCustomSourceEl.focus();
      if (typeof onNotify === "function") {
        onNotify(
          `Kamus pribadi disimpan: "${res.entry.source}" → "${res.entry.suggestion}".`,
          "success"
        );
      }
      if (typeof onChanged === "function") {
        onChanged();
      }
    } catch (err) {
      if (typeof onError === "function") {
        onError(err.message || "Gagal menyimpan entri kamus pribadi.");
      }
    }
  });

  return {
    refresh,
    open,
    close,
    isOpen,
    addWordToWhitelist,
  };
}