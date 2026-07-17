"use client";

import { useEffect, useState } from "react";

type ProviderInfo = {
  provider: string;
  model: string | null;
  anthropicSdkAvailable: boolean;
  openaiSdkAvailable: boolean;
};

const STORAGE_KEY = "evidence-intel-llm-config";
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

type StoredConfig = {
  provider: "anthropic" | "openai" | "heuristic";
  apiKey?: string;
  model?: string;
};

export function SettingsPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [info, setInfo] = useState<ProviderInfo | null>(null);
  const [provider, setProvider] = useState<"anthropic" | "openai" | "heuristic">("heuristic");
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/settings/llm-provider`).then((r) => r.json()).then(setInfo).catch(() => {});
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored) {
        const c: StoredConfig = JSON.parse(stored);
        setProvider(c.provider);
        if (c.apiKey) setApiKey(c.apiKey);
        if (c.model) setModel(c.model);
      }
    } catch {
      // ignore corrupted local storage
    }
  }, []);

  async function save() {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/settings/llm-provider`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, apiKey: provider === "heuristic" ? undefined : apiKey, model: model || undefined })
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.error?.message ?? body.detail ?? `HTTP ${res.status}`);
      }
      // Persist only what the user chose. The key never leaves localStorage.
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ provider, apiKey: apiKey || undefined, model: model || undefined }));
      setMsg(body.message ?? "Provider updated.");
      const fresh = await fetch(`${API_BASE}/api/settings/llm-provider`).then((r) => r.json());
      setInfo(fresh);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  if (!open) return null;

  return (
    <aside className="settings-drawer" role="dialog" aria-label="LLM provider settings">
      <header className="settings-header">
        <h2>LLM Provider</h2>
        <button onClick={onClose} aria-label="Close settings" className="close-btn">×</button>
      </header>

      <div className="settings-status">
        <strong>Active:</strong> {info?.provider ?? "loading…"}
        {info?.model ? <span className="muted small"> · {info.model}</span> : null}
      </div>

      <div className="settings-field">
        <label>Provider</label>
        <select value={provider} onChange={(e) => setProvider(e.target.value as any)}>
          <option value="heuristic">Heuristic (no API key, conservative quote-only)</option>
          <option value="anthropic" disabled={!info?.anthropicSdkAvailable}>
            Anthropic (Claude){!info?.anthropicSdkAvailable ? " — SDK missing" : ""}
          </option>
          <option value="openai" disabled={!info?.openaiSdkAvailable}>
            OpenAI{!info?.openaiSdkAvailable ? " — SDK missing" : ""}
          </option>
        </select>
      </div>

      {provider !== "heuristic" ? (
        <>
          <div className="settings-field">
            <label>API key</label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={provider === "anthropic" ? "sk-ant-..." : "sk-..."}
              autoComplete="off"
              data-testid="settings-api-key"
            />
            <p className="muted small">Stored only in your browser&rsquo;s localStorage and held in backend memory. Never written to disk on the server.</p>
          </div>

          <div className="settings-field">
            <label>Model (optional)</label>
            <input
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder={provider === "anthropic" ? "claude-haiku-4-5" : "gpt-4o-mini"}
            />
          </div>
        </>
      ) : null}

      {msg ? <p className="settings-msg success">{msg}</p> : null}
      {err ? <p className="settings-msg error">{err}</p> : null}

      <div className="settings-actions">
        <button className="primary-button" onClick={save} disabled={busy || (provider !== "heuristic" && !apiKey)} data-testid="settings-save">
          {busy ? "Saving…" : "Apply"}
        </button>
      </div>

      <p className="muted small">
        With the heuristic fallback, claims use <code>support_type=mentions</code> only — verified_fact never appears.
        Switch to a real LLM to get richer extraction.
      </p>
    </aside>
  );
}
