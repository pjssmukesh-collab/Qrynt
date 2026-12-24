import type {
  RelationshipStatus,
  RelationshipType,
  SchemaOverview,
  SchemaRelationship,
  SchemaTable,
} from "../types/schema";
import { apiRequest } from "./apiClient";

export async function analyzeSchemas(): Promise<SchemaOverview> {
  const { data } = await apiRequest<SchemaOverview>("/schema/analyze", {
    method: "POST",
    body: JSON.stringify({}),
  });
  return data;
}

export async function fetchSchemaOverview(): Promise<SchemaOverview> {
  const { data } = await apiRequest<SchemaOverview>("/schema");
  return data;
}

export async function updateSchemaTableDescriptions(
  tableId: string,
  payload: {
    description?: string | null;
    columns?: { column_name: string; description: string | null }[];
  },
): Promise<SchemaTable> {
  const { data } = await apiRequest<SchemaTable>(`/schema/tables/${tableId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
  return data;
}

export async function reviewSchemaRelationship(
  relationshipId: string,
  payload: {
    status: RelationshipStatus;
    relationship_type?: RelationshipType;
    notes?: string | null;
  },
): Promise<SchemaRelationship> {
  const { data } = await apiRequest<SchemaRelationship>(
    `/schema/relationships/${relationshipId}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
  return data;
}
