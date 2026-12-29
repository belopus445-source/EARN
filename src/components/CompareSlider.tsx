import { useCallback, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent, type RefObject } from 'react';

interface CompareSliderProps {
  /** URL исходного изображения */
  sourceUrl: string | null;
  width: number;
  height: number;
  /** canvas, в который художник рендерит результат */
  resultRef: RefObject<HTMLCanvasElement>;
  /** показано ли готовое изображение (есть хотя бы один preview) */
  hasResult: boolean;
  training: boolean;
  /** живой режим: время обучения — показываем только рисунок, без разделителя */
  live?: boolean;
}

/** «До / После» с перетаскиваемым разделителем; во время обучения — живое превью рисунка */
export default function CompareSlider({ sourceUrl, width, height, resultRef, hasResult, training, live = false }: CompareSliderProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState(0.5);
  const [dragging, setDragging] = useState(false);
  const [touched, setTouched] = useState(false);

  const updateFromClientX = useCallback((clientX: number) => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const next = (clientX - rect.left) / rect.width;
    setPos(Math.min(0.985, Math.max(0.015, next)));
    setTouched(true);
  }, []);

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    setDragging(true);
    updateFromClientX(event.clientX);
  };
  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    updateFromClientX(event.clientX);
  };
  const onPointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.currentTarget.releasePointerCapture(event.pointerId);
    setDragging(false);
  };

  const aspect = width > 0 && height > 0 ? width / height : 4 / 3;
  const style: CSSProperties = { aspectRatio: `${aspect}` };

  return (
    <div
      ref={containerRef}
      className={`compare ${dragging ? 'is-dragging' : ''} ${live ? 'is-live' : ''}`}
      style={style}
      onPointerDown={live ? undefined : onPointerDown}
      onPointerMove={live ? undefined : onPointerMove}
      onPointerUp={live ? undefined : onPointerUp}
      onPointerCancel={live ? undefined : onPointerUp}
      role="slider"
      aria-label="Сравнение исходного изображения и рисунка нейросети"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(pos * 100)}
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft') setPos((p) => Math.max(0.015, p - 0.05));
        if (e.key === 'ArrowRight') setPos((p) => Math.min(0.985, p + 0.05));
      }}
    >
      {/* Слой «после» — canvas художника (низ) */}
      <canvas ref={resultRef} className="compare__result" width={width} height={height} />

      {/* Слой «до» — исходник, подрезан справа (скрыт в живом режиме) */}
      {sourceUrl && !live && (
        <img
          src={sourceUrl}
          alt="Исходное изображение"
          className="compare__source"
          style={{ clipPath: `inset(0 ${(1 - pos) * 100}% 0 0)` }}
          draggable={false}
        />
      )}

      {/* Разделитель — только после обучения */}
      {!live && (
        <div className="compare__divider" style={{ left: `${pos * 100}%` }}>
          <div className="compare__handle" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 6l-5 6 5 6" />
              <path d="M15 6l5 6-5 6" />
            </svg>
          </div>
        </div>
      )}

      {live && (
        <span className="compare__live" aria-hidden="true">
          <span className="live-dot" /> LIVE
        </span>
      )}

      {!live && <span className="compare__tag compare__tag--before">До</span>}
      {!live && <span className="compare__tag compare__tag--after">Нейросеть</span>}

      {!hasResult && (
        <div className="compare__placeholder">
          <div className={`neuron ${training ? 'neuron--learning' : ''}`} aria-hidden="true">
            <svg viewBox="0 0 64 64" width="84" height="84">
              <g stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" fill="none">
                <circle cx="32" cy="32" r="9.5" fill="rgba(139,92,246,.25)" />
                <path d="M32 22.5V9M32 55V41.5M22.5 32H9M55 32H41.5" />
                <path d="M24.8 24.8L14 14M49.2 49.2L39.2 39.2M39.2 24.8L49.2 14.8M14.8 49.2L24.8 39.2" />
              </g>
              <circle cx="32" cy="9" r="3.4" fill="currentColor" />
              <circle cx="32" cy="55" r="3.4" fill="currentColor" />
              <circle cx="9" cy="32" r="3.4" fill="currentColor" />
              <circle cx="55" cy="32" r="3.4" fill="currentColor" />
              <circle cx="32" cy="32" r="4.2" fill="currentColor" />
            </svg>
          </div>
          <p>{training ? 'Малыш учится…' : 'Изображение готово к обучению'}</p>
          <span>{training ? 'Сеть с нуля запоминает каждый пиксель' : 'Нажмите «Научить художника»'}</span>
        </div>
      )}

      {!touched && hasResult && !live && <div className="compare__hint">Тяните разделитель</div>}
    </div>
  );
}
