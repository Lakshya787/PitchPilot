import Link from "next/link";
import { notFound } from "next/navigation";
import { DeckAnalysis } from "@/components/deck-analysis";
import { getPresentation, type Presentation } from "@/lib/api";

export default async function PresentationPage({
  params,
}: PageProps<"/presentation/[id]">) {
  const { id } = await params;

  let deck: Presentation | null = null;
  let failed = false;
  try {
    deck = await getPresentation(id);
  } catch {
    failed = true;
  }
  if (!failed && !deck) notFound();

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-8 px-6 py-16">
      <header className="flex flex-col gap-2">
        <Link href="/" className="text-sm underline">
          Upload another deck
        </Link>
        <h1 className="text-3xl font-semibold tracking-tight">Your slides</h1>
        {deck ? (
          <p className="text-zinc-600 dark:text-zinc-400">
            {deck.page_count} {deck.page_count === 1 ? "slide" : "slides"}
          </p>
        ) : (
          <p role="alert" className="text-red-600 dark:text-red-400">
            Could not load this deck. Is the backend running?
          </p>
        )}
      </header>
      {deck && <DeckAnalysis key={deck.id} deck={deck} />}
    </main>
  );
}
