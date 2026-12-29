/**
 * Web Worker нейросети-художника.
 *
 * Вся тяжёлая математика (обучение INR на WebGL/WASM) выполняется здесь,
 * вне основного потока: интерфейс остаётся плавным, пока сеть рисует.
 * Превью отдаём как переносимые ImageBitmap — нулевое копирование.
 */
/// <reference lib="webworker" />

import { NewbornArtist, type ArtistSettings } from './artist';
import type { Grade } from './directives';

export type ArtistWorkerIn =
  | { type: 'start'; id: number; bitmap: ImageBitmap; settings: ArtistSettings; grade: Grade }
  | { type: 'stop' };

export type ArtistWorkerOut =
  | { type: 'progress'; id: number; step: number; steps: number; loss: number }
  | { type: 'preview'; id: number; bitmap: ImageBitmap; final: boolean }
  | { type: 'done'; id: number; bitmap: ImageBitmap; stoppedEarly: boolean; width: number; height: number }
  | { type: 'error'; id: number; message: string };

const post = (msg: ArtistWorkerOut, transfer: Transferable[] = []) =>
  (self as unknown as Worker).postMessage(msg, transfer);

let current: NewbornArtist | null = null;
let stopRequested = false;
let pendingPreviews = 0;

self.onmessage = async (event: MessageEvent<ArtistWorkerIn>) => {
  const msg = event.data;

  if (msg.type === 'stop') {
    stopRequested = true;
    current?.stop();
    return;
  }

  if (msg.type !== 'start') return;

  const { id, bitmap, settings, grade } = msg;
  stopRequested = false;

  // Останавливаем предыдущую сеть, если она ещё жива
  current?.dispose();
  current = null;

  try {
    await NewbornArtist.ensureBackend();
    const artist = new NewbornArtist(bitmap, settings, grade);
    current = artist;

    const result = await artist.train({
      shouldStop: () => stopRequested,
      onProgress: (p) => post({ type: 'progress', id, step: p.step, steps: p.steps, loss: p.loss }),
      onPreview: (canvas) => {
        if (pendingPreviews >= 2) return; // не создаём очередь — превью можно пропустить
        pendingPreviews += 1;
        void (async () => {
          try {
            const bmp = await createImageBitmap(canvas as CanvasImageSource);
            post({ type: 'preview', id, bitmap: bmp, final: false }, [bmp]);
          } catch {
            /* превью можно пропустить */
          } finally {
            pendingPreviews -= 1;
          }
        })();
      },
    });

    // Финальный кадр (2× при включённом supersample)
    const finalBitmap = await createImageBitmap(result.canvas as CanvasImageSource);
    post({ type: 'done', id, bitmap: finalBitmap, stoppedEarly: result.stoppedEarly, width: finalBitmap.width, height: finalBitmap.height }, [finalBitmap]);
    artist.dispose();
    if (current === artist) current = null;
    bitmap.close();
  } catch (err) {
    post({ type: 'error', id, message: String((err as Error)?.message ?? err) });
  }
};

export {};
