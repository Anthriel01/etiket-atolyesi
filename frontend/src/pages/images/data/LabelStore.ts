import { mapHistory, push, redo, startHistory, undo, type History } from "../model/history";
import type { Box, ImageInfo, Labels, Size } from "../model/types";

export type SaveState = "clean" | "dirty" | "saving" | "error" | "conflict";

export type Doc = Size & {
  name: string;
  history: History<Box[]>;
  done: boolean;
  revision: number;
  state: SaveState;
  message: string;
  /** Counts local changes, so a reply can tell whether newer ones are still waiting. */
  edits: number;
  touched: number;
};

/** Where labels live. The store knows nothing about HTTP. */
export interface LabelGateway {
  load(name: string, signal?: AbortSignal): Promise<ImageInfo>;
  save(name: string, labels: Labels): Promise<Labels>;
  /** "conflict": someone else saved first. "retry": worth trying again by itself. */
  classify(error: unknown): { kind: "conflict" | "retry" | "stop"; message: string };
}

const SAVE_DELAY = 350;
const RETRY_DELAY = 4000;

/**
 * Holds the labels of every opened image and saves them in the background.
 * It outlives the screen, so leaving an image or the page never drops a pending save.
 */
export class LabelStore {
  private docs = new Map<string, Doc>();
  private timers = new Map<string, ReturnType<typeof setTimeout>>();
  private running = new Map<string, Promise<void>>();
  private listeners = new Set<() => void>();
  private turn = 0;

  constructor(private readonly gateway: LabelGateway) {}

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  };
  version = () => this.turn;
  doc = (name: string) => this.docs.get(name);
  unsaved = () => [...this.docs.values()].filter((d) => d.state !== "clean");

  /** Loads or refreshes an image. Local changes that are not saved yet always win. */
  async open(name: string, signal?: AbortSignal): Promise<void> {
    const before = this.docs.get(name);
    if (before && before.state !== "clean") return;
    const info = await this.gateway.load(name, signal);
    const now = this.docs.get(name);
    if (now && (now.state !== "clean" || now.edits !== before?.edits)) return;
    if (now?.revision === info.labels.revision) return;
    this.adopt(info);
  }

  /** Re-reads every opened image that has nothing unsaved, after labels changed on the server. */
  refresh() {
    for (const d of this.docs.values()) if (d.state === "clean") void this.open(d.name).catch(() => {});
  }

  edit(name: string, change: (boxes: Box[]) => Box[], tag?: string) {
    this.step(name, (h) => push(h, change(h.present), tag));
  }
  undo = (name: string) => this.step(name, undo);
  redo = (name: string) => this.step(name, redo);

  setDone(name: string, done: boolean) {
    const doc = this.docs.get(name);
    if (doc && doc.done !== done) this.changed(doc, { done });
  }

  /** Saves now. Resolves when the image is saved or needs attention. */
  async flush(name: string): Promise<void> {
    for (;;) {
      const state = this.docs.get(name)?.state;
      if (state !== "dirty" && state !== "saving") return;
      await this.send(name);
    }
  }

  retry(name: string) {
    if (this.docs.get(name)?.state === "error") void this.send(name);
  }

  /** Returns the images that could not be saved. */
  async flushAll(): Promise<Doc[]> {
    await Promise.all(this.unsaved().map((d) => (d.state === "error" ? this.send(d.name) : this.flush(d.name))));
    return this.unsaved();
  }

  /** Settles a conflict by keeping one side. */
  async resolve(name: string, keep: "mine" | "saved") {
    const info = await this.gateway.load(name);
    const doc = this.docs.get(name);
    if (!doc) return;
    if (keep === "saved") return this.adopt(info);
    this.set({ ...doc, revision: info.labels.revision, state: "dirty", message: "" });
    await this.flush(name);
  }

  /** Undo must not bring back boxes of a deleted group. */
  forgetGroup(groupId: string) {
    const clean = (boxes: Box[]) => (boxes.some((b) => b.group_id === groupId) ? boxes.filter((b) => b.group_id !== groupId) : boxes);
    for (const doc of this.docs.values()) this.docs.set(doc.name, { ...doc, history: mapHistory(doc.history, clean) });
    this.notify();
  }

  private step(name: string, move: (h: History<Box[]>) => History<Box[]>) {
    const doc = this.docs.get(name);
    if (!doc) return;
    const history = move(doc.history);
    if (history !== doc.history) this.changed(doc, { history });
  }

  private changed(doc: Doc, change: Partial<Doc>) {
    const state = doc.state === "conflict" || doc.state === "saving" ? doc.state : "dirty";
    this.set({ ...doc, ...change, state, edits: doc.edits + 1 });
    if (state === "dirty") this.schedule(doc.name, SAVE_DELAY);
  }

  private schedule(name: string, delay: number) {
    clearTimeout(this.timers.get(name));
    this.timers.set(
      name,
      setTimeout(() => void this.send(name), delay),
    );
  }

  /** One request at a time per image, so revisions stay in order. */
  private send(name: string): Promise<void> {
    clearTimeout(this.timers.get(name));
    const running = this.running.get(name);
    if (running) return running;
    const job = this.put(name).finally(() => this.running.delete(name));
    this.running.set(name, job);
    return job;
  }

  private async put(name: string) {
    const doc = this.docs.get(name);
    if (!doc || doc.state === "clean" || doc.state === "conflict") return;
    this.set({ ...doc, state: "saving" });
    try {
      const saved = await this.gateway.save(name, labelsOf(doc));
      this.settle(name, doc.edits, saved.revision);
    } catch (error) {
      const { kind, message } = this.gateway.classify(error);
      if (kind === "conflict" && (await this.alreadySaved(name, doc))) return;
      this.set({ ...this.docs.get(name)!, state: kind === "conflict" ? "conflict" : "error", message });
      if (kind === "retry") this.schedule(name, RETRY_DELAY);
    }
  }

  /** A save whose reply got lost comes back as a conflict with our own content. */
  private async alreadySaved(name: string, sent: Doc): Promise<boolean> {
    const info = await this.gateway.load(name).catch(() => null);
    if (!info || !sameLabels(info.labels, labelsOf(sent))) return false;
    this.settle(name, sent.edits, info.labels.revision);
    return true;
  }

  private settle(name: string, sentEdits: number, revision: number) {
    const now = this.docs.get(name)!;
    const more = now.edits !== sentEdits;
    this.set({ ...now, revision, state: more ? "dirty" : "clean", message: "" });
    if (more) this.schedule(name, SAVE_DELAY);
  }

  private adopt({ name, width, height, labels }: ImageInfo) {
    const edits = this.docs.get(name)?.edits ?? 0;
    this.set({
      name,
      width,
      height,
      history: startHistory(labels.boxes),
      done: labels.done,
      revision: labels.revision,
      state: "clean",
      message: "",
      edits,
      touched: 0,
    });
  }

  private set(doc: Doc) {
    this.docs.set(doc.name, { ...doc, touched: Date.now() });
    this.notify();
  }

  private notify() {
    this.turn++;
    this.listeners.forEach((l) => l());
  }
}

const labelsOf = (d: Doc): Labels => ({ boxes: d.history.present, done: d.done, revision: d.revision });

const near = (a: number, b: number) => Math.abs(a - b) < 1e-5;

function sameLabels(a: Labels, b: Labels): boolean {
  return (
    a.done === b.done &&
    a.boxes.length === b.boxes.length &&
    a.boxes.every((p, i) => {
      const q = b.boxes[i];
      return p.id === q.id && p.group_id === q.group_id && near(p.x, q.x) && near(p.y, q.y) && near(p.w, q.w) && near(p.h, q.h);
    })
  );
}
