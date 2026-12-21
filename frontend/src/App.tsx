import { AudioLines, Inbox, SquareDashedMousePointer } from "lucide-react";
import { Toaster } from "sonner";
import { useRoute } from "@/lib/route";
import { ErrorBoundary } from "@/ui/ErrorBoundary";
import { AudioPage } from "@/pages/audio/AudioPage";
import { ImagesPage } from "@/pages/images/ImagesPage";
import { SuggestionsPage } from "@/pages/suggestions/SuggestionsPage";

/** A new workspace is one line here plus its page. */
const WORKSPACES = [
  { id: "ses", label: "Ses", icon: AudioLines, page: (id?: string) => <AudioPage sourceId={id} /> },
  { id: "gorsel", label: "Görsel", icon: SquareDashedMousePointer, page: (id?: string) => <ImagesPage projectId={id} /> },
  { id: "oneriler", label: "Öneriler", icon: Inbox, page: () => <SuggestionsPage /> },
];

export function App() {
  const [area, id] = useRoute();
  const current = WORKSPACES.find((w) => w.id === area) ?? WORKSPACES[0];
  return (
    <div className="flex h-full">
      <nav aria-label="Çalışma alanları" className="flex w-[72px] shrink-0 flex-col gap-1 border-r border-line p-2">
        {WORKSPACES.map(({ id: name, label, icon: Icon }) => (
          <a
            key={name}
            href={`#/${name}`}
            aria-current={name === current.id ? "page" : undefined}
            className="flex flex-col items-center gap-1 rounded-md py-2 text-[13px] text-muted hover:bg-surface aria-[current=page]:bg-raised aria-[current=page]:text-text"
          >
            <Icon size={20} strokeWidth={1.75} />
            {label}
          </a>
        ))}
      </nav>
      <main className="min-w-0 flex-1">
        <ErrorBoundary key={`${current.id}/${id ?? ""}`}>{current.page(id)}</ErrorBoundary>
      </main>
      <Toaster theme="dark" position="bottom-left" toastOptions={{ actionButtonStyle: { background: "#d8bd6a", color: "#000" }, style: { background: "#1a1917", border: "1px solid #262522", color: "#d8d4ca", fontFamily: "inherit" } }} />
    </div>
  );
}
