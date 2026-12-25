export type AssistantState = "idle" | "listening" | "processing" | "replying" | "executing" | "error";
export type BrainName = "claude_plan" | "claude_api" | "local";

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  text: string;
  status?: "complete" | "stopped" | "failed";
  brain?: BrainName | null;
  created_at?: string;
}

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

export interface Approval {
  id: string;
  level: "changes" | "risky";
  title: string;
  detail: string;
  reason: string;
  always_label: string | null;
}

export interface Memory {
  id: number;
  text: string;
  updated_at: string;
}

export interface Activity {
  id: number;
  created_at: string;
  level: string;
  title: string;
  detail: string;
  decision: string;
  outcome: string;
  note: string;
}

export interface Grant {
  key: string;
  label: string;
}

export interface Appearance {
  accent: string;
  second: string;
  background: string;
  backdrop: "plain" | "glow" | "grid" | "stars" | "picture";
  /** Names the saved picture. Empty means none was chosen. */
  picture: string;
  picture_dim: number;
  picture_blur: number;
  see_through: number;
  visual: "array" | "dots" | "wave";
  visual_size: number;
  corners: "square" | "soft" | "round";
  sidebar: "left" | "right";
  chat_width: "normal" | "wide";
  font: "standard" | "technical" | "code" | "book";
  text_size: number;
  motion: boolean;
  /** Colors below may be empty, to follow the theme. */
  hand_color: string;
  hand_color_2: string;
  hand_marker: "ring" | "dot" | "cross" | "hand";
  hand_size: number;
  space_backdrop: "app" | "plain" | "fade" | "stars";
  space_background: string;
  space_floor: "grid" | "dots" | "solid" | "none";
  space_floor_color: string;
}

export interface Settings {
  brain: BrainName;
  claude_model: string;
  spoken_model: string;
  local_model: string;
  ollama_url: string;
  fall_back_to_local: boolean;
  api_monthly_cap_usd: number;
  user_name: string;
  voice_enabled: boolean;
  wake_word: boolean;
  keep_talking: boolean;
  voice_interrupt: boolean;
  voice_language: "tl" | "en";
  voice_name: string;
  voice_speed: number;
  microphone_id: string;
  camera_enabled: boolean;
  camera_id: string;
  hand_grip: "easy" | "normal" | "firm";
  hand_steadiness: "steady" | "balanced" | "quick";
  hand_reach: "small" | "normal" | "wide";
  snap_cm: 0 | 1 | 5 | 10;
  appearance: Appearance;
  saved_looks: Record<string, Appearance>;
}

export interface VoiceStatus {
  installed: boolean;
  installing: boolean;
  installed_mb: number;
  total_mb: number;
  phase: "off" | "loading" | "ready" | "listening" | "transcribing" | "answering" | "speaking";
  mic_wanted: boolean;
  conversing: boolean;
  mic_open: boolean;
  muted: boolean;
  problem: string;
  /** Seconds the last spoken answer took, step by step. */
  last_timing: { understand?: number; think?: number; speak?: number };
}

export interface CameraStatus {
  open: boolean;
  /** What it is being used for, in words. */
  uses: string[];
}

/** What ARAI just saw. Shown until the next message, and never saved. */
export interface Picture {
  conversation_id: string | null;
  source: "camera" | "screen";
  jpeg: string;
}

export interface Overview {
  version: string;
  state: { state: AssistantState; detail: string };
  active: Message | null;
  approvals: Approval[];
  settings: Settings;
  api_spent_usd: number;
  has_api_key: boolean;
  data_dir: string;
  voice: VoiceStatus;
  camera: CameraStatus;
}
