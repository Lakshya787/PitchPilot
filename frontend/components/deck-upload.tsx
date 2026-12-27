"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ApiError, uploadPresentation } from "@/lib/api";

const MAX_FILE_MB = 20;

export function DeckUpload() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    if (file.size > MAX_FILE_MB * 1024 * 1024) {
      setError(`This file is too large. The limit is ${MAX_FILE_MB} MB.`);
      return;
    }
    setError(null);
    setUploading(true);
    try {
      const deck = await uploadPresentation(file);
      router.push(`/presentation/${deck.id}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Upload failed. Is the backend running?",
      );
      setUploading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3">
      <label htmlFor="deck" className="font-medium">
        Pitch deck (PDF, up to 20 MB and 30 pages)
      </label>
      <input
        id="deck"
        type="file"
        accept="application/pdf,.pdf"
        disabled={uploading}
        onChange={(event) => {
          setFile(event.target.files?.[0] ?? null);
          setError(null);
        }}
        className="rounded border border-zinc-300 p-2 text-sm dark:border-zinc-700"
      />
      <button
        type="submit"
        disabled={!file || uploading}
        className="self-start rounded bg-foreground px-4 py-2 text-sm font-medium text-background disabled:opacity-50"
      >
        {uploading ? "Processing deck…" : "Upload deck"}
      </button>
      {error && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
    </form>
  );
}
