/**
 * Директивы «глаза» для «художника».
 *
 * Vision-модель (vit-gpt2-image-captioning) выдаёт короткое описание
 * на английском. Мы разбираем его на понятные нейросети-художнику
 * инструкции: цветовая гамма, насыщенность, контраст, сила контуров.
 * Это и есть «описание изображения нейросети, которая рисует».
 */

export interface Grade {
  /** -1 … +1: отрицательное = холодная гамма, положительное = тёплая */
  warmth: number;
  /** множитель насыщенности, 0.25 … 1.6 */
  saturation: number;
  /** множитель контраста, 0.85 … 1.35 */
  contrast: number;
  /** множитель яркости, 0.75 … 1.15 */
  brightness: number;
  /** множитель силы контуров в лоссе художника, 0.5 … 1.6 */
  edgeGain: number;
}

export const NEUTRAL_GRADE: Grade = {
  warmth: 0,
  saturation: 1,
  contrast: 1,
  brightness: 1,
  edgeGain: 1,
};

export interface Directive {
  /** исходная реплика глаза (английский) */
  captionEn: string;
  /** разобранные инструкции — то, что «получил художник» */
  grade: Grade;
  /** короткие чипы для интерфейса (русский) */
  tags: string[];
  /** человекочитаемая строка: что именно передано художнику */
  summaryRu: string;
  /** найденные ключевые слова (для прозрачности парсинга) */
  matched: string[];
}

const WARM = [
  'sun', 'sunny', 'sunset', 'sunrise', 'golden', 'desert', 'fire', 'candle',
  'autumn', 'fall', 'orange', 'red', 'yellow', 'beach', 'bonfire', 'lava',
  'copper', 'amber', 'honey', 'warm',
];
const COOL = [
  'snow', 'snowy', 'ice', 'icy', 'winter', 'frost', 'frozen', 'arctic', 'glacier',
  'sea', 'ocean', 'water', 'rain', 'rainy', 'river', 'lake', 'blue', 'teal',
  'whale', 'shark', 'mountain', 'mist', 'fog', 'cold',
];
const VIVID = [
  'colorful', 'colourful', 'rainbow', 'vivid', 'vibrant', 'bright', 'flowers',
  'flower', 'garden', 'carnival', 'festival', 'balloon', 'balloons', 'candy',
];
const DARK = [
  'night', 'dark', 'darkness', 'shadow', 'moon', 'moonlight', 'cave', 'storm',
  'lightning', 'silhouette', 'eclipse',
];
const MONO = ['black and white', 'monochrome', 'grayscale', 'greyscale', 'b&w'];
const SOFT_SUBJECT = [
  'portrait', 'face', 'girl', 'boy', 'woman', 'man', 'child', 'baby', 'kitten',
  'cat', 'dog', 'puppy', 'cat.', 'people', 'person',
];
const SHARP_SUBJECT = [
  'architecture', 'building', 'city', 'street', 'bridge', 'tower', 'skyscraper',
  'robot', 'machine', 'car', 'train', 'text', 'sign',
];

function hit(words: string[], text: string): string[] {
  const found: string[] = [];
  for (const w of words) {
    const re = new RegExp(`(^|[^a-z])${w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}([^a-z]|$)`, 'i');
    if (re.test(text)) found.push(w);
  }
  return found;
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

export function parseCaptionToDirective(captionEn: string): Directive {
  const text = ` ${captionEn.toLowerCase().trim()} `;
  const matched: string[] = [];

  const warm = hit(WARM, text); matched.push(...warm);
  const cool = hit(COOL, text); matched.push(...cool);
  const vivid = hit(VIVID, text); matched.push(...vivid);
  const dark = hit(DARK, text); matched.push(...dark);
  const mono = hit(MONO, text); matched.push(...mono);
  const soft = hit(SOFT_SUBJECT, text); matched.push(...soft);
  const sharp = hit(SHARP_SUBJECT, text); matched.push(...sharp);

  let warmth = 0;
  if (warm.length && !cool.length) warmth = 0.85;
  else if (cool.length && !warm.length) warmth = -0.85;
  else if (warm.length && cool.length) warmth = warm.length >= cool.length ? 0.35 : -0.35;

  let saturation = 1;
  if (mono.length) saturation = 0.28;
  else if (vivid.length) saturation = 1.35;
  else if (dark.length) saturation = 0.85;

  let contrast = 1;
  if (dark.length) contrast = 1.16;
  else if (vivid.length) contrast = 1.08;

  let brightness = 1;
  if (dark.length) brightness = 0.86;

  let edgeGain = 1;
  if (soft.length) edgeGain = 0.7; // живые объекты — мягче контуры
  else if (sharp.length) edgeGain = 1.45; // архитектура/техника — жёстче линии

  const grade: Grade = {
    warmth: clamp(warmth, -1, 1),
    saturation: clamp(saturation, 0.25, 1.6),
    contrast: clamp(contrast, 0.85, 1.35),
    brightness: clamp(brightness, 0.75, 1.15),
    edgeGain: clamp(edgeGain, 0.5, 1.6),
  };

  const tags: string[] = [];
  if (grade.warmth > 0.15) tags.push('тёплая гамма');
  else if (grade.warmth < -0.15) tags.push('холодная гамма');
  if (grade.saturation > 1.1) tags.push('насыщенные цвета');
  else if (grade.saturation < 0.9) tags.push(mono.length ? 'почти ч/б' : 'приглушённые цвета');
  if (grade.contrast > 1.1) tags.push('высокий контраст');
  if (grade.brightness < 0.95) tags.push('тёмная сцена');
  if (grade.edgeGain < 0.9) tags.push('мягкие контуры');
  else if (grade.edgeGain > 1.1) tags.push('жёсткие линии');
  if (tags.length === 0) tags.push('нейтральная подача');

  const summaryRu = tags.join(' · ');

  return { captionEn, grade, tags, summaryRu, matched: Array.from(new Set(matched)) };
}

/** Применить инструкцию глаза к пикселям (Float32Array, RGB, 0..1). */
export function applyGradeToPixels(rgb: Float32Array, g: Grade): Float32Array {
  const out = new Float32Array(rgb.length);
  const w = clamp(g.warmth, -1, 1);
  const rGain = 1 + 0.16 * w;
  const bGain = 1 - 0.16 * w;
  const sat = clamp(g.saturation, 0.25, 1.6);
  const con = clamp(g.contrast, 0.85, 1.35);
  const bri = clamp(g.brightness, 0.75, 1.15);
  for (let i = 0; i < rgb.length; i += 3) {
    let r = rgb[i] * rGain;
    let gg = rgb[i + 1];
    let b = rgb[i + 2] * bGain;
    const gray = 0.2126 * r + 0.7152 * gg + 0.0722 * b;
    r = gray + (r - gray) * sat;
    gg = gray + (gg - gray) * sat;
    b = gray + (b - gray) * sat;
    r = (r - 0.5) * con + 0.5;
    gg = (gg - 0.5) * con + 0.5;
    b = (b - 0.5) * con + 0.5;
    r *= bri;
    gg *= bri;
    b *= bri;
    out[i] = clamp(r, 0, 1);
    out[i + 1] = clamp(gg, 0, 1);
    out[i + 2] = clamp(b, 0, 1);
  }
  return out;
}
