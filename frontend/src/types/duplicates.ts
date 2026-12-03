export type DedupDecision = "merge" | "distinct" | "defer";

export interface MemberFieldValue {
  row_id: string;
  row_no: number;
  row_status: string;
  error_code: string | null;
  target_id: string | null;
  fields: Record<string, string | null>;
}

export interface DedupGroup {
  group_id: string;
  group_key: string;
  level: number;
  similarity: number;
  auto_decided: boolean;
  read_only: boolean;
  group_reason: string;
  decided: boolean;
  decision: DedupDecision | null;
  /** Optimistic lock version from the API; 0 means never adjudicated. */
  version?: number;
  master_ref: string | null;
  field_choices: Record<string, string>;
  field_names: string[];
  members: MemberFieldValue[];
}

export interface DedupGroupList {
  batch_id: string;
  batch_status: string;
  total: number;
  decided_count: number;
  groups: DedupGroup[];
}

export interface DecisionPayload {
  decision: DedupDecision;
  master_ref?: string | null;
  field_choices?: Record<string, string>;
  /** Version the reviewer saw; the API rejects a stale value with 409 VERSION_CONFLICT. */
  expected_version?: number;
}

export const FIELD_LABELS: Record<string, string> = {
  company_name: "企业名称",
  credit_code: "统一社会信用代码",
  contact_name: "联系人",
  phone: "联系电话",
  address: "地址",
};

export function fieldLabel(name: string): string {
  return FIELD_LABELS[name] ?? name;
}
