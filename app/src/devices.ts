import { useEffect, useState } from "react";

/** The microphones or cameras on this PC. Windows only names them after one has been used. */
export function useDevices(kind: MediaDeviceKind, inUse: boolean): MediaDeviceInfo[] {
  const [found, setFound] = useState<MediaDeviceInfo[]>([]);
  useEffect(() => {
    const devices = navigator.mediaDevices;
    if (!devices) return;
    const look = () =>
      void devices
        .enumerateDevices()
        .then((all) =>
          setFound(all.filter((d) => d.kind === kind && d.deviceId && d.deviceId !== "communications" && d.label)),
        );
    look();
    devices.addEventListener("devicechange", look);
    return () => devices.removeEventListener("devicechange", look);
  }, [kind, inUse]);
  return found;
}
