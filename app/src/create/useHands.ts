/** Connects the camera to the space for as long as the user wants it. */
import { type RefObject, useCallback, useEffect, useRef, useState } from "react";
import { borrowCamera } from "../camera";
import type { HandFeel, Landmark, Pointer } from "./gestures";

export type HandStatus = "off" | "starting" | "on";

export function useHands(
  video: RefObject<HTMLVideoElement | null>,
  drawing: RefObject<HTMLCanvasElement | null>,
  onHands: (pointers: Pointer[], hands: Landmark[][], drawing: typeof import("./hands") | null) => void,
  feel: RefObject<HandFeel>,
  color: RefObject<string>,
) {
  const [status, setStatus] = useState<HandStatus>("off");
  const [problem, setProblem] = useState("");
  /** Goes up on every start and stop, so a slow start can tell it is no longer wanted. */
  const session = useRef(0);
  const cleanUp = useRef<(() => void)[]>([]);
  const receive = useRef(onHands);
  receive.current = onHands;

  const stop = useCallback((why = "") => {
    session.current++;
    cleanUp.current.splice(0).forEach((run) => run());
    receive.current([], [], null);
    setStatus("off");
    setProblem(why);
  }, []);

  const start = useCallback(async () => {
    stop();
    const mine = session.current;
    const wanted = () => mine === session.current;
    setStatus("starting");
    try {
      const { stream, release } = await borrowCamera("Following your hands", (why) => wanted() && stop(why));
      if (!wanted()) return release();
      cleanUp.current.push(release);
      const tools = await import("./hands");
      const { watchHands, drawHands } = tools;
      if (!wanted() || !video.current) return;
      const unwatch = await watchHands(
        video.current,
        stream,
        ({ pointers, hands }) => {
          if (!wanted()) return;
          if (drawing.current) drawHands(drawing.current, hands, color.current);
          receive.current(pointers, hands, tools);
        },
        wanted,
        () => feel.current,
      );
      if (!wanted()) return unwatch();
      // Stop reading the picture before the camera is given back.
      cleanUp.current.unshift(unwatch);
      setStatus("on");
    } catch (error) {
      if (wanted()) stop(`Hand control didn't start: ${(error as Error).message}`);
    }
  }, [stop, video, drawing, feel, color]);

  // Leaving the page or hiding the window gives the camera back.
  useEffect(() => {
    const hidden = () => document.hidden && stop();
    document.addEventListener("visibilitychange", hidden);
    return () => {
      document.removeEventListener("visibilitychange", hidden);
      stop();
    };
  }, [stop]);

  return { status, problem, start, stop };
}
