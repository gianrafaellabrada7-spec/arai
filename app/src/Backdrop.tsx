/** What is drawn behind everything in a window. */
import { useEffect, useRef } from "react";
import { useLook } from "./look";

export function wantsMotion(on: boolean): boolean {
  return on && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

const STARS = 170;
const FRAME_MS = 40;

/** The same sky every time. Each star has a place, a size, a depth and its own rhythm. */
const SKY = Array.from({ length: STARS }, (_, i) => {
  const part = (step: number) => (((i + 1) * step) % 1 + 1) % 1;
  return { x: part(0.7548776662), y: part(0.5698402910), size: 0.5 + 1.3 * part(0.3819660113) ** 3, depth: 0.3 + 0.7 * part(0.2360679775), beat: part(0.1458980338) };
});

function Stars({ color, motion }: { color: string; motion: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current!;
    const context = element.getContext("2d");
    if (!context) return;
    const draw = (t: number) => {
      const { width, height } = element;
      const scale = window.devicePixelRatio;
      context.clearRect(0, 0, width, height);
      context.fillStyle = color;
      for (const { x, y, size, depth, beat } of SKY) {
        context.globalAlpha = depth * (0.55 + 0.45 * Math.sin(t * (0.4 + beat) + beat * 40));
        context.beginPath();
        context.arc(((x + t * 0.0012 * depth) % 1) * width, y * height, size * scale, 0, Math.PI * 2);
        context.fill();
      }
    };
    const fit = () => {
      element.width = Math.round(element.clientWidth * window.devicePixelRatio);
      element.height = Math.round(element.clientHeight * window.devicePixelRatio);
      draw(performance.now() / 1000);
    };
    const resizing = new ResizeObserver(fit);
    resizing.observe(element);
    let frame = 0;
    let last = 0;
    const step = (now: number) => {
      if (now - last >= FRAME_MS) {
        last = now;
        draw(now / 1000);
      }
      frame = requestAnimationFrame(step);
    };
    if (motion) frame = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(frame);
      resizing.disconnect();
    };
  }, [color, motion]);
  return <canvas ref={canvas} />;
}

export function Backdrop() {
  const { look, palette, picture } = useLook();
  if (look.backdrop === "plain" || (look.backdrop === "picture" && !picture)) return null;
  return (
    <div className={`backdrop behind-${look.backdrop}`} aria-hidden="true">
      {look.backdrop === "stars" && <Stars color={palette.vars["--text"]!} motion={wantsMotion(look.motion)} />}
      {look.backdrop === "picture" && (
        <>
          <div
            className="photo"
            style={{ backgroundImage: `url(${picture})`, filter: look.picture_blur ? `blur(${look.picture_blur}px)` : undefined, inset: -2 * look.picture_blur }}
          />
          <div className="veil" style={{ opacity: look.picture_dim }} />
        </>
      )}
    </div>
  );
}
