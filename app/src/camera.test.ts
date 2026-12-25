import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { borrowCamera, runCamera } from "./camera";
import type { CoreConnection } from "./core";

/** ARAI Core and a camera that only pretend. */
function setUp(allowed = true) {
  const listeners = new Map<string, (data: any) => void>();
  const reported: string[][] = [];
  const core = {
    on: (event: string, run: (data: any) => void) => {
      listeners.set(event, run);
      return () => listeners.delete(event);
    },
    call: async (method: string, params: any = {}) => {
      if (method === "camera.ask" && !allowed) throw new Error("The camera is off.");
      if (method === "camera.changed") reported.push(params.uses);
    },
  } as unknown as CoreConnection;
  const track = { stop: vi.fn(), onended: null as (() => void) | null };
  const stream = { getTracks: () => [track], getVideoTracks: () => [track] };
  const getUserMedia = vi.fn(async () => stream);
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } });
  const stop = runCamera(core, () => "");
  return { emit: (event: string) => listeners.get(event)!({}), reported, track, getUserMedia, stop };
}

let stop = () => {};
beforeEach(() => void (stop = () => {}));
afterEach(() => {
  stop();
  vi.unstubAllGlobals();
});

test("the camera opens once, is shared, and closes with the last use", async () => {
  const made = setUp();
  stop = made.stop;
  const [first, second] = await Promise.all([borrowCamera("One", () => {}), borrowCamera("Two", () => {})]);
  expect(made.getUserMedia).toHaveBeenCalledTimes(1);
  expect(first.stream).toBe(second.stream);
  first.release();
  expect(made.track.stop).not.toHaveBeenCalled();
  second.release();
  expect(made.track.stop).toHaveBeenCalled();
  expect(made.reported.at(-1)).toEqual([]);
});

test("turning the camera off ends every use", async () => {
  const made = setUp();
  stop = made.stop;
  const ended = vi.fn();
  await borrowCamera("One", ended);
  made.emit("camera.off");
  expect(ended).toHaveBeenCalledWith("");
  expect(made.track.stop).toHaveBeenCalled();
  expect(made.reported.at(-1)).toEqual([]);
});

test("a camera that was still starting when it was turned off never opens", async () => {
  const made = setUp();
  stop = made.stop;
  const starting = borrowCamera("One", () => {});
  const failed = expect(starting).rejects.toThrow("turned off");
  made.emit("camera.off");
  await failed;
  expect(made.reported.flat()).toEqual([]);
});

test("nothing opens while the camera is off in Settings", async () => {
  const made = setUp(false);
  stop = made.stop;
  await expect(borrowCamera("One", () => {})).rejects.toThrow("off");
  expect(made.getUserMedia).not.toHaveBeenCalled();
});

test("unplugging the camera says why", async () => {
  const made = setUp();
  stop = made.stop;
  const ended = vi.fn();
  await borrowCamera("One", ended);
  made.track.onended!();
  expect(ended).toHaveBeenCalledWith("The camera was disconnected.");
});
