/**
 * «Нейросеть-художник» — это имплицитная нейронная сеть (INR):
 * маленький многослойный перцептрон (координаты → пиксель), который
 * создаётся с нуля под каждое изображение и ОБУЧАЕТСЯ запоминать его
 * прямо у вас на глазах (gradient descent, Adam, MSE).
 *
 * Именно поэтому её честно называть «новорождённой нейросетью, которая
 * пытается срисовать изображение»: веса инициализируются случайно,
 * а картинка проявляется из шума шаг за шагом.
 *
 * Всё обучение идёт локально на GPU (WebGL через TensorFlow.js),
 * без передачи данных на сервер.
 */

import * as tf from '@tensorflow/tfjs';
import { applyGradeToPixels, NEUTRAL_GRADE, type Grade } from './directives';

export interface ArtistSettings {
  /** макс. сторона рабочего холста нейросети, px */
  size: number;
  /** ширина скрытых слоёв */
  width: number;
  /** число скрытых sin-слоёв */
  depth: number;
  /** число октав позиционной кодировки (2^i * pi) */
  bins: number;
  /** сила акцента на контурах в функции потерь, 0..3 */
  edge: number;
  /** скорость обучения (Adam) */
  lr: number;
  /** число шагов обучения */
  steps: number;
  /** финальный рендер в 2× качестве через ту же сеть (INR — непрерывная) */
  supersample: boolean;
}

export const DEFAULT_ARTIST_SETTINGS: ArtistSettings = {
  size: 160,
  width: 64,
  depth: 3,
  bins: 6,
  edge: 1.1,
  lr: 0.004,
  steps: 1500,
  supersample: true,
};

export interface TrainProgress {
  step: number;
  steps: number;
  loss: number;
}

export interface TrainResult {
  canvas: AnyCanvas;
  stoppedEarly: boolean;
  history: number[];
  width: number;
  height: number;
}

export type { AnyCanvas };
export interface TrainCallbacks {
  onProgress?: (p: TrainProgress) => void;
  onPreview?: (canvas: AnyCanvas) => void;
  shouldStop?: () => boolean;
}

const linspace = (a: number, b: number, n: number) => {
  const out = new Float32Array(n);
  if (n === 1) {
    out[0] = (a + b) / 2;
    return out;
  }
  const step = (b - a) / (n - 1);
  for (let i = 0; i < n; i++) out[i] = a + i * step;
  return out;
};
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));

/** Canvas работает и в главном потоке (HTMLCanvasElement), и в Web Worker'е (OffscreenCanvas) */
type AnyCanvas = HTMLCanvasElement | OffscreenCanvas;
type AnyCtx = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

function makeCanvas(width: number, height: number): AnyCanvas {
  if (typeof OffscreenCanvas !== 'undefined') return new OffscreenCanvas(width, height);
  const cv = document.createElement('canvas');
  cv.width = width;
  cv.height = height;
  return cv;
}
function ctx2d(canvas: AnyCanvas): AnyCtx {
  return canvas.getContext('2d') as AnyCtx;
}

/** Глобально уникальные имена переменных: tf.js не даёт переиспользовать имя даже после dispose */
let artistInstanceCounter = 0;

export class NewbornArtist {
  static async ensureBackend(): Promise<string> {
    try {
      const ok = await tf.setBackend('webgl');
      if (ok) {
        await tf.ready();
        return 'webgl';
      }
    } catch {
      /* fallback */
    }
    try {
      await tf.setBackend('cpu');
      await tf.ready();
      return 'cpu';
    } catch {
      return tf.getBackend();
    }
  }

  private source: HTMLCanvasElement | HTMLImageElement | ImageBitmap;
  private settings: ArtistSettings;
  private grade: Grade;

  private W = 0;
  private H = 0;
  private coords: tf.Tensor2D | null = null;
  private target: tf.Tensor2D | null = null;
  private pixelWeights: tf.Tensor2D | null = null;

  private hidden: { w: tf.Variable; b: tf.Variable }[] = [];
  private outW: tf.Variable | null = null;
  private outB: tf.Variable | null = null;
  private optimizer: tf.Optimizer | null = null;

  private stopRequested = false;
  private disposed = false;
  private readonly instanceId = ++artistInstanceCounter;
  readonly lossHistory: number[] = [];

  constructor(source: HTMLCanvasElement | HTMLImageElement | ImageBitmap, settings: ArtistSettings, grade: Grade = NEUTRAL_GRADE) {
    this.source = source;
    this.settings = { ...settings };
    this.grade = { ...grade };
  }

  stop() {
    this.stopRequested = true;
  }

  /** Стадия подготовки: масштабирование, грейдинг по директивам глаза, Sobel-веса. */
  private prepare(): void {
    const img = this.source;
    const maxSide = this.settings.size;
    const scale = Math.min(1, maxSide / Math.max(1, Math.max(img.width, img.height)));
    this.W = Math.max(16, Math.round(img.width * scale));
    this.H = Math.max(16, Math.round(img.height * scale));
    const { W, H } = this;

    const cv = makeCanvas(W, H);
    const ctx = ctx2d(cv);
    ctx.fillStyle = '#f7f4ec'; // «бумага» — на случай прозрачных PNG
    ctx.fillRect(0, 0, W, H);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(img as CanvasImageSource, 0, 0, W, H);
    const imgData = ctx.getImageData(0, 0, W, H);

    const N = W * H;
    const raw = new Float32Array(N * 3);
    for (let i = 0; i < N * 3; i++) raw[i] = imgData.data[Math.floor(i / 3) * 4 + (i % 3)] / 255;
    const graded = applyGradeToPixels(raw, this.grade);

    // Координаты: x ∈ [-aspect, aspect], y ∈ [-1, 1], построчно (как пиксели)
    const aspect = W / H;
    const xs = linspace(-aspect, aspect, W);
    const ys = linspace(-1, 1, H);
    const coordsArr = new Float32Array(N * 2);
    let k = 0;
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        coordsArr[k++] = xs[x];
        coordsArr[k++] = ys[y];
      }
    }

    // Sobel-веса: акцентируем контуры в функции потерь (эффективная сила = edge × edgeGain глаза)
    const gray = new Float32Array(N);
    for (let i = 0; i < N; i++) {
      gray[i] = 0.2126 * graded[i * 3] + 0.7152 * graded[i * 3 + 1] + 0.0722 * graded[i * 3 + 2];
    }
    const strength = this.settings.edge * this.grade.edgeGain;
    const weightsArr = new Float32Array(N);
    let maxMag = 0;
    const mags = new Float32Array(N);
    const at = (x: number, y: number) => {
      const cx = Math.min(W - 1, Math.max(0, x));
      const cy = Math.min(H - 1, Math.max(0, y));
      return gray[cy * W + cx];
    };
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const gx =
          -at(x - 1, y - 1) - 2 * at(x - 1, y) - at(x - 1, y + 1) +
          at(x + 1, y - 1) + 2 * at(x + 1, y) + at(x + 1, y + 1);
        const gy =
          -at(x - 1, y - 1) - 2 * at(x, y - 1) - at(x + 1, y - 1) +
          at(x - 1, y + 1) + 2 * at(x, y + 1) + at(x + 1, y + 1);
        const m = Math.hypot(gx, gy) / 4;
        mags[y * W + x] = m;
        if (m > maxMag) maxMag = m;
      }
    }
    let mean = 0;
    for (let i = 0; i < N; i++) {
      const mn = maxMag > 1e-6 ? mags[i] / maxMag : 0;
      weightsArr[i] = 1 + strength * mn;
      mean += weightsArr[i];
    }
    mean /= N;
    for (let i = 0; i < N; i++) weightsArr[i] /= mean; // держим MSE в привычном масштабе

    this.coords = tf.tensor2d(coordsArr, [N, 2]);
    this.target = tf.tensor2d(graded, [N, 3]);
    this.pixelWeights = tf.tensor2d(weightsArr, [N, 1]);
  }

  private buildModel(): void {
    const F = 2 + this.settings.bins * 4 + 4; // x, y + sin/cos-октавы + 4 кондиции глаза
    const hiddenWidths: number[] = [];
    for (let i = 0; i < this.settings.depth; i++) hiddenWidths.push(this.settings.width);

    let fanIn = F;
    const uid = this.instanceId;
    this.hidden = hiddenWidths.map((units, i) => {
      const w = tf.variable(
        tf.randomNormal([fanIn, units], 0, Math.sqrt(2 / fanIn)),
        true,
        `hidden_w_${uid}_${i}`,
      );
      const b = tf.variable(tf.zeros([units]), true, `hidden_b_${uid}_${i}`);
      fanIn = units;
      return { w, b };
    });
    this.outW = tf.variable(tf.randomNormal([fanIn, 3], 0, 0.06), true, `out_w_${uid}`);
    this.outB = tf.variable(tf.zeros([3]), true, `out_b_${uid}`);
  }

  private encode(coords: tf.Tensor2D): tf.Tensor2D {
    const N = coords.shape[0];
    const xs = tf.reshape(tf.slice(coords, [0, 0], [-1, 1]), [N]);
    const ys = tf.reshape(tf.slice(coords, [0, 1], [-1, 1]), [N]);
    const parts: tf.Tensor[] = [xs, ys];
    for (let i = 0; i < this.settings.bins; i++) {
      const s = Math.PI * Math.pow(2, i);
      parts.push(tf.sin(tf.mul(xs, s)));
      parts.push(tf.cos(tf.mul(xs, s)));
      parts.push(tf.sin(tf.mul(ys, s)));
      parts.push(tf.cos(tf.mul(ys, s)));
    }
    // Кондиция: «глаз» передаёт художнику гамму/насыщенность/контраст/яркость как входной вектор
    const g = this.grade;
    parts.push(tf.fill([N], g.warmth * 0.5));
    parts.push(tf.fill([N], (g.saturation - 1) * 0.5));
    parts.push(tf.fill([N], (g.contrast - 1) * 0.5));
    parts.push(tf.fill([N], (g.brightness - 1) * 0.5));
    return tf.stack(parts, 1) as tf.Tensor2D;
  }

  private forward(coords: tf.Tensor2D): tf.Tensor2D {
    let h = this.encode(coords);
    for (const layer of this.hidden) {
      h = tf.sin(tf.add(tf.matMul(h, layer.w), layer.b)) as tf.Tensor2D;
    }
    return tf.sigmoid(tf.add(tf.matMul(h, this.outW!), this.outB!)) as tf.Tensor2D;
  }

  private variables(): tf.Variable[] {
    const vars: tf.Variable[] = [];
    for (const l of this.hidden) vars.push(l.w, l.b);
    if (this.outW) vars.push(this.outW);
    if (this.outB) vars.push(this.outB);
    return vars;
  }

  private makeCost(): () => tf.Scalar {
    const coords = this.coords!;
    const target = this.target!;
    const weights = this.pixelWeights!;
    return () =>
      tf.tidy(() => {
        const pred = this.forward(coords);
        const se = tf.square(tf.sub(pred, target));
        return tf.mean(tf.mul(se, weights)) as tf.Scalar;
      });
  }

  /** Рендер сети на произвольном масштабе (INR — непрерывная функция координат). */
  private renderToCanvas(scale: number): AnyCanvas {
    const { W, H } = this;
    const w = Math.max(1, Math.round(W * scale));
    const h = Math.max(1, Math.round(H * scale));
    const aspect = W / H;
    const xs = linspace(-aspect, aspect, w);
    const ys = linspace(-1, 1, h);
    const N = w * h;
    const coordsArr = new Float32Array(N * 2);
    let k = 0;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        coordsArr[k++] = xs[x];
        coordsArr[k++] = ys[y];
      }
    }
    const pixels = tf.tidy(() => {
      const coords = tf.tensor2d(coordsArr, [N, 2]);
      const pred = this.forward(coords);
      return pred.arraySync() as number[][];
    });
    const cv = makeCanvas(w, h);
    const ctx = ctx2d(cv);
    const imgData = ctx.createImageData(w, h);
    for (let i = 0; i < N; i++) {
      imgData.data[i * 4] = clamp01(pixels[i][0]) * 255;
      imgData.data[i * 4 + 1] = clamp01(pixels[i][1]) * 255;
      imgData.data[i * 4 + 2] = clamp01(pixels[i][2]) * 255;
      imgData.data[i * 4 + 3] = 255;
    }
    ctx.putImageData(imgData, 0, 0);
    return cv;
  }

  async train(callbacks: TrainCallbacks = {}): Promise<TrainResult> {
    this.prepare();
    this.buildModel();
    this.optimizer = tf.train.adam(this.settings.lr);
    const varList = this.variables();
    const cost = this.makeCost();
    const steps = this.settings.steps;
    const previewEvery = Math.max(1, Math.floor(steps / 60));
    const previewScale = Math.min(1, 128 / Math.max(this.W, this.H));
    const shouldStop = callbacks.shouldStop ?? (() => false);
    let stoppedEarly = false;

    // Начальный «кадр из шума» — сразу показываем, что малыш только родился
    callbacks.onPreview?.(this.renderToCanvas(previewScale));

    for (let i = 0; i < steps; i++) {
      if (this.stopRequested || shouldStop()) {
        stoppedEarly = true;
        break;
      }
      const lossTensor = this.optimizer.minimize(cost, true, varList) as tf.Scalar;
      const lossValue = lossTensor.dataSync()[0];
      lossTensor.dispose();
      this.lossHistory.push(lossValue);

      if (i % 4 === 0) {
        await tf.nextFrame();
      }
      if (i % previewEvery === 0 || i === steps - 1) {
        callbacks.onProgress?.({ step: i + 1, steps, loss: lossValue });
        callbacks.onPreview?.(this.renderToCanvas(previewScale));
      }
    }

    const finalScale = this.settings.supersample ? 2 : 1;
    const finalCanvas = this.renderToCanvas(finalScale);
    callbacks.onProgress?.({ step: Math.min(steps, this.lossHistory.length), steps, loss: this.lossHistory[this.lossHistory.length - 1] ?? 0 });
    callbacks.onPreview?.(this.renderToCanvas(1));
    return {
      canvas: finalCanvas,
      stoppedEarly,
      history: [...this.lossHistory],
      width: finalCanvas.width,
      height: finalCanvas.height,
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    for (const v of this.variables()) v.dispose();
    this.optimizer?.dispose();
    this.coords?.dispose();
    this.target?.dispose();
    this.pixelWeights?.dispose();
    this.hidden = [];
    this.outW = null;
    this.outB = null;
  }
}
