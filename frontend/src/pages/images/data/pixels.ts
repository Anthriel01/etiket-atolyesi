const KEEP = 8;
const cache = new Map<string, { image: HTMLImageElement; ready: Promise<void> }>();

/** Decodes an image ahead of time and keeps the last few, so moving on shows no blank frame. */
export function loadPixels(src: string): Promise<void> {
  const known = cache.get(src);
  if (known) {
    cache.delete(src);
    cache.set(src, known);
    return known.ready;
  }
  const image = new Image();
  image.src = src;
  const ready = image.decode().catch(() => {
    cache.delete(src);
    throw new Error("Bu görsel açılamadı. Dosya bozuk ya da desteklenmeyen bir biçimde olabilir.");
  });
  cache.set(src, { image, ready });
  if (cache.size > KEEP) cache.delete(cache.keys().next().value!);
  return ready;
}
