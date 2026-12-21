import { ArrowLeft, Bot, ChevronLeft, ChevronRight, CopyPlus, FolderOutput, Keyboard, ListChecks, Maximize, PanelLeft, Spline, ZoomIn, ZoomOut } from "lucide-react";
import type { ReactNode } from "react";

export function TopBar(props: {
  title: string;
  name: string | null;
  position: number;
  total: number;
  status: ReactNode;
  listOpen: boolean;
  onList: () => void;
  onStep: (step: 1 | -1) => void;
  onZoom: (factor: number) => void;
  onFit: () => void;
  onCopy: () => void;
  onFill: () => void;
  onScan: () => void;
  onLive: () => void;
  liveOn: boolean;
  onExport: () => void;
  onHelp: () => void;
}) {
  const { name } = props;
  return (
    <header className="flex h-12 shrink-0 items-center gap-1 border-b border-line px-2">
      <a href="#/gorsel" className="btn btn-quiet btn-icon" aria-label="Projelere dön" title="Projelere dön">
        <ArrowLeft size={18} />
      </a>
      <Tool label="Görsel listesi (L)" pressed={props.listOpen} onClick={props.onList}>
        <PanelLeft size={18} />
      </Tool>
      <h1 className="mr-2 max-w-52 truncate pl-1 font-semibold">{props.title}</h1>
      <div className="flex min-w-0 flex-1 items-center justify-center gap-1">
        {name && (
          <>
            <Tool label="Önceki (←)" onClick={() => props.onStep(-1)}>
              <ChevronLeft size={20} />
            </Tool>
            <span className="shrink-0 px-1">
              {props.position} <span className="text-muted">/ {props.total}</span>
            </span>
            <Tool label="Sonraki (→)" onClick={() => props.onStep(1)}>
              <ChevronRight size={20} />
            </Tool>
            <span className="truncate pl-1 text-[14px] text-muted" title={name}>
              {name}
            </span>
          </>
        )}
      </div>
      {props.status}
      <div className="ml-2 flex">
        <Tool label="Önceki görselin kutularını kopyala (C)" onClick={props.onCopy}>
          <CopyPlus size={17} />
        </Tool>
        <Tool label="Önceki etiketli kareyle bu karenin arasını doldur (V)" onClick={props.onFill}>
          <Spline size={17} />
        </Tool>
        <Tool label="Hata taraması" onClick={props.onScan}>
          <ListChecks size={18} />
        </Tool>
        <Tool label="Uzaklaştır (−)" onClick={() => props.onZoom(1 / 1.4)}>
          <ZoomOut size={18} />
        </Tool>
        <Tool label="Yakınlaştır (+)" onClick={() => props.onZoom(1.4)}>
          <ZoomIn size={18} />
        </Tool>
        <Tool label="Ekrana sığdır (F)" onClick={props.onFit}>
          <Maximize size={17} />
        </Tool>
        <Tool label="Kısayollar (?)" onClick={props.onHelp}>
          <Keyboard size={18} />
        </Tool>
      </div>
      <button className="btn ml-1" disabled={props.liveOn} onClick={props.onLive}>
        <Bot size={17} /> Ajanla etiketle
      </button>
      <button className="btn ml-1" onClick={props.onExport}>
        <FolderOutput size={16} /> Dışa aktar
      </button>
    </header>
  );
}

function Tool(props: { label: string; pressed?: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button className="btn btn-quiet btn-icon aria-pressed:text-text" aria-label={props.label} title={props.label} aria-pressed={props.pressed} onClick={props.onClick}>
      {props.children}
    </button>
  );
}
