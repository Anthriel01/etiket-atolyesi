import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { ScanDialog } from "@/ui/ScanDialog";
import { Canvas, type CanvasHandle } from "./canvas/Canvas";
import { imagesApi, type Filled } from "./data/api";
import { recall, remember } from "./data/memory";
import { loadPixels } from "./data/pixels";
import { labelStore } from "./data/stores";
import { useCurrentImage } from "./hooks/useCurrentImage";
import { useGroups } from "./hooks/useGroups";
import { useImageList } from "./hooks/useImageList";
import { onFocusedControl, useKeys } from "./hooks/useKeys";
import { useShownImage } from "./hooks/useShownImage";
import { useUpload } from "./hooks/useUpload";
import { moved } from "./model/geometry";
import { groupForKey, keyLabel, takenOver } from "./model/shortcuts";
import { copied, FIRST_SIZE, stampAt, type Share } from "./model/stamp";
import { LiveBar } from "./live/LiveBar";
import { LiveDialog } from "./live/LiveDialog";
import { useLive } from "./live/useLive";
import { neighbour, type Filter } from "./model/navigation";
import { newId, type Box, type Group, type Point, type Rect } from "./model/types";
import { BoxList } from "./panels/BoxList";
import { DonePanel } from "./panels/DonePanel";
import { ExportDialog } from "./panels/ExportDialog";
import { GroupPanel } from "./panels/GroupPanel";
import { HelpDialog } from "./panels/HelpDialog";
import { ImageList } from "./panels/ImageList";
import { DropHint, EmptyFolder, Notice, Opening } from "./panels/Notices";
import { SaveProblem, SaveStatus } from "./panels/SaveStatus";
import { TopBar } from "./panels/TopBar";

const NO_BOXES: Box[] = [];
const ARROWS: Record<string, [number, number]> = { arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1] };

export function Annotator({ projectId }: { projectId: string }) {
  const store = labelStore(projectId);
  const { images, error: listError, reload: reloadImages } = useImageList(projectId, store);
  const { data: projects } = useAsync(useCallback((s: AbortSignal) => imagesApi.projects(s), []));
  const project = projects?.find((p) => p.id === projectId);
  const { groups, ready, error: groupError, reload: reloadGroups, active, choose, change } = useGroups(projectId);
  const [wanted, setWanted] = useCurrentImage(projectId, images);
  const { shown, error: imageError, retry } = useShownImage(projectId, store, wanted);

  const [selectedId, setSelected] = useState<string | null>(null);
  const [hoverId, setHover] = useState<string | null>(null);
  const [waiting, setWaiting] = useState<Rect | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [listOpen, setListOpen] = useState(() => (recall(projectId, "list") ?? (innerWidth >= 1200 ? "1" : "0")) === "1");
  const [dialog, setDialog] = useState<"help" | "export" | "live" | "scan" | null>(null);
  const [dropping, setDropping] = useState(false);
  const canvas = useRef<CanvasHandle>(null);
  const mouse = useRef<Point | null>(null);
  const sizes = useRef<Record<string, Share>>(JSON.parse(recall(projectId, "sizes") ?? "{}"));
  const nameField = useRef<HTMLInputElement>(null);
  const filePicker = useRef<HTMLInputElement>(null);

  const doc = shown ? store.doc(shown) : undefined;
  const boxes = doc?.history.present ?? NO_BOXES;
  const selected = boxes.find((b) => b.id === selectedId) ?? null;
  const settled = shown !== null && shown === wanted && !imageError;
  const index = images?.findIndex((i) => i.name === wanted) ?? -1;

  const goTo = useCallback(
    (name: string) => {
      void store.flushAll();
      canvas.current?.cancel();
      setSelected(null);
      setWaiting(null);
      setWanted(name);
    },
    [store, setWanted],
  );
  const step = (by: 1 | -1) => {
    const next = images && wanted && neighbour(images, wanted, by, filter);
    if (next) goTo(next);
  };

  const { live, ...liveSession } = useLive(projectId, {
    onOpen: goTo,
    onLabelled: (name) => {
      store.open(name).catch(() => {});
      reloadImages();
    },
  });
  /** The user agrees with what the agent did, possibly after fixing it. */
  const approve = async () => {
    if (!live?.last) return;
    store.setDone(live.last, true);
    await store.flush(live.last);
    await liveSession.advance();
  };

  const { upload, busy: uploading } = useUpload(projectId, (names) => {
    reloadImages();
    if (images?.length) toast(`Yeni görseller listede.`, { action: { label: "İlkine git", onClick: () => goTo(names[0]) } });
  });

  // The next images are decoded while this one is being labelled.
  useEffect(() => {
    if (!images || !settled || index < 0) return;
    for (const near of [images[index + 1], images[index + 2], images[index - 1]]) {
      if (near) loadPixels(imagesApi.fileUrl(projectId, near.name)).catch(() => {});
    }
  }, [images, index, projectId, settled]);

  // Files copied into the folder, or labels changed elsewhere, show up on return to the window.
  useEffect(() => {
    const refresh = () => {
      reloadImages();
      reloadGroups();
      if (shown) store.open(shown).catch(() => {});
    };
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, [reloadImages, reloadGroups, shown, store]);

  useEffect(() => () => void store.flushAll(), [store]);

  const refreshLabels = () => {
    store.refresh();
    reloadImages();
  };

  const learnSize = (groupId: string, { w, h }: Rect) => {
    sizes.current[groupId] = { w, h };
    remember(projectId, "sizes", JSON.stringify(sizes.current));
  };
  const addBox = (rect: Rect, group: Group) => {
    if (!shown) return;
    learnSize(group.id, rect);
    const id = newId();
    store.edit(shown, (all) => [...all, { ...rect, id, group_id: group.id }]);
    setSelected(id);
  };
  const updateBox = (box: Box, tag?: string) => {
    if (!shown) return;
    learnSize(box.group_id, box);
    store.edit(shown, (all) => all.map((b) => (b.id === box.id ? box : b)), tag);
  };
  const removeBox = (id: string) => shown && store.edit(shown, (all) => all.filter((b) => b.id !== id));

  const draw = (rect: Rect) => {
    if (active) return addBox(rect, active);
    setWaiting(rect);
    nameField.current?.focus();
  };
  const pick = (group: Group) => {
    choose(group.id);
    if (waiting) {
      setWaiting(null);
      addBox(waiting, group);
    } else if (selected && selected.group_id !== group.id) updateBox({ ...selected, group_id: group.id });
  };
  const addGroup = async (name: string, color: string) => {
    const group: Group = { id: newId(), name, color, key: "", w: null, h: null };
    const ok = await change((all) => [...all, group]);
    if (ok) pick(group);
    return ok;
  };
  const assignKey = async (group: Group, key: string) => {
    if (key === group.key) return;
    const owner = key && groups.find((g) => g.key === key);
    if (owner) return void toast(`${keyLabel(key)} tuşu ${owner.name} grubunda. Önce oradan kaldır.`);
    const ok = await change((all) => all.map((g) => (g.id === group.id ? { ...g, key } : g)));
    if (!ok || !key) return;
    toast(`${keyLabel(key)}: imlecin yerine ${group.name} kutusu koyar.`, { description: takenOver(key, groups) ?? undefined });
  };
  const stamp = (group: Group) => {
    if (!settled) return;
    const at = canvas.current?.pointer();
    if (!at) return void toast("Kutu koymak için imleci görselin üstüne getir.", { id: "stamp" });
    const size = group.w && group.h ? { w: group.w, h: group.h } : (sizes.current[group.id] ?? FIRST_SIZE);
    choose(group.id);
    setWaiting(null);
    addBox(stampAt(at, size), group);
  };
  const copyPrevious = async () => {
    const from = images?.[index - 1]?.name;
    if (!settled || !shown) return;
    if (!from) return void toast("Bu ilk görsel, öncesinde kopyalanacak kutu yok.", { id: "copy" });
    try {
      await store.open(from);
    } catch (e) {
      return void toast.error(errorText(e));
    }
    const fresh = copied(store.doc(from)?.history.present ?? NO_BOXES, store.doc(shown)?.history.present ?? NO_BOXES);
    if (!fresh.length) return void toast("Önceki görselden kopyalanacak yeni kutu yok.", { id: "copy" });
    store.edit(shown, (all) => [...all, ...fresh]);
    setSelected(null);
    toast(`${fresh.length} kutu kopyalandı. Yerlerini kontrol et.`, { id: "copy" });
  };
  /** Gives untouched frames back their empty state. Frames edited since then are kept. */
  const undoFill = async (filled: Filled) => {
    let kept = 0;
    for (const { name, revision } of filled.images) {
      if ((store.doc(name)?.state ?? "clean") !== "clean") kept++;
      else await imagesApi.saveLabels(projectId, name, { boxes: [], done: false, revision }).catch(() => kept++);
    }
    refreshLabels();
    toast(kept ? `Geri alındı. Sonradan değişen ${kept} kareye dokunulmadı.` : "Doldurma geri alındı.");
  };
  const fillGap = async () => {
    if (!settled || !shown) return;
    if ((await store.flushAll()).length) return void toast.error("Önce kaydedilemeyen değişikliği çöz.");
    try {
      const filled = await imagesApi.fill(projectId, shown);
      refreshLabels();
      const rest = filled.unmatched ? ` ${filled.unmatched} kutunun eşi yoktu, onlar doldurulmadı.` : "";
      toast(`${filled.images.length} kare dolduruldu.${rest}`, {
        description: "Kontrol süzgecinden geçip tek tek onayla.",
        duration: 12000,
        action: { label: "Geri al", onClick: () => void undoFill(filled) },
      });
    } catch (e) {
      toast(errorText(e), { id: "fill" });
    }
  };
  const removeGroup = async (group: Group) => {
    await store.flushAll();
    const ok = await change((all) => all.filter((g) => g.id !== group.id));
    if (ok) store.forgetGroup(group.id);
    return ok;
  };

  const toggleDone = () => settled && doc && store.setDone(doc.name, !doc.done);
  const finish = () => {
    if (!settled || !images || !wanted) return;
    if (live?.phase === "review" && wanted === live.last) return void approve();
    const next = neighbour(images, wanted, 1, filter);
    store.setDone(wanted, true);
    if (next) return goTo(next);
    void store.flush(wanted);
    const left = images.filter((i) => !i.done && i.name !== wanted).length;
    toast(left ? `Son görseldesin. Geride tamam olmayan ${left} görsel var.` : "Bütün görseller tamam.");
  };
  const toggleList = () => {
    remember(projectId, "list", listOpen ? "0" : "1");
    setListOpen(!listOpen);
  };
  const leave = () => {
    if (canvas.current?.cancel()) return;
    if (waiting) setWaiting(null);
    else setSelected(null);
  };

  useKeys((e, key) => {
    if (e.ctrlKey || e.metaKey) {
      if (key === "s") void store.flushAll();
      else if (!shown) return false;
      else if (key === "y" || (key === "z" && e.shiftKey)) store.redo(shown);
      else if (key === "z") store.undo(shown);
      else return false;
      return true;
    }
    const arrow = ARROWS[key];
    if (arrow && e.shiftKey) {
      if (selected && doc) updateBox(moved(selected, arrow[0] / doc.width, arrow[1] / doc.height), `nudge:${selected.id}`);
      return true;
    }
    const own = groupForKey(groups, e.key);
    if (own) {
      if (!e.repeat) stamp(own);
      return true;
    }
    if (/^[1-9]$/.test(key)) {
      const group = groups[Number(key) - 1];
      if (group) pick(group);
      return true;
    }
    switch (key) {
      case "d":
      case "arrowright":
        step(1);
        return true;
      case "a":
      case "arrowleft":
        step(-1);
        return true;
      case "enter":
        if (onFocusedControl(e)) return false;
        if (!e.repeat) finish();
        return true;
      case "t":
        toggleDone();
        return true;
      case "delete":
      case "backspace":
        if (selected) removeBox(selected.id);
        return true;
      case "escape":
        leave();
        return true;
      case "f":
        canvas.current?.fit();
        return true;
      case "z":
        if (selected) canvas.current?.zoomTo(selected);
        return true;
      case "+":
      case "=":
        canvas.current?.zoom(1.4);
        return true;
      case "-":
        canvas.current?.zoom(1 / 1.4);
        return true;
      case "c":
        if (!e.repeat) void copyPrevious();
        return true;
      case "v":
        if (!e.repeat) void fillGap();
        return true;
      case "g":
        nameField.current?.focus();
        return true;
      case "l":
        toggleList();
        return true;
      case "?":
        setDialog("help");
        return true;
      default:
        return false;
    }
  });

  const pending = store.unsaved();
  const counts = new Map<string, number>();
  for (const b of boxes) counts.set(b.group_id, (counts.get(b.group_id) ?? 0) + 1);
  // A failed background refresh is no reason to cover the work already on screen.
  const failure = (images ? null : listError) ?? (ready ? null : groupError);

  return (
    <div
      className="flex h-full flex-col"
      // After a mouse click the keyboard belongs to the canvas again, not to the clicked button.
      onClick={(e) => {
        const el = document.activeElement;
        if (e.detail > 0 && el instanceof HTMLButtonElement) el.blur();
      }}
      onDragOver={(e) => {
        if (!e.dataTransfer.types.includes("Files")) return;
        e.preventDefault();
        setDropping(true);
      }}
      onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setDropping(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDropping(false);
        void upload([...e.dataTransfer.files]);
      }}
    >
      <TopBar
        title={project?.label ?? ""}
        name={wanted}
        position={index + 1}
        total={images?.length ?? 0}
        status={shown && <SaveStatus pending={pending} />}
        listOpen={listOpen}
        onList={toggleList}
        onStep={step}
        onZoom={(k) => canvas.current?.zoom(k)}
        onFit={() => canvas.current?.fit()}
        onCopy={() => void copyPrevious()}
        onFill={() => void fillGap()}
        onScan={() => void store.flushAll().then(() => setDialog("scan"))}
        liveOn={liveSession.active}
        onLive={() => setDialog("live")}
        onExport={() => setDialog("export")}
        onHelp={() => setDialog("help")}
      />
      {live && (
        <LiveBar
          live={live}
          onNext={() => void approve()}
          onStop={() => void liveSession.stop()}
          onClose={liveSession.dismiss}
          onReview={() => {
            setFilter("review");
            goTo(images?.find((i) => !i.done && i.boxes > 0 && live.labelled.includes(i.name))?.name ?? live.labelled[0]);
            liveSession.dismiss();
          }}
        />
      )}
      <div className="relative flex min-h-0 flex-1">
        {listOpen && images && images.length > 0 && (
          <ImageList
            images={images}
            current={wanted}
            filter={filter}
            onFilter={setFilter}
            onPick={goTo}
            onAdd={() => filePicker.current?.click()}
          />
        )}
        <section aria-label="Görsel" className="relative min-w-0 flex-1">
          {doc && !imageError && images?.length !== 0 && (
            <Canvas
              key={doc.name}
              ref={canvas}
              mouse={mouse}
              src={imagesApi.fileUrl(projectId, doc.name)}
              image={doc}
              boxes={boxes}
              groups={groups}
              activeGroup={active}
              selectedId={selectedId}
              hoverId={hoverId}
              waiting={waiting}
              onSelect={setSelected}
              onHover={setHover}
              onDraw={draw}
              onChange={updateBox}
              onTooSmall={() => toast("Kutu çok küçük, kaydedilmedi.", { id: "small" })}
            />
          )}
          {images?.length === 0 && !failure && (
            <EmptyFolder path={project?.path} busy={uploading} onAdd={() => filePicker.current?.click()} />
          )}
          {(failure || imageError) && (
            <Notice>
              <p role="alert" className="text-flag">{failure ?? imageError}</p>
              <button
                className="btn mt-3"
                onClick={() => {
                  if (listError) reloadImages();
                  if (groupError) reloadGroups();
                  if (imageError) retry();
                }}
              >
                Yeniden dene
              </button>
            </Notice>
          )}
          {wanted && wanted !== shown && !imageError && <Opening key={wanted} />}
          <SaveProblem pending={pending} shown={shown} store={store} onVisit={goTo} />
        </section>
        <aside aria-label="Etiketler" className="flex w-64 shrink-0 flex-col border-l border-line">
          <GroupPanel
            groups={groups}
            ready={ready}
            currentId={selected?.group_id ?? active?.id ?? null}
            counts={counts}
            mode={waiting ? "waiting" : selected ? "box" : "brush"}
            nameField={nameField}
            onPick={pick}
            onAdd={addGroup}
            onAssign={(g, key) => void assignKey(g, key)}
            onUpdate={(g) => change((all) => all.map((o) => (o.id === g.id ? g : o)))}
            onRemove={removeGroup}
            onCancel={() => setWaiting(null)}
          />
          {doc ? (
            <BoxList
              boxes={boxes}
              groups={groups}
              image={doc}
              selectedId={selectedId}
              hoverId={hoverId}
              onSelect={(box) => {
                setSelected(box.id);
                canvas.current?.reveal(box);
              }}
              onHover={setHover}
              onRemove={removeBox}
            />
          ) : (
            <div className="flex-1" />
          )}
          <DonePanel done={settled && !!doc?.done} disabled={!settled} onFinish={finish} onToggle={toggleDone} />
        </aside>
        {dropping && <DropHint />}
      </div>
      <input
        ref={filePicker}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(e) => {
          void upload([...(e.target.files ?? [])]);
          e.target.value = "";
        }}
      />
      {dialog === "help" && <HelpDialog onClose={() => setDialog(null)} />}
      {dialog === "scan" && (
        <ScanDialog
          load={(s) => imagesApi.checks(projectId, s)}
          clean="Sorun bulunmadı."
          onPick={(name) => {
            setDialog(null);
            setFilter("all");
            goTo(name);
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "live" && images && (
        <LiveDialog
          waiting={images.filter((i) => !i.done && !i.boxes).length}
          groups={groups.map((g) => g.name)}
          onStart={async (mode, limit) => (await store.flushAll()).length === 0 && liveSession.start(mode, limit)}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "export" && images && (
        <ExportDialog projectId={projectId} store={store} remaining={images.filter((i) => !i.done).length} onClose={() => setDialog(null)} />
      )}
    </div>
  );
}
