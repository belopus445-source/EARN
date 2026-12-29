import { useCallback, useEffect, useRef, useState } from 'react';
import '@fontsource/unbounded/600.css';
import '@fontsource/unbounded/800.css';
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import './styles.css';

import {
  DEFAULT_ARTIST_SETTINGS,
  type ArtistSettings,
} from './lib/artist';
import type { ArtistWorkerIn, ArtistWorkerOut } from './lib/artistWorker';
import { VisionEye, formatBytes, type VisionState } from './lib/vision';
import { NEUTRAL_GRADE, parseCaptionToDirective, type Directive } from './lib/directives';
import {
  addToGallery,
  clearGallery,
  loadGallery,
  removeFromGallery,
  makeGalleryItem,
  type GalleryItem,
} from './lib/gallery';
import CompareSlider from './components/CompareSlider';
import LossChart from './components/LossChart';
import { SliderRow, Segmented, SectionTitle } from './components/controls';
import {
  NewbornChatter,
  DEFAULT_CHATTER_SETTINGS,
  type ChatterSettings,
  type CorpusInfo,
} from './lib/chatter';

type Mode = 'solo' | 'vision';
type Status = 'idle' | 'training' | 'done' | 'error';

interface SourceImage {
  /** URL для <img> (object URL или путь к примеру) */
  url: string;
  /** canvas с самим изображением (натуральный размер ≤1024px) — «исходник для художника» */
  canvas: HTMLCanvasElement;
  width: number;
  height: number;
  name: string;
}

const SAMPLES = [
  { src: './samples/cat.jpg', label: 'Кот у окна' },
  { src: './samples/sunset.jpg', label: 'Закат в море' },
  { src: './samples/stilllife.jpg', label: 'Тихая жизнь' },
];
const REPO_URL = 'https://github.com/belopus445-source/EARN';
const RELEASES_URL = 'https://github.com/belopus445-source/EARN/releases';
const ACTIONS_URL = 'https://github.com/belopus445-source/EARN/actions';

interface ChatMessage {
  id: string;
  role: 'user' | 'bot';
  text: string;
  t: number;
}

type DatasetStatus = 'idle' | 'loading' | 'ready' | 'error';
interface DatasetState {
  status: DatasetStatus;
  progress: number;
  info?: CorpusInfo;
  error?: string;
}

function imageToCanvas(img: HTMLImageElement): HTMLCanvasElement {
  const scale = Math.min(1, 1024 / Math.max(img.naturalWidth, img.naturalHeight, 1));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(16, Math.round(img.naturalWidth * scale));
  canvas.height = Math.max(16, Math.round(img.naturalHeight * scale));
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = '#f7f4ec';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas;
}

interface BeforeInstallPromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

export default function App() {
  const [source, setSource] = useState<SourceImage | null>(null);
  const [status, setStatus] = useState<Status>('idle');
  const [mode, setMode] = useState<Mode>(() => (localStorage.getItem('neuroartist.mode') as Mode) || 'solo');
  const [settings, setSettings] = useState<ArtistSettings>(() => {
    try {
      const raw = localStorage.getItem('neuroartist.settings');
      return raw ? { ...DEFAULT_ARTIST_SETTINGS, ...JSON.parse(raw) } : DEFAULT_ARTIST_SETTINGS;
    } catch {
      return DEFAULT_ARTIST_SETTINGS;
    }
  });
  const [progress, setProgress] = useState<{ step: number; steps: number; loss: number } | null>(null);
  const [hasResult, setHasResult] = useState(false);
  const [chartReset, setChartReset] = useState(0);
  const [toast, setToast] = useState<string | null>(null);
  const [gallery, setGallery] = useState<GalleryItem[]>(() => loadGallery());
  const [directive, setDirective] = useState<Directive | null>(null);
  const [caption, setCaption] = useState<string | null>(null);
  const [captioning, setCaptioning] = useState(false);
  const [visionState, setVisionState] = useState<VisionState>({ status: 'idle' });
  const [dragOver, setDragOver] = useState(false);
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [mirror, setMirror] = useState(() => localStorage.getItem('neuroartist.mirror') || 'https://huggingface.co');

  // ===== Болтунишка =====
  const [datasetState, setDatasetState] = useState<DatasetState>({ status: 'idle', progress: 0 });
  const [chatterSettings, setChatterSettings] = useState<ChatterSettings>(() => {
    try {
      const raw = localStorage.getItem('neuroartist.chatter');
      return raw ? { ...DEFAULT_CHATTER_SETTINGS, ...JSON.parse(raw) } : DEFAULT_CHATTER_SETTINGS;
    } catch {
      return DEFAULT_CHATTER_SETTINGS;
    }
  });
  const [chatterTraining, setChatterTraining] = useState(false);
  const [chatterProgress, setChatterProgress] = useState<{ step: number; steps: number; loss: number } | null>(null);
  const [chatterChartReset, setChatterChartReset] = useState(0);
  const [chatterTrained, setChatterTrained] = useState(false);
  const [chatterParams, setChatterParams] = useState<number>(0);
  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    try {
      const raw = localStorage.getItem('neuroartist.chat');
      return raw ? (JSON.parse(raw) as ChatMessage[]) : [];
    } catch {
      return [];
    }
  });
  const [chatInput, setChatInput] = useState('');
  const [replyBusy, setReplyBusy] = useState(false);

  const artistWorkerRef = useRef<Worker | null>(null);
  const chatterRef = useRef<NewbornChatter | null>(null);
  const chatterStopRef = useRef(false);
  const datasetLoadedRef = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const resultCanvasRef = useRef<HTMLCanvasElement>(null);
  const finalCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const stopRef = useRef(false);
  const sessionRef = useRef(0);
  const sourceRef = useRef<SourceImage | null>(null);
  const visionEyeRef = useRef<VisionEye | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  sourceRef.current = source;

  // ---------- тост ----------
  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast(null), 4600);
    return () => window.clearTimeout(id);
  }, [toast]);

  // ---------- PWA install ----------
  useEffect(() => {
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as BeforeInstallPromptEvent);
    };
    const onInstalled = () => {
      setInstallPrompt(null);
      setToast('Приложение установлено. Ищите «НейроХудожник» на рабочем столе.');
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onBeforeInstall);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, []);

  // ---------- persistence ----------
  useEffect(() => {
    localStorage.setItem('neuroartist.mode', mode);
  }, [mode]);
  useEffect(() => {
    try {
      localStorage.setItem('neuroartist.settings', JSON.stringify(settings));
    } catch {
      /* private mode */
    }
  }, [settings]);
  useEffect(() => {
    try {
      localStorage.setItem('neuroartist.chatter', JSON.stringify(chatterSettings));
    } catch {
      /* private mode */
    }
  }, [chatterSettings]);
  useEffect(() => {
    try {
      localStorage.setItem('neuroartist.chat', JSON.stringify(messages.slice(-50)));
    } catch {
      /* private mode */
    }
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages]);

  const getVisionEye = useCallback((): VisionEye => {
    if (!visionEyeRef.current) {
      visionEyeRef.current = new VisionEye(localStorage.getItem('neuroartist.mirror') || 'https://huggingface.co');
    }
    visionEyeRef.current.subscribe((vs) => {
      setVisionState(vs);
      if (vs.status === 'captioning') setCaptioning(true);
      else setCaptioning(false);
    });
    return visionEyeRef.current;
  }, []);

  const getChatter = useCallback((): NewbornChatter => {
    if (!chatterRef.current) chatterRef.current = new NewbornChatter();
    return chatterRef.current;
  }, []);

  // ===== Автоматическое скачивание датасета =====
  const loadDataset = useCallback(async () => {
    if (datasetLoadedRef.current) return;
    datasetLoadedRef.current = true;
    setDatasetState({ status: 'loading', progress: 0 });
    try {
      const response = await fetch('./datasets/classics.txt');
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const total = Number(response.headers.get('content-length') ?? 0);
      const reader = response.body?.getReader();
      const parts: Uint8Array[] = [];
      let received = 0;
      if (reader) {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          parts.push(value);
          received += value.length;
          setDatasetState((s) =>
            s.status === 'loading' ? { ...s, progress: total > 0 ? received / total : 0 } : s,
          );
        }
      } else {
        parts.push(new Uint8Array(await response.arrayBuffer()));
      }
      const bytes = new Uint8Array(received);
      let offset = 0;
      for (const part of parts) {
        bytes.set(part, offset);
        offset += part.length;
      }
      const text = new TextDecoder('utf-8').decode(bytes);
      const info = getChatter().loadCorpus(text);
      setChatterParams(getChatter().paramsCount());
      setDatasetState({ status: 'ready', progress: 1, info });
    } catch (err) {
      datasetLoadedRef.current = false; // разрешаем повтор
      setDatasetState({ status: 'error', progress: 0, error: String((err as Error)?.message ?? err) });
    }
  }, [getChatter]);

  useEffect(() => {
    loadDataset();
  }, [loadDataset]);

  // ===== Обучение Болтунишки =====
  const startChatterTraining = useCallback(async () => {
    const chatter = getChatter();
    if (!chatter.isReady() && datasetState.status !== 'ready') {
      setToast('Датасет ещё скачивается…');
      return;
    }
    chatterStopRef.current = false;
    setChatterTraining(true);
    setChatterTrained(chatter.isReady());
    setChatterProgress({ step: 0, steps: chatterSettings.steps, loss: NaN });
    setChatterChartReset((c) => c + 1);
    try {
      const result = await chatter.train(chatterSettings, {
        shouldStop: () => chatterStopRef.current,
        onProgress: (p) => setChatterProgress(p),
      });
      setChatterTrained(true);
      setChatterTraining(false);
      setToast(
        result.stoppedEarly
          ? 'Болтунишка остановилась, но уже кое-чему научилась — попробуйте поболтать.'
          : 'Болтунишка обучена! Она говорит характером русской классики.',
      );
    } catch (err) {
      console.error(err);
      setChatterTraining(false);
      setToast(`Болтунишка споткнулась: ${(err as Error)?.message ?? err}`);
    }
  }, [chatterSettings, datasetState.status, getChatter]);

  const stopChatterTraining = useCallback(() => {
    chatterStopRef.current = true;
  }, []);

  // ===== Переписка =====
  const pushMessage = useCallback((role: ChatMessage['role'], text: string) => {
    setMessages((prev) => [
      ...prev,
      { id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`, role, text, t: Date.now() },
    ]);
  }, []);

  const sendMessage = useCallback(async () => {
    const text = chatInput.trim();
    if (!text || replyBusy) return;
    setChatInput('');
    pushMessage('user', text);
    if (!chatterTrained) {
      pushMessage('bot', 'Я ещё совсем новорождённая… Нажмите «Обучить Болтунишку» ниже — и я научусь отвечать.');
      return;
    }
    setReplyBusy(true);
    try {
      await new Promise((r) => setTimeout(r, 250)); // лёгкая «пауза на вдох»
      const reply = getChatter().generate(`— ${text.toLowerCase()}\n`, {
        temperature: chatterSettings.temperature,
        maxReply: chatterSettings.maxReply,
        seqLen: chatterSettings.seqLen,
      });
      pushMessage('bot', reply);
    } catch (err) {
      pushMessage('bot', `Ой, у меня занемело: ${(err as Error)?.message ?? err}`);
    } finally {
      setReplyBusy(false);
    }
  }, [chatInput, replyBusy, chatterTrained, chatterSettings, getChatter, pushMessage]);

  // ---------- запуск обучения (в Web Worker'е — без лагов) ----------
  const disposeArtist = useCallback(() => {
    try {
      artistWorkerRef.current?.postMessage({ type: 'stop' } satisfies ArtistWorkerIn);
    } catch {
      /* воркер уже мёртв */
    }
    artistWorkerRef.current?.terminate();
    artistWorkerRef.current = null;
  }, []);

  const drawPreviewBitmap = useCallback((bitmap: ImageBitmap) => {
    const dest = resultCanvasRef.current;
    const ctx = dest?.getContext('2d');
    if (dest && ctx) {
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(bitmap, 0, 0, dest.width, dest.height);
    }
    bitmap.close();
  }, []);

  const bitmapToHtmlCanvas = useCallback((bitmap: ImageBitmap): HTMLCanvasElement => {
    const cv = document.createElement('canvas');
    cv.width = bitmap.width;
    cv.height = bitmap.height;
    cv.getContext('2d')!.drawImage(bitmap, 0, 0);
    return cv;
  }, []);

  const runPipeline = useCallback(
    async (src: SourceImage, m: Mode, dir: Directive | null) => {
      disposeArtist();
      stopRef.current = false;
      const session = ++sessionRef.current;
      const grade = m === 'vision' && dir ? dir.grade : NEUTRAL_GRADE;
      setStatus('training');
      setHasResult(false);
      setProgress({ step: 0, steps: settings.steps, loss: NaN });
      setChartReset((c) => c + 1);

      let bitmap: ImageBitmap;
      try {
        bitmap = await createImageBitmap(src.canvas);
      } catch (err) {
        console.error(err);
        setStatus('error');
        setToast('Не удалось подготовить изображение для художника.');
        return;
      }
      if (sessionRef.current !== session) {
        bitmap.close();
        return;
      }

      const worker = new Worker(new URL('./lib/artistWorker.ts', import.meta.url), { type: 'module' });
      artistWorkerRef.current = worker;

      worker.onmessage = (event: MessageEvent<ArtistWorkerOut>) => {
        const msg = event.data;
        if (msg.id !== session) {
          if ('bitmap' in msg && msg.bitmap) msg.bitmap.close();
          return;
        }
        switch (msg.type) {
          case 'progress':
            setProgress({ step: msg.step, steps: msg.steps, loss: msg.loss });
            return;
          case 'preview':
            drawPreviewBitmap(msg.bitmap);
            setHasResult(true);
            return;
          case 'done': {
            finalCanvasRef.current = bitmapToHtmlCanvas(msg.bitmap);
            drawPreviewBitmap(msg.bitmap);
            setHasResult(true);
            setStatus('done');
            if (msg.stoppedEarly) {
              setToast('Обучение остановлено. Можно скачать то, что успело прорисоваться.');
            }
            worker.terminate();
            if (artistWorkerRef.current === worker) artistWorkerRef.current = null;
            return;
          }
          case 'error':
            console.error(msg.message);
            setStatus('error');
            setToast(`Художник споткнулся: ${msg.message}`);
            worker.terminate();
            if (artistWorkerRef.current === worker) artistWorkerRef.current = null;
            return;
        }
      };
      worker.onerror = (event) => {
        setStatus('error');
        setToast(`Художник споткнулся: ${event.message || 'ошибка воркера'}`);
        worker.terminate();
        if (artistWorkerRef.current === worker) artistWorkerRef.current = null;
      };
      worker.postMessage(
        { type: 'start', id: session, bitmap, settings, grade } satisfies ArtistWorkerIn,
        [bitmap],
      );
    },
    [disposeArtist, drawPreviewBitmap, bitmapToHtmlCanvas, settings],
  );

  const describeAndDraw = useCallback(
    async (src: SourceImage) => {
      sessionRef.current += 1; // отменяем идущее обучение
      stopRef.current = true;
      disposeArtist();
      setStatus('training');
      setHasResult(false);
      setProgress(null);
      setCaption(null);
      setDirective(null);

      const eye = getVisionEye();
      const blob = await new Promise<Blob | null>((resolve) =>
        src.canvas.toBlob((b) => resolve(b), 'image/jpeg', 0.9),
      );
      if (!blob) {
        setToast('Не удалось прочитать изображение для глаза.');
        setStatus('error');
        return;
      }
      const text = await eye.caption(blob);
      if (sourceRef.current !== src || stopRef.current) return; // картинку сменили или нажали «Стоп»

      if (text.startsWith('Ошибка:')) {
        setVisionState({ status: 'error', message: text.replace(/^Ошибка:\s*/, '') });
        setToast('Глаз не справился — художник рисует сам по себе.');
        runPipeline(src, 'vision', null);
        return;
      }
      setCaption(text);
      const dir = parseCaptionToDirective(text);
      setDirective(dir);
      setToast(`Глаз передаёт художнику: «${text}»`);
      runPipeline(src, 'vision', dir);
    },
    [disposeArtist, getVisionEye, runPipeline],
  );

  const handleImageReady = useCallback(
    (src: SourceImage) => {
      setSource(src);
      setCaption(null);
      setDirective(null);
      if (mode === 'vision') describeAndDraw(src);
      else runPipeline(src, 'solo', null);
    },
    [mode, describeAndDraw, runPipeline],
  );

  // ---------- вход изображения ----------
  const loadFromImageElement = useCallback(
    (img: HTMLImageElement, name: string) => {
      const canvas = imageToCanvas(img);
      handleImageReady({ url: img.src, canvas, width: canvas.width, height: canvas.height, name });
    },
    [handleImageReady],
  );

  const loadFile = useCallback(
    (file: File) => {
      if (!file.type.startsWith('image/')) {
        setToast('Это не изображение. Нужен JPEG, PNG или WebP.');
        return;
      }
      if (file.size > 16 * 1024 * 1024) {
        setToast('Файл больше 16 МБ — выберите изображение поменьше.');
        return;
      }
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => loadFromImageElement(img, file.name);
      img.onerror = () => {
        URL.revokeObjectURL(url);
        setToast('Не удалось открыть изображение.');
      };
      img.src = url;
    },
    [loadFromImageElement],
  );

  const loadSample = useCallback(
    (sampleSrc: string, label: string) => {
      const img = new Image();
      img.onload = () => {
        const canvas = imageToCanvas(img);
        handleImageReady({ url: sampleSrc, canvas, width: canvas.width, height: canvas.height, name: label });
      };
      img.onerror = () => setToast('Пример не загрузился.');
      img.src = sampleSrc;
    },
    [handleImageReady],
  );

  // paste & drop
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const files = Array.from(e.clipboardData?.files ?? []);
      const imageFile = files.find((f) => f.type.startsWith('image/'));
      if (imageFile) {
        e.preventDefault();
        loadFile(imageFile);
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [loadFile]);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      const file = Array.from(e.dataTransfer.files).find((f) => f.type.startsWith('image/'));
      if (file) loadFile(file);
    },
    [loadFile],
  );

  // ---------- действия ----------
  const handleTeach = useCallback(() => {
    if (!sourceRef.current) return;
    if (mode === 'vision') describeAndDraw(sourceRef.current);
    else runPipeline(sourceRef.current, 'solo', null);
  }, [mode, describeAndDraw, runPipeline]);

  const handleStop = useCallback(() => {
    stopRef.current = true;
    try {
      artistWorkerRef.current?.postMessage({ type: 'stop' } satisfies ArtistWorkerIn);
    } catch {
      /* воркер уже мёртв */
    }
  }, []);

  const handleModeChange = useCallback(
    (next: Mode) => {
      setMode(next);
      const src = sourceRef.current;
      if (!src) return;
      if (next === 'vision') describeAndDraw(src);
      else {
        sessionRef.current += 1;
        stopRef.current = true;
        setCaption(null);
        setDirective(null);
        runPipeline(src, 'solo', null);
      }
    },
    [describeAndDraw, runPipeline],
  );

  const handleDownload = useCallback(() => {
    const canvas = finalCanvasRef.current ?? resultCanvasRef.current;
    if (!canvas || !hasResult) {
      setToast('Сначала дайте художнику нарисовать.');
      return;
    }
    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'neuroartist.png';
      a.click();
      URL.revokeObjectURL(url);
    }, 'image/png');
  }, [hasResult]);

  const handleSaveToGallery = useCallback(() => {
    const canvas = finalCanvasRef.current ?? resultCanvasRef.current;
    if (!canvas || !hasResult) {
      setToast('Сначала дайте художнику нарисовать.');
      return;
    }
    setGallery(addToGallery(makeGalleryItem(canvas, directive?.summaryRu)));
    setToast('Сохранено в галерею на этом устройстве.');
  }, [hasResult, directive]);

  const handleInstall = useCallback(async () => {
    if (!installPrompt) return;
    await installPrompt.prompt();
    const choice = await installPrompt.userChoice;
    if (choice.outcome === 'accepted') setInstallPrompt(null);
  }, [installPrompt]);

  const saveMirror = useCallback(() => {
    const trimmed = mirror.trim() || 'https://huggingface.co';
    setMirror(trimmed);
    localStorage.setItem('neuroartist.mirror', trimmed);
    visionEyeRef.current?.setMirror(trimmed);
    setShowSettings(false);
    setToast(`Зеркало Hub: ${trimmed}`);
  }, [mirror]);

  const clearModelCache = useCallback(async () => {
    try {
      const keys = await caches.keys();
      const removed = await Promise.all(
        keys.filter((k) => /transformers|huggingface|ort|workbox/i.test(k)).map((k) => caches.delete(k)),
      );
      setToast(`Кэш очищен (${removed.filter(Boolean).length} хранилищ). Модель скачается заново.`);
    } catch {
      setToast('Не удалось очистить кэш в этом браузере.');
    }
  }, []);

  const updateSetting = useCallback(<K extends keyof ArtistSettings>(key: K, value: ArtistSettings[K]) => {
    setSettings((s) => ({ ...s, [key]: value }));
  }, []);

  const training = status === 'training';
  const visionProgressPct = visionState.status === 'downloading' ? Math.min(100, (visionState.progress.aggregateRatio || 0) * 100) : null;

  return (
    <div
      className="app"
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragOver(false);
      }}
      onDrop={onDrop}
    >
      {/* ===== Верхняя панель ===== */}
      <header className="topbar">
        <div className="shell topbar__inner">
          <a className="brand" href="#top" aria-label="НейроХудожник — наверх">
            <span className="brand__mark" aria-hidden="true">
              <svg viewBox="0 0 48 48" width="34" height="34" fill="none">
                <path d="M24 3c8 6 13 12 13 21" stroke="url(#g1)" strokeWidth="3.6" strokeLinecap="round" />
                <path d="M24 45c-8-6-13-12-13-21" stroke="url(#g1)" strokeWidth="3.6" strokeLinecap="round" />
                <path d="M8 18c9 3 15 8 18 15" stroke="url(#g2)" strokeWidth="3.2" strokeLinecap="round" opacity=".85" />
                <path d="M40 18c-9 3-15 8-18 15" stroke="url(#g2)" strokeWidth="3.2" strokeLinecap="round" opacity=".85" />
                <circle cx="24" cy="24" r="7.4" fill="url(#g1)" />
                <circle cx="24" cy="24" r="3" fill="#0a0812" />
                <defs>
                  <linearGradient id="g1" x1="8" y1="6" x2="40" y2="42">
                    <stop stopColor="#a78bfa" /><stop offset="1" stopColor="#22d3ee" />
                  </linearGradient>
                  <linearGradient id="g2" x1="6" y1="18" x2="42" y2="34">
                    <stop stopColor="#f472b6" /><stop offset="1" stopColor="#a78bfa" />
                  </linearGradient>
                </defs>
              </svg>
            </span>
            <span className="brand__text">
              <strong>НейроХудожник</strong>
              <small>новорождённая нейросеть рисует</small>
            </span>
          </a>
          <nav className="topbar__actions" aria-label="Действия">
            <a className="btn btn--ghost btn--sm topbar__link" href="#chat">Болтунишка</a>
            <a className="btn btn--ghost btn--sm topbar__link" href="#how">Как это работает</a>
            {installPrompt && (
              <button className="btn btn--primary btn--sm" onClick={handleInstall}>
                <DownloadIcon /> Установить
              </button>
            )}
            <a className="btn btn--ghost btn--sm" href={RELEASES_URL} target="_blank" rel="noreferrer" title="APK собирается в GitHub Actions">
              <ApkIcon /> APK
            </a>
            <button className="icon-btn" onClick={() => setShowSettings(true)} aria-label="Настройки приложения">
              <GearIcon />
            </button>
          </nav>
        </div>
      </header>

      <main id="top" className="shell">
        {/* ===== Hero ===== */}
        <section className="hero">
          <h1 className="hero__title">
            Вставь картинку — <span className="grad-text">нейросеть с нуля</span> научится её срисовывать
          </h1>
          <p className="hero__sub">
            Маленькая сеть рождается с пустыми весами и запоминает каждый пиксель у тебя на глазах.
            Переключи тумблер — и «глаз» (Vision Transformer) опишет изображение и передаст описание художнику.
            Всё локально: без сервера и регистрации.
          </p>
          <div className="badges" aria-hidden="true">
            <span className="badge">100% локально</span>
            <span className="badge">WebGL · TensorFlow.js</span>
            <span className="badge">ViT + GPT-2 в браузере</span>
            <span className="badge">PWA · Android APK</span>
          </div>
        </section>

        {/* ===== Рабочий стол ===== */}
        <section className="workspace" aria-label="Студия нейросети">
          {/* Левая колонка — сцена */}
          <div className={`card stage-card ${dragOver ? 'is-dragover' : ''}`}>
            <div className="stage-card__head">
              <SectionTitle
                right={
                  <span className={`status-pill status-pill--${status}`}>
                    {status === 'idle' && 'ожидание'}
                    {status === 'training' && (captioning ? 'глаз смотрит…' : 'обучается…')}
                    {status === 'done' && 'готово'}
                    {status === 'error' && 'ошибка'}
                  </span>
                }
              >
                Холст
              </SectionTitle>
              <div className="stage-card__tools">
                <button className="btn btn--ghost btn--sm" onClick={() => fileInputRef.current?.click()}>
                  <UploadIcon /> Вставить изображение
                </button>
                {training ? (
                  <button className="btn btn--danger btn--sm" onClick={handleStop}>
                    <StopIcon /> Остановить
                  </button>
                ) : (
                  <button className="btn btn--primary btn--sm" onClick={handleTeach} disabled={!source}>
                    <SparkIcon /> {source ? 'Научить художника' : 'Сначала картинка'}
                  </button>
                )}
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  hidden
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) loadFile(file);
                    e.target.value = '';
                  }}
                />
              </div>
            </div>

            <div className="stage">
              {source ? (
                <div className="stage__canvas-wrap">
                  <CompareSlider
                    sourceUrl={source.url}
                    width={source.width}
                    height={source.height}
                    resultRef={resultCanvasRef}
                    hasResult={hasResult}
                    training={training}
                    live={training}
                  />
                  {progress && training && (
                    <div className="stage__hud" aria-live="polite">
                      <div className="hud-chip">
                        <span className="hud-chip__label">шаг</span>
                        <span className="hud-chip__value">{progress.step}/{progress.steps}</span>
                      </div>
                      <div className="hud-chip">
                        <span className="hud-chip__label">loss</span>
                        <span className="hud-chip__value">{Number.isFinite(progress.loss) ? progress.loss.toFixed(5) : '…'}</span>
                      </div>
                    </div>
                  )}
                  <LossChart loss={progress?.step ? progress.loss : null} resetKey={chartReset} />
                </div>
              ) : (
                <button className="stage__empty" onClick={() => fileInputRef.current?.click()}>
                  <span className="stage__empty-icon" aria-hidden="true">
                    <ImageIcon />
                  </span>
                  <strong>Вставьте своё изображение</strong>
                  <span>клик по этой области, перетаскивание файла или Ctrl/⌘+V из буфера</span>
                  <span className="stage__empty-note">JPEG · PNG · WebP — до 16 МБ</span>
                </button>
              )}
            </div>

            <div className="stage__footer">
              <div className="samples" aria-label="Готовые примеры">
                <span className="samples__label">или пример:</span>
                {SAMPLES.map((s) => (
                  <button key={s.src} className="sample-chip" onClick={() => loadSample(s.src, s.label)}>
                    <img src={s.src} alt={s.label} loading="lazy" />
                    <span>{s.label}</span>
                  </button>
                ))}
              </div>
              <div className="stage__footer-actions">
                <button className="btn btn--ghost btn--sm" onClick={handleSaveToGallery} disabled={!hasResult}>
                  <GalleryIcon /> В галерею
                </button>
                <button className="btn btn--primary btn--sm" onClick={handleDownload} disabled={!hasResult}>
                  <DownloadIcon /> Скачать PNG{settings.supersample ? ' · 2×' : ''}
                </button>
              </div>
            </div>

            {dragOver && <div className="drop-veil"><span>Отпустите, чтобы отдать картинку художнику</span></div>}
          </div>

          {/* Правая колонка — панель управления */}
          <aside className="panel" aria-label="Пульт нейросети">
            {/* ===== ТУМБЛЕР РЕЖИМОВ ===== */}
            <div className="card mode-card">
              <SectionTitle>Тумблер режима</SectionTitle>
              <div className="eye-toggle-wrap">
                <span className={`eye-toggle__side ${mode === 'solo' ? 'is-on' : ''}`}>Малыш один</span>
                <button
                  className={`eye-toggle ${mode === 'vision' ? 'is-on' : ''}`}
                  role="switch"
                  aria-checked={mode === 'vision'}
                  aria-label="Включить нейросеть-глаз, которая опишет изображение художнику"
                  onClick={() => handleModeChange(mode === 'vision' ? 'solo' : 'vision')}
                >
                  <span className="eye-toggle__track">
                    <span className="eye-toggle__knob">
                      {mode === 'vision' ? <EyeOpenIcon /> : <SoloIcon />}
                    </span>
                  </span>
                </button>
                <span className={`eye-toggle__side ${mode === 'vision' ? 'is-on' : ''}`}>Глаз + Художник</span>
              </div>
              <p className="mode-card__caption">
                {mode === 'solo'
                  ? 'Новорождённая сеть запоминает пиксели без подсказок: чистый градиентный спуск по MSE.'
                  : 'Сначала скачивается визуальная нейросеть (ViT+GPT-2), она описывает картинку, и это описание уходит художнику как инструкция — гамма, насыщенность, контуры.'}
              </p>

              {/* Карточка «глаза» — видна только во втором режиме */}
              {mode === 'vision' && (
                <div className="vision-card" aria-live="polite">
                  <div className="vision-card__head">
                    <EyeBadge />
                    <div className="vision-card__titles">
                      <strong>Xenova/vit-gpt2-image-captioning</strong>
                      <span>{visionState.status === 'ready' ? `готова · ${visionState.backend === 'webgpu' ? 'WebGPU' : 'WASM'}` : 'fp32 · ~350 МБ · один раз'}</span>
                    </div>
                    {visionState.status === 'ready' && <span className="ready-dot" title="Модель загружена" />}
                  </div>

                  {visionState.status === 'downloading' && (
                    <div className="progress" role="progressbar" aria-valuenow={Math.round(visionProgressPct ?? 0)} aria-valuemin={0} aria-valuemax={100}>
                      <div className="progress__meta">
                        <span>{visionState.progress.message}</span>
                        {visionProgressPct !== null && <span>{visionProgressPct.toFixed(0)}%</span>}
                      </div>
                      <div className="progress__track">
                        <div className="progress__bar" style={{ width: `${visionProgressPct ?? 0}%` }} />
                      </div>
                      {visionState.progress.totalBytes > 0 && (
                        <div className="progress__bytes">{formatBytes(visionState.progress.loadedBytes)} / {formatBytes(visionState.progress.totalBytes)}</div>
                      )}
                    </div>
                  )}
                  {visionState.status === 'captioning' && (
                    <div className="caption-bubble is-thinking">
                      <span className="typing-dots"><i /><i /><i /></span> Глаз всматривается в картинку…
                    </div>
                  )}
                  {visionState.status === 'error' && (
                    <div className="vision-error">
                      Не удалось скачать/запустить глаз: {visionState.message}
                      <button className="btn btn--ghost btn--sm" onClick={() => sourceRef.current && describeAndDraw(sourceRef.current)}>
                        Повторить
                      </button>
                    </div>
                  )}
                  {caption && (
                    <div className="caption-bubble">
                      <span className="caption-bubble__eye"><EyeOpenIcon /> Глаз видит</span>
                      <blockquote>«{caption}»</blockquote>
                    </div>
                  )}
                  {directive && (
                    <div className="directive">
                      <span className="directive__title"><ArrowDownIcon /> передано художнику</span>
                      <div className="directive__chips">
                        {directive.tags.map((tag) => (
                          <span key={tag} className="chip">{tag}</span>
                        ))}
                      </div>
                      <p className="directive__note">Эти инструкции стали входом нейросети-художника (кондиционирование) и грейдингом эталона.</p>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* ===== НАСТРОЙКА НЕЙРОСЕТИ ===== */}
            <div className="card settings-card">
              <SectionTitle
                right={
                  <button className="link-btn" onClick={() => setSettings(DEFAULT_ARTIST_SETTINGS)}>
                    Сбросить
                  </button>
                }
              >
                Настройка нейросети
              </SectionTitle>
              <Segmented<number>
                label="Размер мыслящего холста"
                value={settings.size}
                options={[
                  { value: 96, label: '96px' },
                  { value: 128, label: '128px' },
                  { value: 160, label: '160px' },
                  { value: 192, label: '192px' },
                ]}
                onChange={(v) => updateSetting('size', v)}
                disabled={training}
              />
              <SliderRow
                label="Время обучения"
                value={settings.steps}
                min={200}
                max={3000}
                step={100}
                format={(v) => `${v} шагов`}
                onChange={(v) => updateSetting('steps', v)}
                disabled={training}
              />
              <SliderRow
                label="Скорость обучения"
                value={settings.lr}
                min={0.001}
                max={0.01}
                step={0.001}
                format={(v) => v.toFixed(3)}
                onChange={(v) => updateSetting('lr', v)}
                disabled={training}
              />
              <SliderRow
                label="Ширина скрытых слоёв"
                value={settings.width}
                min={24}
                max={128}
                step={8}
                format={(v) => `${v} нейронов`}
                onChange={(v) => updateSetting('width', v)}
                disabled={training}
              />
              <SliderRow
                label="Глубина сети"
                value={settings.depth}
                min={2}
                max={4}
                step={1}
                format={(v) => `${v} слоя sin`}
                onChange={(v) => updateSetting('depth', v)}
                disabled={training}
              />
              <SliderRow
                label="Спектральные октавы"
                hint="Позиционная кодировка координат: чем больше, тем тоньше штрихи"
                value={settings.bins}
                min={3}
                max={8}
                step={1}
                format={(v) => `${v} октав`}
                onChange={(v) => updateSetting('bins', v)}
                disabled={training}
              />
              <SliderRow
                label="Сила контуров"
                hint="Вес Sobel-градиентов в функции потерь"
                value={settings.edge}
                min={0}
                max={3}
                step={0.1}
                format={(v) => v.toFixed(1)}
                onChange={(v) => updateSetting('edge', v)}
                disabled={training}
              />
              <label className="switch-row">
                <span>
                  <strong>Финал в 2× качестве</strong>
                  <small>INR — непрерывная функция: сеть дорисует рендер в 4 раза больше пикселей бесплатно</small>
                </span>
                <input type="checkbox" checked={settings.supersample} onChange={(e) => updateSetting('supersample', e.target.checked)} disabled={training} />
              </label>
              <p className="settings-note">Изменения размера/архитектуры применятся при следующем обучении.</p>
            </div>
          </aside>
        </section>

        {/* ===== Болтунишка ===== */}
        <section className="chat" id="chat" aria-label="Болтунишка — новорождённая болтливая сеть">
          <div className="gallery__head chat__head">
            <h2>Болтунишка</h2>
            <span className="chat__badge">новорождённая GRU · обучается у вас в браузере</span>
          </div>
          <div className="chat__grid">
            {/* Переписка */}
            <div className="card chat-card">
              <div className="chat__messages" aria-live="polite">
                {messages.length === 0 ? (
                  <div className="chat__empty">
                    <span className="chat__empty-glyph" aria-hidden="true">Б</span>
                    <p className="chat__empty-title">Привет. Я — Болтунишка.</p>
                    <p>Меня с нуля обучают прямо на вашем телефоне на русской классике. Сначала нажмите «Обучить Болтунишку», потом спрашивайте о чём угодно — отвечу характером классики (с ошибками: я ведь новорождённая).</p>
                  </div>
                ) : (
                  messages.map((m) => (
                    <div key={m.id} className={`msg msg--${m.role}`}>
                      {m.role === 'bot' && <span className="msg__avatar" aria-hidden="true">Б</span>}
                      <div className="msg__bubble">{m.text}</div>
                    </div>
                  ))
                )}
                {replyBusy && (
                  <div className="msg msg--bot">
                    <span className="msg__avatar" aria-hidden="true">Б</span>
                    <div className="msg__bubble msg__bubble--busy">
                      <span className="typing-dots"><i /><i /><i /></span>
                    </div>
                  </div>
                )}
                <div ref={messagesEndRef} />
              </div>
              <form
                className="chat__composer"
                onSubmit={(e) => {
                  e.preventDefault();
                  void sendMessage();
                }}
              >
                <input
                  className="chat__input"
                  type="text"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  placeholder={chatterTrained ? 'Спросите Болтунишку…' : 'Сначала обучите сеть →'}
                  disabled={!chatterTrained || chatterTraining || replyBusy}
                  maxLength={300}
                  aria-label="Сообщение Болтунишке"
                />
                <button
                  className="btn btn--primary"
                  type="submit"
                  disabled={!chatterTrained || chatterTraining || replyBusy || chatInput.trim().length === 0}
                >
                  <SendIcon /> Отправить
                </button>
                {messages.length > 0 && (
                  <button type="button" className="icon-btn" onClick={() => setMessages([])} aria-label="Очистить переписку" title="Очистить переписку">
                    <TrashIcon />
                  </button>
                )}
              </form>
            </div>

            {/* Пульт обучения */}
            <div className="card teach-card">
              <SectionTitle
                right={
                  <span className={`status-pill status-pill--${chatterTraining ? 'training' : chatterTrained ? 'done' : 'idle'}`}>
                    {chatterTraining ? 'обучается…' : chatterTrained ? 'готова отвечать' : 'не обучена'}
                  </span>
                }
              >
                Пульт Болтунишки
              </SectionTitle>

              {/* Датасет — скачивается автоматически */}
              <div className="dataset">
                <div className="dataset__head">
                  <span className="dataset__title"><DatasetIcon /> Датасет: русская классика</span>
                  {datasetState.status === 'ready' && <span className="ready-dot" title="Датасет скачан" />}
                </div>
                {datasetState.status === 'loading' && (
                  <div className="progress" role="progressbar" aria-valuenow={Math.round(datasetState.progress * 100)} aria-valuemin={0} aria-valuemax={100}>
                    <div className="progress__track">
                      <div className="progress__bar" style={{ width: `${datasetState.progress * 100}%` }} />
                    </div>
                    <div className="progress__bytes">Скачиваю датасет… {Math.round(datasetState.progress * 100)}%</div>
                  </div>
                )}
                {datasetState.status === 'error' && (
                  <div className="vision-error">
                    Датасет не скачался: {datasetState.error}
                    <button className="btn btn--ghost btn--sm" onClick={() => { datasetLoadedRef.current = false; void loadDataset(); }}>
                      Повторить
                    </button>
                  </div>
                )}
                {datasetState.status === 'ready' && datasetState.info && (
                  <div className="dataset__stats">
                    <span>{datasetState.info.chars.toLocaleString('ru-RU')} символов</span>
                    <span>{datasetState.info.lines.toLocaleString('ru-RU')} строк</span>
                    <span>{datasetState.info.vocab} уникальных символов</span>
                    <span>~{(datasetState.info.bytes / 1024 / 1024).toFixed(1)} МБ</span>
                  </div>
                )}
                <p className="dataset__source">
                  «Двенадцать стульев» (Ильф и Петров, 1928) и «Война и мир» (Толстой, 1865–1869) · общественное
                  достояние · скачивается автоматически и остаётся в приложении офлайн
                </p>
              </div>

              <SliderRow
                label="Температура ответов"
                hint="0.2 — как в книге · 0.9 — живо · 1.4 — хаос"
                value={chatterSettings.temperature}
                min={0.2}
                max={1.4}
                step={0.05}
                format={(v) => v.toFixed(2)}
                onChange={(v) => setChatterSettings((s) => ({ ...s, temperature: v }))}
              />
              <SliderRow
                label="Максимальная длина ответа"
                value={chatterSettings.maxReply}
                min={40}
                max={400}
                step={20}
                format={(v) => `${v} символов`}
                onChange={(v) => setChatterSettings((s) => ({ ...s, maxReply: v }))}
              />
              <SliderRow
                label="Время обучения"
                value={chatterSettings.steps}
                min={300}
                max={3000}
                step={100}
                format={(v) => `${v} шагов`}
                onChange={(v) => setChatterSettings((s) => ({ ...s, steps: v }))}
                disabled={chatterTraining}
              />

              <div className="actions-row">
                {chatterTraining ? (
                  <button className="btn btn--danger" onClick={stopChatterTraining}>
                    <StopIcon /> Остановить обучение
                  </button>
                ) : (
                  <button className="btn btn--primary" onClick={startChatterTraining} disabled={datasetState.status !== 'ready'}>
                    <SparkIcon /> {chatterTrained ? 'Переобучить Болтунишку' : 'Обучить Болтунишку'}
                  </button>
                )}
              </div>
              {chatterProgress && (
                <div className="chatter-progress" aria-live="polite">
                  <div className="hud-chip">
                    <span className="hud-chip__label">шаг</span>
                    <span className="hud-chip__value">{chatterProgress.step}/{chatterProgress.steps}</span>
                  </div>
                  <div className="hud-chip">
                    <span className="hud-chip__label">loss</span>
                    <span className="hud-chip__value">{Number.isFinite(chatterProgress.loss) ? chatterProgress.loss.toFixed(4) : '…'}</span>
                  </div>
                  <div className="hud-chip">
                    <span className="hud-chip__label">параметров</span>
                    <span className="hud-chip__value">{chatterParams > 0 ? `${Math.round(chatterParams / 1000)}k` : '…'}</span>
                  </div>
                </div>
              )}
              <LossChart loss={chatterProgress && chatterProgress.step ? chatterProgress.loss : null} resetKey={chatterChartReset} />
              <p className="settings-note">
                Сеть: embedding → GRU({chatterSettings.units}) → softmax по символам. Обучается с нуля на вашем
                устройстве; чем дольше — тем внятнее ответы (и тем сильнее она «запоминает» классику).
              </p>
            </div>
          </div>
        </section>

        {/* ===== Галерея ===== */}
        <section className="gallery" aria-label="Галерея работ">
          <div className="gallery__head">
            <h2>Галерея нейросети</h2>
            {gallery.length > 0 && (
              <button className="link-btn" onClick={() => setGallery(clearGallery())}>Очистить галерею</button>
            )}
          </div>
          {gallery.length === 0 ? (
            <p className="gallery__empty">Пока пусто. Научите художника — и сохраняйте лучшие перерисовки сюда. Работы хранятся только на этом устройстве.</p>
          ) : (
            <div className="gallery__grid">
              {gallery.map((item) => (
                <figure key={item.id} className="gallery-item">
                  <img src={item.thumb} alt={item.title} loading="lazy" />
                  <figcaption>
                    <span>{item.title}</span>
                    {item.directive && <small>{item.directive}</small>}
                    <div className="gallery-item__actions">
                      <a className="icon-btn" href={item.image} download={`neuroartist-${item.id}.jpg`} aria-label="Скачать работу"><DownloadIcon /></a>
                      <button className="icon-btn" onClick={() => setGallery(removeFromGallery(item.id))} aria-label="Удалить работу"><TrashIcon /></button>
                    </div>
                  </figcaption>
                </figure>
              ))}
            </div>
          )}
        </section>

        {/* ===== Как это работает ===== */}
        <section className="how" id="how" aria-label="Как это работает">
          <h2>Как это устроено</h2>
          <div className="how__grid">
            <article className="how-card">
              <span className="how-card__num">01</span>
              <h3>Новорождённая кисть</h3>
              <p>
                «Художник» — это имплицитная нейросеть (координаты → цвет) с sin-активациями и позиционной
                кодировкой. Она создаётся с нуля под вашу картинку и обучается Adam'ом: сначала серый туман,
                потом очертания, потом — сама картина. Вся математика — в вашем браузере на WebGL (TensorFlow.js).
              </p>
            </article>
            <article className="how-card">
              <span className="how-card__num">02</span>
              <h3>Глаз художника</h3>
              <p>
                Во втором режиме скачивается визуальная нейросеть Xenova/vit-gpt2-image-captioning
                (~350 МБ, fp32, с Hugging Face Hub, один раз). Она своими словами описывает изображение:
                «a cat sitting on a windowsill».
              </p>
            </article>
            <article className="how-card">
              <span className="how-card__num">03</span>
              <h3>Описание → картина</h3>
              <p>
                Описание разбирается на директивы: тёплая/холодная гамма, насыщенность, контраст, сила контуров.
                Директивы подаются художнику как кондиция на вход и как грейдинг эталона — сеть буквально
                получает задание «нарисуй это так».
              </p>
            </article>
          </div>
          <p className="how__note">
            Приватность: изображение не покидает устройство. Скачиваются только веса модели.
            Исходники и CI для сборки APK:{' '}
            <a href={REPO_URL} target="_blank" rel="noreferrer">github.com/belopus445-source/EARN</a>.
          </p>
        </section>
      </main>

      {/* ===== Футер ===== */}
      <footer className="site-footer">
        <div className="shell site-footer__inner">
          <div>
            <strong>НейроХудожник</strong>
            <small>Имплицитная нейросеть (TensorFlow.js) + визуальный трансформер (transformers.js). Открытый код.</small>
          </div>
          <nav aria-label="Ссылки">
            <a href={REPO_URL} target="_blank" rel="noreferrer">GitHub</a>
            <a href={ACTIONS_URL} target="_blank" rel="noreferrer">Сборка APK (Actions)</a>
            <a href={RELEASES_URL} target="_blank" rel="noreferrer">Releases</a>
          </nav>
        </div>
      </footer>

      {/* ===== Настройки приложения ===== */}
      {showSettings && (
        <div className="overlay" role="dialog" aria-modal="true" aria-label="Настройки приложения" onClick={() => setShowSettings(false)}>
          <div className="drawer" onClick={(e) => e.stopPropagation()}>
            <div className="drawer__head">
              <h3>Настройки приложения</h3>
              <button className="icon-btn" onClick={() => setShowSettings(false)} aria-label="Закрыть"><CloseIcon /></button>
            </div>
            <div className="drawer__body">
              <label className="field">
                <span className="field__label">Зеркало Hugging Face Hub</span>
                <input
                  className="field__input"
                  type="url"
                  value={mirror}
                  onChange={(e) => setMirror(e.target.value)}
                  placeholder="https://huggingface.co"
                  spellCheck={false}
                  autoComplete="off"
                />
                <small>Для пользователей с медленным/блокированным Hub: попробуйте <code>https://hf-mirror.com</code>. Применяется к новым загрузкам моделей.</small>
              </label>
              <div className="drawer__row">
                <button className="btn btn--primary" onClick={saveMirror}>Сохранить</button>
                <button className="btn btn--ghost" onClick={clearModelCache}>Очистить кэш моделей</button>
              </div>
              <div className="drawer__about">
                <h4>Что скачивается</h4>
                <p><b>Глаз</b> — Xenova/vit-gpt2-image-captioning (fp32, ~350 МБ) с Hugging Face Hub в Cache API браузера. Рантайм ONNX Runtime отдаётся из сборки (/ort/). <b>Художник</b> ничего не скачивает: создаётся и обучается локально.</p>
                <h4>APK</h4>
                <p>Android-приложение собирается GitHub Actions из этого репозитория: ветка → сборка PWA → Capacitor → Gradle → <code>app-debug.apk</code> в артефактах; тег <code>v*</code> → GitHub Release с APK.</p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ===== Тост ===== */}
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  );
}

/* ===== Иконки ===== */
const iconProps = { width: 17, height: 17, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' } as const;
const UploadIcon = () => (<svg {...iconProps}><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5" /><path d="M4 15v3.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V15" /></svg>);
const DownloadIcon = () => (<svg {...iconProps}><path d="M12 4v12m0 0l-4.5-4.5M12 16l4.5-4.5" /><path d="M4 19.5h16" /></svg>);
const StopIcon = () => (<svg {...iconProps}><rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" stroke="none" /></svg>);
const SparkIcon = () => (<svg {...iconProps}><path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9L12 3z" /><path d="M19 14l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8.8-2z" /></svg>);
const GalleryIcon = () => (<svg {...iconProps}><rect x="3.5" y="5" width="17" height="14" rx="2" /><circle cx="9" cy="10.5" r="1.6" /><path d="M4.5 16.5l5-5 4.5 4.5 3-3 2.5 2.5" /></svg>);
const GearIcon = () => (<svg {...iconProps}><circle cx="12" cy="12" r="3.2" /><path d="M19 12a7 7 0 0 0-.15-1.4l2-1.5-2-3.4-2.3 1a7 7 0 0 0-2.4-1.4L13.7 2.7h-3.4l-.45 2.6a7 7 0 0 0-2.4 1.4l-2.3-1-2 3.4 2 1.5A7 7 0 0 0 5 12c0 .48.05.94.15 1.4l-2 1.5 2 3.4 2.3-1a7 7 0 0 0 2.4 1.4l.45 2.6h3.4l.45-2.6a7 7 0 0 0 2.4-1.4l2.3 1 2-3.4-2-1.5c.1-.46.15-.92.15-1.4z" /></svg>);
const ImageIcon = () => (<svg {...iconProps} width={46} height={46}><rect x="3" y="5" width="18" height="14" rx="2.5" /><circle cx="9" cy="10.5" r="1.6" /><path d="M4.5 16.5l5-5 4.5 4.5 3-3 2.5 2.5" /></svg>);
const ApkIcon = () => (<svg {...iconProps}><path d="M7 8l-3.2 3.2a1 1 0 0 0 0 1.4L7 15.9" /><path d="M17 8l3.2 3.2a1 1 0 0 1 0 1.4L17 15.9" /><path d="M9 18h6" /><path d="M10.5 9.5h.01M13.5 9.5h.01" /><path d="M8.5 6.5l1.2 1.7a5.4 5.4 0 0 1 4.6 0l1.2-1.7" /></svg>);
const TrashIcon = () => (<svg {...iconProps}><path d="M4 7h16" /><path d="M9.5 7V5.5A1.5 1.5 0 0 1 11 4h2a1.5 1.5 0 0 1 1.5 1.5V7" /><path d="M6.5 7l1 12a1.8 1.8 0 0 0 1.8 1.6h5.4a1.8 1.8 0 0 0 1.8-1.6l1-12" /></svg>);
const EyeOpenIcon = () => (<svg {...iconProps} width={15} height={15}><path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6S2 12 2 12z" /><circle cx="12" cy="12" r="2.6" /></svg>);
const SoloIcon = () => (<svg {...iconProps} width={15} height={15}><circle cx="12" cy="12" r="7.5" /><circle cx="12" cy="12" r="3" /></svg>);
const CloseIcon = () => (<svg {...iconProps}><path d="M6 6l12 12M18 6L6 18" /></svg>);
const ArrowDownIcon = () => (<svg {...iconProps} width={13} height={13}><path d="M12 4v14m0 0l-4-4m4 4l4-4" /></svg>);
const SendIcon = () => (<svg {...iconProps}><path d="M21 3L10.5 13.5" /><path d="M21 3l-7 18-3.5-8.5L2 9l19-6z" /></svg>);
const DatasetIcon = () => (<svg {...iconProps} width={15} height={15}><ellipse cx="12" cy="5.6" rx="7.4" ry="2.7" /><path d="M4.6 5.6v12.8c0 1.5 3.3 2.7 7.4 2.7s7.4-1.2 7.4-2.7V5.6" /><path d="M4.6 12c0 1.5 3.3 2.7 7.4 2.7s7.4-1.2 7.4-2.7" /></svg>);
const EyeBadge = () => (
  <span className="eye-badge" aria-hidden="true">
    <svg viewBox="0 0 48 48" width="44" height="44" fill="none">
      <circle cx="24" cy="24" r="21" fill="rgba(139,92,246,.16)" stroke="rgba(167,139,250,.5)" strokeWidth="2" />
      <path d="M10 24s5.4-8.5 14-8.5S38 24 38 24s-5.4 8.5-14 8.5S10 24 10 24z" stroke="#c4b5fd" strokeWidth="2.2" strokeLinejoin="round" />
      <circle cx="24" cy="24" r="4.6" fill="#22d3ee" />
      <circle cx="24" cy="24" r="1.8" fill="#0a0812" />
    </svg>
  </span>
);
