import type {
  AgentAskResponse,
  AgentMessage,
  AgentSessionDetailResponse,
  AgentSessionListResponse,
} from "../types/agent";
import { apiRequest } from "./apiClient";

export async function askAgent(payload: {
  question: string;
  session_id?: string | null;
  dataset_ids?: string[] | null;
  auto_execute?: boolean;
}): Promise<AgentAskResponse> {
  const { data } = await apiRequest<AgentAskResponse>("/agent/ask", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return data;
}

export async function executeReviewedAgentSql(
  sessionId: string,
  payload: { message_id: string; sql: string; max_rows?: number },
): Promise<AgentMessage> {
  const { data } = await apiRequest<AgentMessage>(
    `/agent/sessions/${sessionId}/execute`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function fetchAgentSessions(): Promise<AgentSessionListResponse> {
  const { data } = await apiRequest<AgentSessionListResponse>("/agent/sessions");
  return data;
}

export async function fetchAgentSessionDetail(
  sessionId: string,
): Promise<AgentSessionDetailResponse> {
  const { data } = await apiRequest<AgentSessionDetailResponse>(
    `/agent/sessions/${sessionId}`,
  );
  return data;
}

export async function deleteAgentSession(sessionId: string): Promise<void> {
  await apiRequest<void>(`/agent/sessions/${sessionId}`, {
    method: "DELETE",
  });
}
