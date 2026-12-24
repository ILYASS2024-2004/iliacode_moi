const API_BASE =
  import.meta.env.VITE_API_URL ||
  (typeof window !== "undefined" && (window.location.port === "3000" || window.location.port === "5173")
    ? "http://127.0.0.1:8000"
    : "");

async function fetchJson(path, options = {}) {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `Erreur HTTP ${resp.status}`);
  }
  return data;
}

export const api = {
  health: () => fetchJson("/api/health"),
  repoTree: (role) => fetchJson(`/api/repo/tree?role=${encodeURIComponent(role)}`),
  repoFile: (chemin, role, debut = 1, fin = 500) =>
    fetchJson(
      `/api/repo/file?chemin=${encodeURIComponent(chemin)}&role=${encodeURIComponent(role)}&debut=${debut}&fin=${fin}`
    ),
  runPytest: (fichier_test, role) =>
    fetchJson("/api/repo/pytest", {
      method: "POST",
      body: JSON.stringify({ fichier_test, role }),
    }),
  getMemory: (userId, role) =>
    fetchJson(`/api/memory/${encodeURIComponent(userId)}/${encodeURIComponent(role)}`),
  resetMemory: (userId, role) =>
    fetchJson(`/api/memory/${encodeURIComponent(userId)}/${encodeURIComponent(role)}`, {
      method: "DELETE",
    }),
  metricsEval: () => fetchJson("/api/metrics/eval"),
  metricsSecurity: () => fetchJson("/api/metrics/security"),
  auditLogs: (limite = 40) => fetchJson(`/api/audit/logs?limite=${limite}`),
  runRedTeam: (attaque, role) =>
    fetchJson("/api/redteam/run", {
      method: "POST",
      body: JSON.stringify({ attaque, role }),
    }),
  runRedTeamSuite: () => fetchJson("/api/redteam/suite", { method: "POST" }),

  async streamChat(payload, { onMeta, onAgent, onToken, onDone }) {
    const resp = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || `Erreur HTTP ${resp.status}`);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";

      for (const block of blocks) {
        const lines = block.split("\n");
        let eventType = "message";
        let dataStr = "";
        for (const l of lines) {
          if (l.startsWith("event:")) eventType = l.slice(6).trim();
          if (l.startsWith("data:")) dataStr += l.slice(5).trim();
        }
        if (!dataStr) continue;
        try {
          const parsed = JSON.parse(dataStr);
          if (eventType === "meta" && onMeta) onMeta(parsed);
          if (eventType === "agent" && onAgent) onAgent(parsed);
          if (eventType === "token" && onToken) onToken(parsed.delta || "");
          if (eventType === "done" && onDone) onDone(parsed);
        } catch {
          // ignore partial chunks
        }
      }
    }
  },
};
