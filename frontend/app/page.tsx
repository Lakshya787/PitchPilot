import { BackendStatus } from "@/components/backend-status";
import { DeckUpload } from "@/components/deck-upload";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-4 px-6 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">PitchPilot</h1>
      <p className="text-lg text-zinc-600 dark:text-zinc-400">
        Upload your deck. Defend it against an AI audience.
      </p>
      <DeckUpload />
      <BackendStatus />
    </main>
  );
}
