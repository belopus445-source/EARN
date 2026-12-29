import { useEffect, useRef } from 'react';

interface LossChartProps {
  loss: number | null;
  resetKey: number;
}

/** Живой график функции потерь (лог-шкала) — выглядит как монитор обучения сети. */
export default function LossChart({ loss, resetKey }: LossChartProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const historyRef = useRef<number[]>([]);

  useEffect(() => {
    historyRef.current = [];
    const canvas = canvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      ctx?.clearRect(0, 0, canvas.width, canvas.height);
    }
  }, [resetKey]);

  useEffect(() => {
    if (loss == null || !Number.isFinite(loss)) return;
    const history = historyRef.current;
    history.push(Math.max(loss, 1e-6));
    if (history.length > 240) history.shift();

    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cssW = canvas.clientWidth;
    const cssH = canvas.clientHeight;
    if (canvas.width !== Math.round(cssW * dpr)) {
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    // Лог-шкала по Y
    const logVals = history.map((v) => Math.log10(v));
    let minL = Math.min(...logVals);
    let maxL = Math.max(...logVals);
    if (maxL - minL < 0.35) {
      const mid = (maxL + minL) / 2;
      maxL = mid + 0.2;
      minL = mid - 0.2;
    }
    const padX = 6;
    const padY = 8;
    const w = cssW - padX * 2;
    const h = cssH - padY * 2;

    // Сетка
    ctx.strokeStyle = 'rgba(160, 170, 220, 0.14)';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 3; i++) {
      const y = padY + (h * i) / 3;
      ctx.beginPath();
      ctx.moveTo(padX, y);
      ctx.lineTo(padX + w, y);
      ctx.stroke();
    }

    const px = (i: number) => padX + (history.length === 1 ? w : (i / (history.length - 1)) * w);
    const py = (lv: number) => padY + (1 - (lv - minL) / (maxL - minL)) * h;

    // Область под кривой
    const grad = ctx.createLinearGradient(0, padY, 0, padY + h);
    grad.addColorStop(0, 'rgba(139, 92, 246, 0.4)');
    grad.addColorStop(1, 'rgba(34, 211, 238, 0.02)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(px(0), padY + h);
    history.forEach((_, i) => ctx.lineTo(px(i), py(logVals[i])));
    ctx.lineTo(px(history.length - 1), padY + h);
    ctx.closePath();
    ctx.fill();

    // Линия
    ctx.strokeStyle = '#22d3ee';
    ctx.lineWidth = 1.8;
    ctx.shadowColor = 'rgba(34, 211, 238, 0.55)';
    ctx.shadowBlur = 6;
    ctx.beginPath();
    history.forEach((_, i) => {
      const x = px(i);
      const y = py(logVals[i]);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.shadowBlur = 0;

    // Точка в конце
    const lastX = px(history.length - 1);
    const lastY = py(logVals[history.length - 1]);
    ctx.fillStyle = '#a5f3fc';
    ctx.beginPath();
    ctx.arc(lastX, lastY, 2.4, 0, Math.PI * 2);
    ctx.fill();
  }, [loss]);

  return (
    <div className="loss-chart" role="img" aria-label="График функции потерь нейросети">
      <div className="loss-chart__label">
        <span className="loss-chart__dot" /> loss(нейросеть)
      </div>
      <canvas ref={canvasRef} />
    </div>
  );
}
