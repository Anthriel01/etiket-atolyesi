export function Progress({ done, total }: { done: number; total: number }) {
  const part = total ? done / total : 0;
  return (
    <div className="h-1 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={done} aria-valuemax={total}>
      <div className="h-full origin-left bg-done" style={{ transform: `scaleX(${part})` }} />
    </div>
  );
}
