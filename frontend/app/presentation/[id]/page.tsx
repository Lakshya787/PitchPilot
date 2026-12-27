import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getPresentation, pageImageUrl, type Presentation } from "@/lib/api";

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
      {deck?.pages.map((page) => (
        <section key={page.number} className="grid gap-4 md:grid-cols-2">
          <Image
            src={pageImageUrl(deck.id, page.number)}
            alt={`Slide ${page.number}`}
            width={page.width}
            height={page.height}
            unoptimized
            className="h-auto w-full border border-zinc-200 dark:border-zinc-800"
          />
          <div className="flex min-w-0 flex-col gap-2">
            <h2 className="font-medium">Slide {page.number}</h2>
            <p className="whitespace-pre-wrap break-words text-sm text-zinc-600 dark:text-zinc-400">
              {page.text || "No text found on this slide."}
            </p>
          </div>
        </section>
      ))}
    </main>
  );
}
