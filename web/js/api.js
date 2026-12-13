export class ApiError extends Error {
  constructor(message, { status = 0, code = "network_error" } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function parseErrorResponse(response) {
  let code = `http_${response.status}`;
  let message = `Permintaan gagal (HTTP ${response.status}).`;

  try {
    const data = await response.json();
    if (data && data.error) {
      code = data.error.code || code;
      message = data.error.message || message;
    } else if (data && typeof data.detail === "string") {
      message = data.detail;
    }
  } catch {
    // Abaikan kegagalan parse JSON bila body bukan JSON.
  }

  return new ApiError(message, { status: response.status, code });
}

async function requestJson(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new ApiError(
      "Tidak dapat terhubung ke server lokal SuntingLokal. Pastikan uvicorn masih berjalan."
    );
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return response.json();
}

export function fetchHealth() {
  return requestJson("/api/health");
}

export function uploadDocument(file) {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson("/api/upload", {
    method: "POST",
    body: formData,
  });
}

export function analyzeText(text, config = null, signal = undefined) {
  const payload = { text };
  if (config) {
    payload.config = config;
  }
  return requestJson("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
}

export function fetchDictionary() {
  return requestJson("/api/dictionary");
}

export function addWhitelistWord(word) {
  return requestJson("/api/dictionary/whitelist", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ word }),
  });
}

export function removeWhitelistWord(word) {
  const params = new URLSearchParams({ word });
  return requestJson(`/api/dictionary/whitelist?${params.toString()}`, {
    method: "DELETE",
  });
}

export function upsertCustomEntry(source, suggestion) {
  return requestJson("/api/dictionary/custom", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source, suggestion }),
  });
}

export function removeCustomEntry(source) {
  const params = new URLSearchParams({ source });
  return requestJson(`/api/dictionary/custom?${params.toString()}`, {
    method: "DELETE",
  });
}

function extractFilenameFromHeader(headerValue, fallbackName) {
  if (!headerValue) {
    return fallbackName;
  }

  const utf8Match = headerValue.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  if (utf8Match && utf8Match[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim());
    } catch {
      // Lanjut ke fallback ASCII bila decode gagal.
    }
  }

  const asciiMatch = headerValue.match(/filename\s*=\s*"([^"]+)"/i);
  if (asciiMatch && asciiMatch[1]) {
    return asciiMatch[1].trim();
  }

  return fallbackName;
}

export async function exportDocument({ text, format, filename = null, config = null }) {
  const payload = { text, format };
  if (filename) {
    payload.filename = filename;
  }
  if (config) {
    payload.config = config;
  }

  let response;
  try {
    response = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new ApiError(
      "Tidak dapat terhubung ke server lokal saat menyiapkan file unduhan."
    );
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const blob = await response.blob();
  const extMap = {
    docx: "docx",
    txt: "txt",
    md: "md",
    report_md: "md",
  };
  const fallback = `naskah-suntingan.${extMap[format] || "txt"}`;
  const resolvedName = extractFilenameFromHeader(
    response.headers.get("Content-Disposition"),
    fallback
  );

  return { blob, filename: resolvedName };
}