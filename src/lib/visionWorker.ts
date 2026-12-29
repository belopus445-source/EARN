/**
 * Web Worker с «глазом» — визуальной нейросетью Xenova/vit-gpt2-image-captioning
 * (ViT-энкодер + GPT-2-декодер, ~350 МБ в fp32) через transformers.js.
 *
 * Модель скачивается один раз (Cache API в браузере) и дальше живёт локально.
 * wasm-рантайм ONNX Runtime отдаём из самой сборки (/ort/*), без CDN.
 */
/// <reference lib="webworker" />

import { pipeline, env } from '@huggingface/transformers';

// Модели с Hugging Face Hub, кэш в Cache API, никаких локальных путей
env.allowLocalModels = false;
env.useBrowserCache = true;

export type VisionWorkerIn =
  | { type: 'configure'; wasmPaths: string; mirror?: string }
  | { type: 'load' }
  | { type: 'caption'; image: Blob }
  | { type: 'dispose' };

export type VisionWorkerOut =
  | { type: 'progress'; file: string; loaded: number; total: number; ratio: number; aggregateRatio: number; status: string }
  | { type: 'ready'; backend: string }
  | { type: 'status'; message: string }
  | { type: 'caption'; text: string }
  | { type: 'error'; stage: 'load' | 'caption'; message: string };

const post = (msg: VisionWorkerOut) => (self as unknown as Worker).postMessage(msg);

let captioner: ((image: Blob, options?: Record<string, unknown>) => Promise<Array<{ generated_text: string }>>) | null = null;
let loadingPromise: Promise<void> | null = null;
const fileProgress = new Map<string, { loaded: number; total: number }>();

function aggregate(): { ratio: number; loaded: number; total: number } {
  let loaded = 0;
  let total = 0;
  for (const { loaded: l, total: t } of fileProgress.values()) {
    loaded += l;
    total += t;
  }
  return { ratio: total > 0 ? loaded / total : 0, loaded, total };
}

function onProgress(p: { status: string; file?: string; loaded?: number; total?: number; progress?: number }) {
  const file = p.file ?? 'unknown';
  if (p.status === 'progress' || p.status === 'download') {
    const prev = fileProgress.get(file) ?? { loaded: 0, total: 0 };
    const next = {
      loaded: p.loaded ?? prev.loaded,
      total: p.total ?? prev.total,
    };
    fileProgress.set(file, next);
    const agg = aggregate();
    post({
      type: 'progress',
      file,
      loaded: next.loaded,
      total: next.total,
      ratio: next.total > 0 ? next.loaded / next.total : 0,
      aggregateRatio: agg.ratio,
      status: p.status,
    });
  } else if (p.status === 'done') {
    const prev = fileProgress.get(file);
    if (prev) fileProgress.set(file, { loaded: prev.total || prev.loaded, total: prev.total || prev.loaded });
    const agg = aggregate();
    post({ type: 'progress', file, loaded: agg.loaded, total: agg.total, ratio: 1, aggregateRatio: agg.ratio, status: 'done' });
  } else if (p.status === 'initiate' || p.status === 'ready') {
    post({ type: 'status', message: p.status === 'ready' ? 'Модель готова' : 'Подготовка файлов модели…' });
  }
}

async function load(): Promise<void> {
  if (captioner) return;
  if (loadingPromise) return loadingPromise;
  loadingPromise = (async () => {
    // Полноразмерная fp32-версия по выбору (пользователь выбрал «максимум качества»);
    // при отсутствии WebGPU пробуем wasm.
    const attempts: Array<{ device: 'webgpu' | 'wasm'; dtype: 'fp32' }> = [
      { device: 'webgpu', dtype: 'fp32' },
      { device: 'wasm', dtype: 'fp32' },
    ];
    let lastError: unknown = null;
    fileProgress.clear();
    for (const attempt of attempts) {
      try {
        post({ type: 'status', message: attempt.device === 'webgpu' ? 'Загружаю модель (WebGPU)…' : 'Загружаю модель (WASM)…' });
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        captioner = (await (pipeline as any)('image-to-text', 'Xenova/vit-gpt2-image-captioning', {
          device: attempt.device,
          dtype: attempt.dtype,
          progress_callback: onProgress,
        })) as typeof captioner;
        post({ type: 'ready', backend: attempt.device });
        return;
      } catch (err) {
        lastError = err;
        captioner = null;
        fileProgress.clear();
        post({ type: 'status', message: `WebGPU не сработал, пробую WASM… (${String((err as Error)?.message ?? err).slice(0, 120)})` });
      }
    }
    throw lastError instanceof Error ? lastError : new Error(String(lastError));
  })().catch((err) => {
    loadingPromise = null;
    post({ type: 'error', stage: 'load', message: String(err?.message ?? err) });
    throw err;
  });
  return loadingPromise;
}

self.onmessage = async (event: MessageEvent<VisionWorkerIn>) => {
  const msg = event.data;
  try {
    if (msg.type === 'configure') {
      // Куда складывать .wasm рантайм ONNX Runtime (мы кладём его в /ort/ сборки)
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (env as any).backends.onnx.wasm.wasmPaths = msg.wasmPaths;
      if (msg.mirror && msg.mirror.trim()) {
        // Зеркало Hugging Face Hub, например https://hf-mirror.com
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        (env as any).remoteHost = msg.mirror.trim().replace(/\/+$/, '');
      }
      return;
    }
    if (msg.type === 'load') {
      await load().catch(() => undefined);
      return;
    }
    if (msg.type === 'caption') {
      await load();
      if (!captioner) throw new Error('Модель не загружена');
      const out = await captioner(msg.image, { do_sample: false, max_new_tokens: 40 });
      const text = out?.[0]?.generated_text?.trim() ?? '';
      post({ type: 'caption', text });
      return;
    }
    if (msg.type === 'dispose') {
      captioner = null;
      loadingPromise = null;
      fileProgress.clear();
      return;
    }
  } catch (err) {
    const stage: 'load' | 'caption' = captioner ? 'caption' : 'load';
    post({ type: 'error', stage, message: String((err as Error)?.message ?? err) });
  }
};

export {};
