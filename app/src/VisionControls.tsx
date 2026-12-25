import { useEffect, useRef, useState } from "react";
import { type BorrowedCamera, borrowCamera } from "./camera";
import { useDevices } from "./devices";
import type { Settings } from "./types";
import { useAssistant } from "./useAssistant";

/** Says whether the camera is really open and why, and closes it. */
export function CameraStatus() {
  const { core, attempt, camera, overview } = useAssistant();
  if (camera.open) {
    return (
      <span className="mic open">
        On: {camera.uses.join(", ").toLowerCase()}
        <button onClick={() => void attempt(core.call("camera.off"))}>Turn off</button>
      </span>
    );
  }
  return <span>{overview?.settings.camera_enabled ? "Off until needed" : "Off"}</span>;
}

/** Shows the user what the camera sees, on this PC only. */
function CameraPreview() {
  const { attempt } = useAssistant();
  const [borrowed, setBorrowed] = useState<BorrowedCamera | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    if (video.current) video.current.srcObject = borrowed?.stream ?? null;
    return () => borrowed?.release();
  }, [borrowed]);

  const start = () => attempt(borrowCamera("Showing you the picture", () => setBorrowed(null)).then(setBorrowed));
  return (
    <>
      <div className="row">
        <button onClick={() => (borrowed ? setBorrowed(null) : void start())}>
          {borrowed ? "Close the camera" : "Show what the camera sees"}
        </button>
      </div>
      {borrowed && <video ref={video} className="preview" autoPlay muted playsInline aria-label="Camera preview" />}
    </>
  );
}

export function VisionSettings({ settings, save }: { settings: Settings; save: (changes: Partial<Settings>) => void }) {
  const { camera } = useAssistant();
  const cameras = useDevices("videoinput", camera.open);
  return (
    <>
      <h3>Camera and screen</h3>
      <label className="choice">
        <input
          type="checkbox"
          checked={settings.camera_enabled}
          onChange={(e) => save({ camera_enabled: e.target.checked })}
        />
        <span>
          <strong>Use the camera</strong>
          ARAI only opens it when you ask for something that needs it, and shows here and in the sidebar while it is on.
        </span>
      </label>
      {settings.camera_enabled && (
        <>
          {cameras.length > 1 && (
            <label className="field">
              <span>Camera</span>
              <select value={settings.camera_id} onChange={(e) => save({ camera_id: e.target.value })}>
                <option value="">Windows default</option>
                {cameras.map((device) => (
                  <option key={device.deviceId} value={device.deviceId}>
                    {device.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <CameraPreview />
        </>
      )}
      <p className="lead">
        Photos and screenshots go to Claude so it can answer, unless you use the local model. ARAI asks before the first
        one and doesn't keep them.
      </p>
    </>
  );
}
