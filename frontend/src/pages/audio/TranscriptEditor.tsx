import { useEffect, useRef, useState, type RefObject } from "react";
import { tokenAt, type Token } from "./timing";
import type { Player } from "./usePlayer";

/**
 * A plain textarea with the spoken word marked underneath it, so the text can be fixed
 * while it plays. Both layers share one grid cell and must keep identical typography.
 */
const TYPE = "col-start-1 row-start-1 w-full whitespace-pre-wrap break-words p-0 text-[23px] leading-[1.75]";

export function TranscriptEditor(props: {
  text: string;
  tokens: Token[];
  player: Player;
  onChange: (text: string) => void;
  onBlur: () => void;
  field: RefObject<HTMLTextAreaElement | null>;
}) {
  const { text, tokens, player, onChange, onBlur, field } = props;
  const [now, setNow] = useState(-1);
  const mark = useRef<HTMLElement>(null);
  const lastTouch = useRef(0);

  useEffect(
    () => player.subscribe((time) => setNow(time > 0 ? tokenAt(tokens, time) : -1)),
    [player, tokens],
  );

  // Follow the voice, but never pull the page away from someone who is typing or scrolling.
  useEffect(() => {
    if (player.playing && Date.now() - lastTouch.current > 2500) mark.current?.scrollIntoView({ block: "nearest" });
  }, [now, player.playing]);

  const touched = () => {
    lastTouch.current = Date.now();
  };
  const word = tokens[now];

  return (
    <div className="grid" onWheel={touched}>
      <div aria-hidden className={`${TYPE} pointer-events-none text-transparent`}>
        {word ? (
          <>
            {text.slice(0, word.from)}
            <mark ref={mark} className="scroll-my-24 rounded-[4px] bg-pen/30 text-transparent shadow-[0_0_0_3px] shadow-pen/30">
              {text.slice(word.from, word.to)}
            </mark>
            {text.slice(word.to)}
          </>
        ) : (
          text
        )}
        {"\u200b"}
      </div>
      <textarea
        ref={field}
        aria-label="Transkript"
        lang="tr"
        spellCheck={false}
        className={`${TYPE} resize-none overflow-hidden bg-transparent text-text caret-pen outline-none placeholder:text-muted`}
        placeholder="Bu sesin transkripti yok. Dinleyip buraya yazabilirsin."
        value={text}
        onChange={(e) => {
          touched();
          onChange(e.target.value);
        }}
        onBlur={onBlur}
        onClick={(e) => {
          touched();
          if (!e.ctrlKey && !e.metaKey) return;
          const caret = e.currentTarget.selectionStart;
          const hit = tokens.find((t) => caret <= t.to);
          if (hit) player.seek(hit.start);
        }}
      />
    </div>
  );
}
