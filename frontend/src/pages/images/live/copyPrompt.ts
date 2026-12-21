import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { liveApi } from "./api";

export async function copyPrompt() {
  try {
    await navigator.clipboard.writeText((await liveApi.prompt()).text);
    toast("Metin kopyalandı. Ajanına yapıştırıp gönder.");
  } catch (e) {
    toast.error(`Kopyalanamadı: ${errorText(e)}`);
  }
}
