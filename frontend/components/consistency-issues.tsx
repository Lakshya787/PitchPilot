import type { DeckAnalysis } from "@/lib/api";

/** Contradictions between slides, or a note that there are none. */
export function ConsistencyIssues({ analysis }: { analysis: DeckAnalysis }) {
  const { issues, running, done, total } = analysis;
  if (issues.length === 0 && (running || done < 2)) return null;
  return (
    <section aria-labelledby="issues" className="flex flex-col gap-4">
      <h2 id="issues" className="text-xl font-semibold tracking-tight">
        Consistency
      </h2>
      {issues.length === 0 ? (
        <p>
          No contradictions found between the{" "}
          {done < total ? `${done} analyzed slides` : "slides"}.
        </p>
      ) : (
        <ul className="flex flex-col gap-4">
          {issues.map((issue, index) => (
            <li
              key={index}
              className="flex flex-col gap-2 border-l-4 border-amber-500 pl-4"
            >
              <p className="font-medium">{issue.message}</p>
              <ul className="flex flex-col gap-1 text-sm">
                {issue.claims.map((claim, claimIndex) => (
                  <li key={claimIndex}>
                    <a href={`#slide-${claim.slide}`} className="underline">
                      Slide {claim.slide}
                    </a>
                    : <q>{claim.quote}</q>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Compares numbers and dates that describe the same thing for the same
        period. Claims worded very differently can be missed.
      </p>
    </section>
  );
}
