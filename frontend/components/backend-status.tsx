"use client";

import { useEffect, useState } from "react";
import { getHealth, type Health } from "@/lib/api";

export function BackendStatus() {
  const [health, setHealth] = useState<Health | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then(setHealth)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, []);

  let message = "Checking backend…";
  if (failed) {
    message = "Backend not reachable. Is uvicorn running?";
  } else if (health) {
    const missing = [
      !health.gemini_configured && "Gemini",
      !health.groq_configured && "Groq",
    ].filter(Boolean);
    message = missing.length
      ? `Backend connected. Missing API key: ${missing.join(", ")}.`
      : "Backend connected. API keys set.";
  }

  return (
    <p role="status" className="text-sm text-zinc-600 dark:text-zinc-400">
      {message}
    </p>
  );
}
