/** Everything the windows ask of the desktop shell, with plain-browser stand-ins for development. */
import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { open } from "@tauri-apps/plugin-dialog";
import { openUrl } from "@tauri-apps/plugin-opener";

export interface CoreAddress {
  port: number;
  token: string;
}

const query = new URLSearchParams(window.location.search);

export function windowName(): string {
  return isTauri() ? getCurrentWindow().label : (query.get("view") ?? "dashboard");
}

export async function coreAddress(): Promise<CoreAddress> {
  if (isTauri()) return invoke<CoreAddress>("core_connection");
  return { port: Number(query.get("port")), token: query.get("token") ?? "" };
}

export function showDashboard(): void {
  if (isTauri()) void invoke("show_window", { label: "dashboard" });
}

export function showCompact(): void {
  if (isTauri()) void invoke("show_window", { label: "compact" });
}

export function hideCompact(): void {
  if (isTauri()) void invoke("hide_compact");
}

export function hideDashboard(): void {
  if (isTauri()) void invoke("hide_dashboard");
}

export function needAttention(): void {
  if (isTauri()) void invoke("need_attention");
}

export async function leaveOutOfPictures(on: boolean): Promise<void> {
  if (isTauri()) await invoke("leave_out_of_pictures", { on });
}

export function openLink(url: string): void {
  if (!/^https?:\/\//i.test(url)) return;
  if (isTauri()) void openUrl(url);
  else window.open(url, "_blank", "noopener");
}

export async function chooseFolder(): Promise<string | null> {
  if (isTauri()) return open({ directory: true, title: "Choose a folder ARAI may read and open files from" });
  return window.prompt("Folder path");
}

export async function choosePicture(): Promise<string | null> {
  const extensions = ["jpg", "jpeg", "png", "webp", "bmp", "gif", "tif", "tiff"];
  if (isTauri()) return open({ title: "Choose a background picture", filters: [{ name: "Pictures", extensions }] });
  return window.prompt("Picture path");
}

type ShellEvent = "stop-everything" | "talk-down" | "talk-up" | "dashboard-hidden";

export function onShellEvent(name: ShellEvent, run: () => void): () => void {
  if (!isTauri()) return () => {};
  const stop = listen(name, run);
  return () => void stop.then((unlisten) => unlisten());
}
