export interface ToolCallTrace {
  tool_name: string;
  arguments: Record<string, unknown>;
  status: "success" | "error" | "blocked";
  summary: string;
  duration_ms: number;
}

export interface AgentResultPreview {
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
}

export interface AgentMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  generated_sql: string | null;
  execution_status: string | null;
  row_count: number | null;
  execution_time_ms: number | null;
  error_message: string | null;
  tool_calls: ToolCallTrace[];
  result_preview: AgentResultPreview | null;
  created_at: string;
}

export interface AgentSessionSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface AgentSessionListResponse {
  items: AgentSessionSummary[];
  total: number;
}

export interface AgentSessionDetailResponse {
  session: AgentSessionSummary;
  messages: AgentMessage[];
}

export interface AgentAskResponse {
  session_id: string;
  user_message: AgentMessage;
  assistant_message: AgentMessage;
}
