/**
 * «Болтунишка» — новорождённая болтливая нейросеть.
 *
 * Символьная GRU (embedding → GRU → softmax), создаётся с нуля и обучается
 * ПРЯМО В БРАУЗЕРЕ на корпусе русской классики (общественное достояние),
 * который скачивается вместе с приложением: публичная папка datasets/.
 *
 * Никаких готовых весов не грузится — сеть буквально «рождается» на ваших глазах.
 */

import * as tf from '@tensorflow/tfjs';

export interface ChatterSettings {
  /** длина контекста, символов */
  seqLen: number;
  /** размерность эмбеддинга символов */
  embedding: number;
  /** число GRU-нейронов */
  units: number;
  /** скорость обучения (Adam) */
  lr: number;
  /** шагов обучения */
  steps: number;
  /** температура сэмплирования (0.2 — «как в книге», 1.4 — хаос) */
  temperature: number;
  /** макс. длина ответа, символов */
  maxReply: number;
}

export const DEFAULT_CHATTER_SETTINGS: ChatterSettings = {
  seqLen: 48,
  embedding: 48,
  units: 176,
  lr: 0.005,
  steps: 1500,
  temperature: 0.85,
  maxReply: 180,
};

export interface ChatterProgress {
  step: number;
  steps: number;
  loss: number;
}

export interface CorpusInfo {
  chars: number;
  lines: number;
  vocab: number;
  bytes: number;
}

export interface ChatterCallbacks {
  onProgress?: (p: ChatterProgress) => void;
  shouldStop?: () => boolean;
}

const BATCH_SIZE = 32;
const SAMPLE_TOP_K = 40;

export class NewbornChatter {
  private model: tf.Sequential | null = null;
  private vocab: string[] = [];
  private idOf = new Map<string, number>();
  private padId = 0;
  private data: Uint16Array | null = null;
  private stopRequested = false;
  readonly lossHistory: number[] = [];

  /** Загружает текст корпуса, строит словарь символов и тензор данных. */
  loadCorpus(text: string): CorpusInfo {
    const unique = Array.from(new Set(text));
    unique.sort();
    this.vocab = unique;
    this.idOf = new Map(unique.map((c, i) => [c, i]));
    this.padId = this.idOf.get('\n') ?? 0;
    const data = new Uint16Array(text.length);
    let j = 0;
    for (const ch of text) {
      data[j++] = this.idOf.get(ch) ?? this.padId;
    }
    this.data = data;
    return {
      chars: text.length,
      lines: text.split('\n').length,
      vocab: unique.length,
      bytes: new Blob([text]).size,
    };
  }

  isReady(): boolean {
    return !!this.model && !!this.data;
  }

  paramsCount(): number {
    if (!this.model) {
      // оценка до создания модели
      const v = this.vocab.length || 101;
      const e = DEFAULT_CHATTER_SETTINGS.embedding * v;
      const gru = 3 * (DEFAULT_CHATTER_SETTINGS.embedding + DEFAULT_CHATTER_SETTINGS.units) * DEFAULT_CHATTER_SETTINGS.units;
      const dense = (DEFAULT_CHATTER_SETTINGS.units + 1) * v;
      return e + gru + dense;
    }
    return this.model.countParams();
  }

  stop(): void {
    this.stopRequested = true;
  }

  private buildModel(vocabSize: number, settings: ChatterSettings): tf.Sequential {
    const model = tf.sequential();
    model.add(
      tf.layers.embedding({
        inputDim: vocabSize,
        outputDim: settings.embedding,
        inputLength: settings.seqLen,
        embeddingsInitializer: 'glorotNormal',
      }),
    );
    model.add(
      tf.layers.gru({
        units: settings.units,
        recurrentInitializer: 'glorotNormal',
        kernelInitializer: 'glorotNormal',
        recurrentActivation: 'sigmoid',
        activation: 'tanh',
        useBias: true,
      }),
    );
    model.add(tf.layers.dense({ units: vocabSize, activation: 'softmax' }));
    model.compile({
      optimizer: tf.train.adam(settings.lr),
      loss: 'categoricalCrossentropy',
    });
    return model;
  }

  private sampleBatch(seqLen: number, vocabSize: number) {
    const data = this.data!;
    const maxStart = data.length - seqLen - 1;
    const xs = new Int32Array(BATCH_SIZE * seqLen);
    const ys = new Float32Array(BATCH_SIZE * vocabSize);
    for (let b = 0; b < BATCH_SIZE; b++) {
      const start = (Math.random() * maxStart) | 0;
      for (let t = 0; t < seqLen; t++) xs[b * seqLen + t] = data[start + t];
      const next = data[start + seqLen];
      ys[b * vocabSize + next] = 1;
    }
    return {
      xs: tf.tensor2d(xs, [BATCH_SIZE, seqLen], 'int32'),
      ys: tf.tensor2d(ys, [BATCH_SIZE, vocabSize]),
    };
  }

  async train(settings: ChatterSettings, callbacks: ChatterCallbacks = {}): Promise<{ stoppedEarly: boolean; history: number[] }> {
    if (!this.data) throw new Error('Датасет не загружен');
    if (this.model) {
      this.model.dispose();
      this.model = null;
    }
    this.stopRequested = false;
    this.lossHistory.length = 0;

    const vocabSize = this.vocab.length;
    this.model = this.buildModel(vocabSize, settings);
    const shouldStop = callbacks.shouldStop ?? (() => false);
    const progressEvery = Math.max(1, Math.floor(settings.steps / 60));
    let stoppedEarly = false;

    for (let step = 0; step < settings.steps; step++) {
      if (this.stopRequested || shouldStop()) {
        stoppedEarly = true;
        break;
      }
      const { xs, ys } = this.sampleBatch(settings.seqLen, vocabSize);
      const rawLoss = await this.model.trainOnBatch(xs, ys);
      const loss = Array.isArray(rawLoss) ? Number(rawLoss[0]) : Number(rawLoss);
      xs.dispose();
      ys.dispose();
      this.lossHistory.push(loss);

      if (step % 4 === 0) {
        await tf.nextFrame();
      }
      if (step % progressEvery === 0 || step === settings.steps - 1) {
        callbacks.onProgress?.({ step: step + 1, steps: settings.steps, loss });
      }
    }
    callbacks.onProgress?.({
      step: this.lossHistory.length,
      steps: settings.steps,
      loss: this.lossHistory[this.lossHistory.length - 1] ?? 0,
    });
    return { stoppedEarly, history: [...this.lossHistory] };
  }

  private encodePrompt(prompt: string): number[] {
    const ids: number[] = [];
    for (const ch of prompt.toLowerCase()) {
      const id = this.idOf.get(ch);
      if (id !== undefined) ids.push(id);
    }
    return ids;
  }

  private predictDistribution(window: number[], seqLen: number): Float32Array {
    const x = tf.tensor2d([window], [1, seqLen], 'int32');
    const out = this.model!.predict(x) as tf.Tensor;
    const dist = out.dataSync() as Float32Array;
    x.dispose();
    out.dispose();
    return dist;
  }

  private sampleFrom(dist: Float32Array, temperature: number): number {
    const t = Math.max(0.05, temperature);
    // Top-K + температура
    const indexed = Array.from(dist, (p, i) => [p, i] as const).sort((a, b) => b[0] - a[0]).slice(0, SAMPLE_TOP_K);
    let sum = 0;
    const scaled = indexed.map(([p, i]) => {
      const s = Math.pow(Math.max(p, 1e-9), 1 / t);
      sum += s;
      return [s, i] as const;
    });
    let r = Math.random() * sum;
    for (const [s, i] of scaled) {
      r -= s;
      if (r <= 0) return i;
    }
    return scaled[scaled.length - 1][1];
  }

  /** Генерирует ответ на реплику пользователя. */
  generate(prompt: string, settings: Pick<ChatterSettings, 'temperature' | 'maxReply' | 'seqLen'>): string {
    if (!this.model || !this.data) {
      return 'Я ещё не обучен… Нажмите «Обучить Болтунишку».';
    }
    const { seqLen } = settings;
    const ids = this.encodePrompt(prompt);
    const seed = ids.slice(-seqLen);
    while (seed.length < seqLen) seed.unshift(this.padId);
    const window = [...seed];

    let out = '';
    for (let i = 0; i < settings.maxReply; i++) {
      const dist = this.predictDistribution(window, seqLen);
      const nextId = this.sampleFrom(dist, settings.temperature);
      const ch = this.vocab[nextId];
      window.shift();
      window.push(nextId);
      if (ch === '\n') {
        if (out.trim().length >= 8) break; // закончили строку — как в живой реплике
        continue;
      }
      out += ch;
    }
    const reply = out.replace(/\s+/g, ' ').replace(/^[\s—–-]+/, '').trim();
    return reply.length > 0 ? reply : 'м-м… дай подумать…';
  }

  dispose(): void {
    this.stopRequested = true;
    if (this.model) {
      this.model.dispose();
      this.model = null;
    }
    this.data = null;
    this.lossHistory.length = 0;
  }
}
