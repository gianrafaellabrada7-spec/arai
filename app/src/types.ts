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

export interface Settings {
  brain: BrainName;
  claude_model: string;
  local_model: string;
  ollama_url: string;
  fall_back_to_local: boolean;
  api_monthly_cap_usd: number;
  user_name: string;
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
}
