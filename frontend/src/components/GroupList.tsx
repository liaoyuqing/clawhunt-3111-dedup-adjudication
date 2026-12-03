import React from "react";
import { Tag } from "tdesign-react";
import type { DedupGroup } from "../types/duplicates";
import { fieldLabel } from "../types/duplicates";

interface GroupListProps {
  groups: DedupGroup[];
  activeId: string | null;
  onSelect: (groupId: string) => void;
}

function decisionLabel(decision: DedupGroup["decision"]): string {
  if (decision === "merge") return "合并";
  if (decision === "distinct") return "不是重复";
  if (decision === "defer") return "稍后处理";
  return "未裁决";
}

export function GroupList({ groups, activeId, onSelect }: GroupListProps): React.ReactElement {
  return (
    <ul className="group-list" data-testid="group-list">
      {groups.map((group) => {
        const active = group.group_id === activeId;
        return (
          <li
            key={group.group_id}
            className={`group-card${active ? " group-card--active" : ""}`}
            data-testid="group-card"
            data-group-id={group.group_id}
            data-decided={group.decided ? "true" : "false"}
            data-level={group.level}
            onClick={() => onSelect(group.group_id)}
          >
            <div className="group-card__head">
              <Tag
                theme={group.level === 1 ? "primary" : "warning"}
                variant="light"
                className="level-tag"
              >
                第 {group.level} 级
              </Tag>
              <span className="group-card__reason">{group.group_reason || fieldLabel("company_name")}</span>
              <span className="group-card__similarity">相似度 {(group.similarity * 100).toFixed(0)}%</span>
            </div>
            <div className="group-card__foot">
              <span className={`decision-badge decision-badge--${group.decision ?? "none"}`}>
                {decisionLabel(group.decision)}
              </span>
              {group.read_only && <span className="readonly-flag">自动判定 · 只读</span>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
