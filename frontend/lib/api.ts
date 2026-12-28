const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Health = {
  status: string;
  gemini_configured: boolean;
  groq_configured: boolean;
};

export type PresentationPage = {
  number: number;
  text: string;
  width: number;
  height: number;
};

export type Presentation = {
  id: string;
  page_count: number;
  pages: PresentationPage[];
};

/** The API answered with an error. The message can be shown to the user. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  const body = await res.json().catch(() => null);
  // FastAPI validation errors have a list here instead of a message
  const message =
    typeof body?.detail === "string"
      ? body.detail
      : `API returned ${res.status}`;
  return new ApiError(res.status, message);
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const res = await fetch(`${API_URL}/health`, { signal });
  if (!res.ok) throw await toApiError(res);
  return res.json();
}

export async function uploadPresentation(file: File): Promise<Presentation> {
  const body = new FormData();
  body.append("file", file);
  const res = await fetch(`${API_URL}/presentations`, { method: "POST", body });
  if (!res.ok) throw await toApiError(res);
  return res.json();
}

/** Returns null if there is no such deck. */
export async function getPresentation(
  id: string,
): Promise<Presentation | null> {
  const res = await fetch(`${API_URL}/presentations/${encodeURIComponent(id)}`);
  // 422 means the ID is malformed
  if (res.status === 404 || res.status === 422) return null;
  if (!res.ok) throw await toApiError(res);
  return res.json();
}

export function pageImageUrl(id: string, page: number): string {
  return `${API_URL}/presentations/${id}/pages/${page}/image`;
}

export type Claim = {
  metric: string;
  // Decimals are sent as strings to keep their precision
  value:
    | { kind: "number"; number: string }
    | { kind: "date"; start: string; end: string };
  unit: string | null;
  period: string | null;
  slide: number;
  quote: string;
};

export type SlideAnalysis = {
  slide: number;
  title: string;
  key_points: string[];
  chart_descriptions: string[];
  claims: Claim[];
};

export type TokenUsage = { input_tokens: number; output_tokens: number };

export type SlideStatus = {
  slide: number;
  state: "pending" | "analyzing" | "done" | "failed";
  analysis: SlideAnalysis | null;
  error: string | null;
  usage: TokenUsage;
};

/** Claims about the same metric that disagree across slides. */
export type ConsistencyIssue = {
  kind: "number" | "date";
  metric: string;
  slides: number[];
  message: string;
  claims: Claim[];
};

export type DeckAnalysis = {
  id: string;
  model: string;
  prompt_version: string;
  running: boolean;
  total: number;
  done: number;
  failed: number;
  usage: TokenUsage;
  slides: SlideStatus[];
  issues: ConsistencyIssue[];
};

export async function getAnalysis(
  id: string,
  signal?: AbortSignal,
): Promise<DeckAnalysis> {
  const res = await fetch(`${API_URL}/presentations/${id}/analysis`, {
    signal,
  });
  if (!res.ok) throw await toApiError(res);
  return res.json();
}

/** Analyzes missing and failed slides, or joins the run already going. */
export async function startAnalysis(id: string): Promise<DeckAnalysis> {
  const res = await fetch(`${API_URL}/presentations/${id}/analysis`, {
    method: "POST",
  });
  if (!res.ok) throw await toApiError(res);
  return res.json();
}
