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
