export type Part = { kind: "same" | "gone" | "new"; text: string };

const LIMIT = 4_000_000;

/** Word-level diff (longest common subsequence) that keeps whitespace. */
export function diffWords(before: string, after: string): Part[] {
  const a = before.match(/\s+|\S+/g) ?? [];
  const b = after.match(/\s+|\S+/g) ?? [];
  let head = 0;
  while (head < a.length && head < b.length && a[head] === b[head]) head++;
  let tail = 0;
  while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail++;
  const x = a.slice(head, a.length - tail);
  const y = b.slice(head, b.length - tail);

  const parts: Part[] = [];
  const push = (kind: Part["kind"], text: string) => {
    if (!text) return;
    const last = parts.at(-1);
    if (last?.kind === kind) last.text += text;
    else parts.push({ kind, text });
  };

  push("same", a.slice(0, head).join(""));
  if (x.length * y.length > LIMIT) {
    push("gone", x.join(""));
    push("new", y.join(""));
  } else {
    const w = y.length + 1;
    const best = new Uint32Array((x.length + 1) * w);
    for (let i = x.length - 1; i >= 0; i--)
      for (let j = y.length - 1; j >= 0; j--)
        best[i * w + j] = x[i] === y[j] ? best[(i + 1) * w + j + 1] + 1 : Math.max(best[(i + 1) * w + j], best[i * w + j + 1]);
    let i = 0;
    let j = 0;
    while (i < x.length || j < y.length) {
      if (i < x.length && j < y.length && x[i] === y[j]) push("same", x[i++] && y[j++]);
      else if (j >= y.length || (i < x.length && best[(i + 1) * w + j] >= best[i * w + j + 1])) push("gone", x[i++]);
      else push("new", y[j++]);
    }
  }
  push("same", a.slice(a.length - tail).join(""));
  return parts;
}
