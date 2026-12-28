import type { Claim, PresentationPage, SlideStatus } from "@/lib/api";

export function SlideResult({
  page,
  status,
  running,
}: {
  page: PresentationPage;
  status: SlideStatus | undefined;
  running: boolean;
}) {
  const analysis = status?.analysis;
  const tokens = status
    ? status.usage.input_tokens + status.usage.output_tokens
    : 0;
  return (
    <div className="flex min-w-0 flex-col gap-4 break-words text-sm">
      <h2 className="text-base font-medium">
        Slide {page.number}
        {analysis && `: ${analysis.title}`}
      </h2>
      {status?.state === "analyzing" && <p>Analyzing…</p>}
      {status?.state === "pending" && running && <p>Waiting…</p>}
      {status?.state === "failed" && (
        <p className="text-red-600 dark:text-red-400">
          Analysis failed: {status.error}
        </p>
      )}
      {analysis && (
        <>
          <TextList title="Key points" items={analysis.key_points} />
          <TextList title="Charts" items={analysis.chart_descriptions} />
          <Claims claims={analysis.claims} />
        </>
      )}
      <details open={!analysis}>
        <summary className="cursor-pointer font-medium">Slide text</summary>
        <p className="mt-1 whitespace-pre-wrap text-zinc-600 dark:text-zinc-400">
          {page.text || "No text found on this slide."}
        </p>
      </details>
      {tokens > 0 && (
        <p className="text-xs text-zinc-600 dark:text-zinc-400">
          {tokens.toLocaleString("en-US")} tokens
        </p>
      )}
    </div>
  );
}

function TextList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div>
      <h3 className="font-medium">{title}</h3>
      <ul className="list-disc pl-5">
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function Claims({ claims }: { claims: Claim[] }) {
  return (
    <div>
      <h3 className="font-medium">Claims</h3>
      {claims.length === 0 ? (
        <p>No checkable claims on this slide.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {claims.map((claim, index) => (
            <li key={index}>
              {claim.metric}
              {claim.period && ` (${claim.period})`}:{" "}
              <strong>{formatValue(claim)}</strong>
              <q className="block text-zinc-600 dark:text-zinc-400">
                {claim.quote}
              </q>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function formatValue({ value, unit }: Claim): string {
  if (value.kind === "date") {
    return value.start === value.end
      ? value.start
      : `${value.start} to ${value.end}`;
  }
  const number = Number(value.number).toLocaleString("en-US", {
    maximumFractionDigits: 20,
  });
  if (!unit) return number;
  return unit === "%" ? `${number}%` : `${number} ${unit}`;
}
