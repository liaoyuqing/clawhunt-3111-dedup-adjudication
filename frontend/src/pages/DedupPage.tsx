import React, { useMemo, useState } from "react";
import { Button, MessagePlugin } from "tdesign-react";
import { GroupList } from "../components/GroupList";
import { ComparisonTable } from "../components/ComparisonTable";
import { computeDiffFields } from "../components/diff";
import type { DedupDecision, DedupGroupList } from "../types/duplicates";

interface DedupPageProps {
  data: DedupGroupList;
  /** Optionally preselect a group (used by the standalone preview to snapshot views). */
  initialGroupId?: string | null;
  /** Persist a decision; returns a promise so the page can surface errors. */
  onDecide?: (
    groupId: string,
    payload: {
      decision: DedupDecision;
      master_ref?: string | null;
      field_choices?: Record<string, string>;
      expected_version?: number;
    },
  ) => Promise<void>;
}

export function DedupPage({ data, initialGroupId, onDecide }: DedupPageProps): React.ReactElement {
  const [activeId, setActiveId] = useState<string | null>(initialGroupId ?? null);
  const [masterRef, setMasterRef] = useState<string | null>(null);
  const [fieldChoices, setFieldChoices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  // Undecided groups first, then by level ascending, then similarity descending.
  const groups = useMemo(() => {
    return [...data.groups].sort((a, b) => {
      if (a.decided !== b.decided) return a.decided ? 1 : -1;
      if (a.level !== b.level) return a.level - b.level;
      return b.similarity - a.similarity;
    });
  }, [data.groups]);

  const decided = useMemo(() => groups.filter((g) => g.decided).length, [groups]);
  const total = groups.length;
  const activeGroup = groups.find((g) => g.group_id === activeId) ?? groups[0] ?? null;

  const chooseField = (field: string, rowId: string) => {
    setFieldChoices((prev) => ({ ...prev, [field]: rowId }));
  };

  const applyDecision = async (decision: DedupDecision) => {
    if (!activeGroup || !onDecide) return;
    setBusy(true);
    try {
      const expected_version = activeGroup.version ?? 0;
      if (decision === "merge") {
        const master = masterRef ?? activeGroup.members[0]?.row_id ?? null;
        await onDecide(activeGroup.group_id, {
          decision,
          master_ref: master,
          field_choices: fieldChoices,
          expected_version,
        });
      } else {
        await onDecide(activeGroup.group_id, { decision, expected_version });
      }
      MessagePlugin.success("裁决已保存，将在下次预演生效");
    } catch (err) {
      MessagePlugin.error(String(err));
    } finally {
      setBusy(false);
    }
  };

  const diffCount = activeGroup ? computeDiffFields(activeGroup).size : 0;

  return (
    <div className="dedup-page" data-testid="dedup-page">
      <header className="dedup-header">
        <h1>疑似重复裁决</h1>
        <div className="progress" data-testid="progress">
          已裁决 <strong>{decided}</strong> / <strong data-testid="progress-total">{total}</strong>
        </div>
      </header>

      <div className="dedup-body">
        <aside className="dedup-aside">
          <GroupList
            groups={groups}
            activeId={activeGroup?.group_id ?? null}
            onSelect={(id) => {
              setActiveId(id);
              setMasterRef(null);
              setFieldChoices({});
            }}
          />
        </aside>

        <main className="dedup-main">
          {activeGroup ? (
            <>
              <div className="group-summary">
                <span>第 {activeGroup.level} 级</span>
                <span>相似度 {(activeGroup.similarity * 100).toFixed(0)}%</span>
                <span data-testid="diff-count">差异字段 {diffCount} 个</span>
                {activeGroup.read_only && <span className="readonly-flag">自动判定 · 只读</span>}
              </div>

              <ComparisonTable
                group={activeGroup}
                masterRef={masterRef ?? activeGroup.members[0]?.row_id ?? null}
                fieldChoices={fieldChoices}
                allowFieldChoice={!activeGroup.read_only}
                onFieldChoice={chooseField}
              />

              <div className="actions">
                <Button
                  theme="primary"
                  disabled={activeGroup.read_only || busy}
                  loading={busy}
                  data-testid="btn-merge"
                  onClick={() => applyDecision("merge")}
                >
                  合并
                </Button>
                <Button
                  theme="default"
                  disabled={activeGroup.read_only || busy}
                  data-testid="btn-distinct"
                  onClick={() => applyDecision("distinct")}
                >
                  不是重复
                </Button>
                <Button
                  theme="default"
                  disabled={activeGroup.read_only || busy}
                  data-testid="btn-defer"
                  onClick={() => applyDecision("defer")}
                >
                  稍后处理
                </Button>
              </div>
            </>
          ) : (
            <div className="empty">暂无疑似重复组</div>
          )}
        </main>
      </div>
    </div>
  );
}
