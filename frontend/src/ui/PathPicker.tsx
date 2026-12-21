import { ArrowUp, File, Folder } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { http, url } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";

type Entry = { name: string; path: string; dir: boolean };
type Listing = { path: string; parent: string | null; entries: Entry[] };

/** Browses the computer through the server. `files` filters which files can be chosen. */
export function PathPicker(props: { value: string; onChange: (path: string) => void; files?: RegExp }) {
  const { value, onChange, files } = props;
  const [folder, setFolder] = useState("");
  const [typed, setTyped] = useState(value);
  useEffect(() => setTyped(value), [value]);
  const load = useCallback((s: AbortSignal) => http.get<Listing>(url("/fs", { path: folder }), s), [folder]);
  const { data, error } = useAsync(load);

  const enter = (path: string) => {
    setFolder(path);
    onChange(path);
  };
  const shown = data?.entries.filter((e) => e.dir || files?.test(e.name)) ?? [];

  return (
    <div>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          enter(typed.trim().replace(/^"|"$/g, ""));
        }}
      >
        <button
          type="button"
          className="btn btn-icon"
          aria-label="Üst klasör"
          disabled={!data || data.parent === null}
          onClick={() => enter(data?.parent ?? "")}
        >
          <ArrowUp size={16} />
        </button>
        <input
          className="field"
          aria-label="Konum"
          placeholder="Yolu yapıştır ya da aşağıdan seç"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          onBlur={() => typed !== value && onChange(typed.trim().replace(/^"|"$/g, ""))}
        />
      </form>
      <ul className="mt-2 h-64 overflow-y-auto rounded-md border border-line">
        {error && <li className="p-3 text-flag">{error}</li>}
        {data && !error && shown.length === 0 && (
          <li className="p-3 text-muted">Burada alt klasör yok. Bu klasörü olduğu gibi kullanabilirsin.</li>
        )}
        {shown.map((e) => (
          <li key={e.path}>
            <button
              type="button"
              className={`flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-raised ${e.path === value ? "text-pen" : ""}`}
              onClick={() => (e.dir ? enter(e.path) : onChange(e.path))}
            >
              {e.dir ? <Folder size={16} className="shrink-0 text-muted" /> : <File size={16} className="shrink-0 text-muted" />}
              <span className="truncate">{e.name}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
