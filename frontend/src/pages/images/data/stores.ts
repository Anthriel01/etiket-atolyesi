import { ApiError, errorText } from "@/lib/api";
import { imagesApi } from "./api";
import { LabelStore, type LabelGateway } from "./LabelStore";

const stores = new Map<string, LabelStore>();

function gateway(projectId: string): LabelGateway {
  return {
    load: (name, signal) => imagesApi.image(projectId, name, signal),
    save: (name, labels) => imagesApi.saveLabels(projectId, name, labels),
    classify: (error) => {
      const status = error instanceof ApiError ? error.status : 0;
      const kind = status === 409 ? "conflict" : status === 0 || status === 423 || status >= 500 ? "retry" : "stop";
      return { kind, message: errorText(error) };
    },
  };
}

/** One store per project for the whole session, so unsaved work survives leaving the screen. */
export function labelStore(projectId: string): LabelStore {
  let store = stores.get(projectId);
  if (!store) stores.set(projectId, (store = new LabelStore(gateway(projectId))));
  return store;
}

window.addEventListener("beforeunload", (e) => {
  const open = [...stores.values()].filter((s) => s.unsaved().length);
  if (!open.length) return;
  open.forEach((s) => void s.flushAll());
  e.preventDefault();
});
