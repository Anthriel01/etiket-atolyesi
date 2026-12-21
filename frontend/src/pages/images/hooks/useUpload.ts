import { useState } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { imagesApi } from "../data/api";

const BATCH = 8;

/** Copies images into the project folder in small batches, so hundreds of files show progress. */
export function useUpload(projectId: string, onAdded: (names: string[]) => void) {
  const [busy, setBusy] = useState(false);
  const upload = async (picked: File[]) => {
    const files = picked.filter((f) => f.type.startsWith("image/"));
    if (busy || !picked.length) return;
    if (!files.length) {
      toast.error("Bunların içinde görsel yok. Klasör bırakmak yerine içindeki görselleri seçip bırak.");
      return;
    }
    setBusy(true);
    const id = toast.loading(`Ekleniyor: 0 / ${files.length}`);
    const names: string[] = [];
    try {
      for (let i = 0; i < files.length; i += BATCH) {
        const added = await imagesApi.upload(projectId, files.slice(i, i + BATCH));
        names.push(...added.map((a) => a.name));
        toast.loading(`Ekleniyor: ${names.length} / ${files.length}`, { id });
      }
      const skipped = picked.length - files.length;
      toast.success(`${names.length} görsel eklendi.${skipped ? ` Görsel olmayan ${skipped} dosya atlandı.` : ""}`, { id });
    } catch (e) {
      toast.error(names.length ? `${names.length} görsel eklendi, sonra durdu: ${errorText(e)}` : errorText(e), { id });
    } finally {
      setBusy(false);
      if (names.length) onAdded(names);
    }
  };
  return { upload, busy };
}
