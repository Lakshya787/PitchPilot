"use client";

import Image from "next/image";
import { useEffect, useState } from "react";
import { ConsistencyIssues } from "@/components/consistency-issues";
import { SlideResult } from "@/components/slide-result";
import {
  ApiError,
  getAnalysis,
  pageImageUrl,
  startAnalysis,
  type DeckAnalysis as Analysis,
  type Presentation,
} from "@/lib/api";

const POLL_MS = 2000;

export function DeckAnalysis({ deck }: { deck: Presentation }) {
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);
  const running = analysis?.running ?? false;

  // Loads the saved results once, then keeps going while a run is active
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;

    async function poll() {
      let again = true;
      try {
        const latest = await getAnalysis(deck.id, controller.signal);
        if (controller.signal.aborted) return;
        setAnalysis(latest);
        setOffline(false);
        again = latest.running;
      } catch {
        if (controller.signal.aborted) return;
        setOffline(true);
      }
      if (again) timer = setTimeout(poll, POLL_MS);
    }

    poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [deck.id, running]);

  async function handleStart() {
    setStarting(true);
    setStartError(null);
    try {
      setAnalysis(await startAnalysis(deck.id));
    } catch (err) {
      setStartError(
        err instanceof ApiError
          ? err.message
          : "Could not start the analysis. Is the backend running?",
      );
    } finally {
      setStarting(false);
    }
  }

  return (
    <>
      <section
        aria-label="Analysis"
        className="flex flex-col gap-3 border-y border-zinc-200 py-4 dark:border-zinc-800"
      >
        {analysis && <Progress analysis={analysis} />}
        {analysis && !running && analysis.done < analysis.total && (
          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={handleStart}
              disabled={starting}
              className="self-start rounded bg-foreground px-4 py-2 text-sm font-medium text-background disabled:opacity-50"
            >
              {startLabel(analysis)}
            </button>
            <p className="text-sm text-zinc-600 dark:text-zinc-400">
              This sends the slides to Google Gemini.
            </p>
          </div>
        )}
        {startError && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            {startError}
          </p>
        )}
        {offline && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            Can&apos;t reach the backend. Trying again…
          </p>
        )}
      </section>
      {analysis && <ConsistencyIssues analysis={analysis} />}
      {deck.pages.map((page, index) => (
        <section
          key={page.number}
          id={`slide-${page.number}`}
          className="grid scroll-mt-4 gap-4 md:grid-cols-2"
        >
          <Image
            src={pageImageUrl(deck.id, page.number)}
            alt={`Slide ${page.number}`}
            width={page.width}
            height={page.height}
            unoptimized
            className="h-auto w-full border border-zinc-200 dark:border-zinc-800"
          />
          <SlideResult
            page={page}
            status={analysis?.slides[index]}
            running={running}
          />
        </section>
      ))}
    </>
  );
}

function startLabel({ done, failed, total }: Analysis): string {
  if (done + failed < total) {
    return done + failed === 0 ? "Analyze deck" : "Analyze remaining slides";
  }
  return failed === 1 ? "Retry failed slide" : `Retry ${failed} failed slides`;
}

function Progress({ analysis }: { analysis: Analysis }) {
  const { running, done, failed, total, usage } = analysis;
  if (!running && done + failed === 0) return null;
  const tokens = usage.input_tokens + usage.output_tokens;
  return (
    <div className="flex flex-col gap-2">
      <p role="status" className="font-medium">
        {running ? "Analyzing… " : ""}
        {done} of {total} slides analyzed
        {failed > 0 && `, ${failed} failed`}
      </p>
      {running && (
        <progress
          aria-label="Slides finished"
          value={done + failed}
          max={total}
          className="w-full"
        />
      )}
      {tokens > 0 && (
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          {tokens.toLocaleString("en-US")} tokens used (
          {usage.input_tokens.toLocaleString("en-US")} in,{" "}
          {usage.output_tokens.toLocaleString("en-US")} out)
        </p>
      )}
    </div>
  );
}
