/** Галерея работ в localStorage (внутри устройства, без сервера). */

export interface GalleryItem {
  id: string;
  createdAt: number;
  title: string;
  /** dataURL JPEG миниатюры (для сетки) */
  thumb: string;
  /** dataURL JPEG полной работы (≤512px) */
  image: string;
  width: number;
  height: number;
  directive?: string;
}

const KEY = 'neuroartist.gallery.v1';
const MAX_ITEMS = 12;

export function loadGallery(): GalleryItem[] {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as GalleryItem[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveGallery(items: GalleryItem[]): boolean {
  try {
    localStorage.setItem(KEY, JSON.stringify(items.slice(0, MAX_ITEMS)));
    return true;
  } catch (err) {
    console.warn('Галерея переполнена, удаляю самые старые работы…', err);
    // Выкидываем половину хвоста и пробуем ещё раз
    try {
      localStorage.setItem(KEY, JSON.stringify(items.slice(0, Math.max(1, Math.floor(MAX_ITEMS / 2)))));
      return true;
    } catch {
      return false;
    }
  }
}

export function addToGallery(item: GalleryItem): GalleryItem[] {
  const items = [item, ...loadGallery()];
  saveGallery(items);
  return loadGallery();
}

export function removeFromGallery(id: string): GalleryItem[] {
  const items = loadGallery().filter((i) => i.id !== id);
  saveGallery(items);
  return loadGallery();
}

export function clearGallery(): GalleryItem[] {
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* noop */
  }
  return [];
}

function canvasToJpeg(canvas: HTMLCanvasElement, maxSize: number, quality: number): string {
  const scale = Math.min(1, maxSize / Math.max(canvas.width, canvas.height));
  const w = Math.max(1, Math.round(canvas.width * scale));
  const h = Math.max(1, Math.round(canvas.height * scale));
  const cv = document.createElement('canvas');
  cv.width = w;
  cv.height = h;
  const ctx = cv.getContext('2d')!;
  ctx.fillStyle = '#f7f4ec';
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(canvas, 0, 0, w, h);
  return cv.toDataURL('image/jpeg', quality);
}

export function makeGalleryItem(resultCanvas: HTMLCanvasElement, directive?: string): GalleryItem {
  const id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
  const full = canvasToJpeg(resultCanvas, 512, 0.82);
  const thumb = canvasToJpeg(resultCanvas, 220, 0.75);
  return {
    id,
    createdAt: Date.now(),
    title: `Работа от ${new Date().toLocaleString('ru-RU', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}`,
    thumb,
    image: full,
    width: resultCanvas.width,
    height: resultCanvas.height,
    directive,
  };
}
