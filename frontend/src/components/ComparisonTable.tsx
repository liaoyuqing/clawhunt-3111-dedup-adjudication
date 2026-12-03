import React from "react";
import type { DedupGroup, MemberFieldValue } from "../types/duplicates";
import { fieldLabel } from "../types/duplicates";
import { isCellDifferent, referenceRowId } from "./diff";

interface ComparisonTableProps {
  group: DedupGroup;
  masterRef: string | null;
  /** Field -> chosen member row id (single choice per field, used when merging). */
  fieldChoices: Record<string, string>;
  /** When false the per-field radio choices are hidden (read-only groups). */
  allowFieldChoice: boolean;
  onFieldChoice: (field: string, rowId: string) => void;
}

export function ComparisonTable({
  group,
  masterRef,
  fieldChoices,
  allowFieldChoice,
  onFieldChoice,
}: ComparisonTableProps): React.ReactElement {
  const referenceId = referenceRowId(group, masterRef);
  const members: MemberFieldValue[] = group.members;

  return (
    <table className="comparison-table" data-testid="comparison-table">
      <thead>
        <tr>
          <th className="field-col">字段</th>
          {members.map((member) => (
            <th key={member.row_id} data-testid="member-header">
              <div className="member-title">第 {member.row_no} 行</div>
              <div className="member-sub">
                {member.row_id === referenceId ? "参考行" : ""}
              </div>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {group.field_names.map((field) => (
          <tr key={field} data-testid="field-row" data-field={field}>
            <th className="field-col">{fieldLabel(field)}</th>
            {members.map((member) => {
              const different = isCellDifferent(members, member, field);
              const chosen = fieldChoices[field] === member.row_id;
              return (
                <td
                  key={member.row_id}
                  className={`value-cell${different ? " value-cell--diff" : ""}`}
                  data-testid="value-cell"
                  data-field={field}
                  data-row-id={member.row_id}
                  data-diff={different ? "true" : "false"}
                  aria-label={different ? "取值不同" : "取值一致"}
                >
                  <span className="value-text">{member.fields[field] ?? "—"}</span>
                  {allowFieldChoice && different && (
                    <label className="choice">
                      <input
                        type="radio"
                        name={`choice-${field}`}
                        data-testid="field-choice"
                        data-field={field}
                        data-row-id={member.row_id}
                        checked={chosen}
                        onChange={() => onFieldChoice(field, member.row_id)}
                      />
                      选此值
                    </label>
                  )}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
