/** Клиент «глаза»: управляет Web Worker'ом, отдаёт прогресс скачивания и подпись. */

import type { VisionWorkerIn, VisionWorkerOut } from './visionWorker';

export interface VisionProgress {
  /** 0..1 по всем файлам модели */
  aggregateRatio: number;
  /** байт загружено суммарно */
  loadedBytes: number;
  /** байт всего по известным файлам */
  totalBytes: number;
  /** текущий файл */
  file?: string;
  /** статусная строка для UI */
  message: string;
}

export type VisionState =
  | { status: 'idle' }
  | { status: 'downloading'; progress: VisionProgress }
  | { status: 'ready'; backend: string }
  | { status: 'captioning' }
  | { status: 'error'; message: string };

type Handler = (state: VisionState) => void;

export class VisionEye {
  private worker: Worker | null = null;
  private handler: Handler | null = null;
  private mirror: string;
  private backend: string | null = null;
  private fileBytes = new Map<string, { loaded: number; total: number }>();
  private ready = false;

  constructor(mirror?: string) {
    this.mirror = mirror && mirror.trim() ? mirror.trim() : 'https://huggingface.co';
  }

  setMirror(mirror: string) {
    this.mirror = mirror && mirror.trim() ? mirror.trim() : 'https://huggingface.co';
  }

  subscribe(handler: Handler) {
    this.handler = handler;
  }

  private emit(state: VisionState) {
    this.handler?.(state);
  }

  private ensureWorker(): Worker {
    if (this.worker) return this.worker;
    this.worker = new Worker(new URL('./visionWorker.ts', import.meta.url), { type: 'module' });
    this.worker.onmessage = (event: MessageEvent<VisionWorkerOut>) => this.onWorkerMessage(event.data);
    this.worker.onerror = (event) => {
      this.emit({ status: 'error', message: event.message || 'Ошибка Web Worker («глаз»)' });
    };
    const base = new URL('.', document.baseURI);
    const wasmPaths = new URL('ort/', base).href;
    this.post({ type: 'configure', wasmPaths, mirror: this.mirror });
    return this.worker;
  }

  private post(msg: VisionWorkerIn) {
    this.ensureWorker().postMessage(msg);
  }

  private onWorkerMessage(msg: VisionWorkerOut) {
    switch (msg.type) {
      case 'progress': {
        this.fileBytes.set(msg.file, { loaded: msg.loaded, total: msg.total });
        let loaded = 0;
        let total = 0;
        for (const v of this.fileBytes.values()) {
          loaded += v.loaded;
          total += v.total;
        }
        const ratio = total > 0 ? loaded / total : msg.aggregateRatio;
        this.emit({
          status: 'downloading',
          progress: {
            aggregateRatio: ratio,
            loadedBytes: loaded,
            totalBytes: total,
            file: msg.file,
            message: `Скачиваю нейросеть-глаз… ${formatBytes(loaded)} из ${total > 0 ? formatBytes(total) : '…'}`,
          },
        });
        return;
      }
      case 'status':
        this.emit({
          status: 'downloading',
          progress: {
            aggregateRatio: this.currentRatio(),
            loadedBytes: 0,
            totalBytes: 0,
            message: msg.message,
          },
        });
        return;
      case 'ready':
        this.ready = true;
        this.backend = msg.backend;
        this.emit({ status: 'ready', backend: msg.backend });
        return;
      case 'caption':
        this.pendingCaption?.(msg.text);
        this.pendingCaption = null;
        return;
      case 'error':
        if (msg.stage === 'load') this.ready = false;
        this.emit({ status: 'error', message: msg.message });
        if (this.pendingCaption) {
          this.pendingCaption(`Ошибка: ${msg.message}`);
          this.pendingCaption = null;
        }
        return;
    }
  }

  private currentRatio(): number {
    let loaded = 0;
    let total = 0;
    for (const v of this.fileBytes.values()) {
      loaded += v.loaded;
      total += v.total;
    }
    return total > 0 ? loaded / total : 0;
  }

  private pendingCaption: ((text: string) => void) | null = null;

  /** Начать загрузку модели (идемпотентно). */
  loadModel(): void {
    this.ensureWorker();
    this.emit({
      status: 'downloading',
      progress: { aggregateRatio: this.currentRatio(), loadedBytes: 0, totalBytes: 0, message: 'Соединяюсь с Hugging Face Hub…' },
    });
    this.post({ type: 'load' });
  }

  isReady(): boolean {
    return this.ready;
  }

  getBackend(): string | null {
    return this.backend;
  }

  /** Описание изображения. Если модель ещё не загружена — сначала загружает (прогресс пойдёт в subscribe). */
  async caption(image: Blob): Promise<string> {
    this.ensureWorker();
    return new Promise<string>((resolve) => {
      this.pendingCaption = resolve;
      if (this.ready) {
        this.emit({ status: 'captioning' });
      } else {
        this.emit({
          status: 'downloading',
          progress: { aggregateRatio: this.currentRatio(), loadedBytes: 0, totalBytes: 0, message: 'Соединяюсь с Hugging Face Hub…' },
        });
      }
      this.post({ type: 'caption', image });
    });
  }

  dispose() {
    try {
      this.post({ type: 'dispose' });
    } catch {
      /* worker уже мёртв */
    }
    this.worker?.terminate();
    this.worker = null;
    this.ready = false;
    this.fileBytes.clear();
    this.pendingCaption = null;
  }
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 МБ';
  const mb = bytes / (1024 * 1024);
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} ГБ`;
  return `${mb.toFixed(1)} МБ`;
}
