import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { DedupPage } from "./DedupPage";
import type { DedupGroupList } from "../types/duplicates";

const data: DedupGroupList = {
  batch_id: "demo-batch",
  batch_status: "staged",
  total: 3,
  decided_count: 1,
  groups: [
    {
      group_id: "grp-level1",
      group_key: "g1",
      level: 1,
      similarity: 1,
      auto_decided: true,
      read_only: true,
      group_reason: "统一社会信用代码相同",
      decided: true,
      decision: "merge",
      master_ref: "row-1a",
      field_choices: {},
      field_names: ["company_name", "credit_code"],
      members: [
        { row_id: "row-1a", row_no: 1, row_status: "ok", error_code: null, target_id: null,
          fields: { company_name: "晨光商贸有限公司", credit_code: "X1" } },
        { row_id: "row-1b", row_no: 2, row_status: "ok", error_code: null, target_id: null,
          fields: { company_name: "晨光商贸有限公司", credit_code: "X1" } },
      ],
    },
    {
      group_id: "grp-merge",
      group_key: "g2",
      level: 2,
      similarity: 0.93,
      auto_decided: false,
      read_only: false,
      group_reason: "企业名称高度相似",
      decided: false,
      decision: null,
      master_ref: null,
      field_choices: {},
      field_names: ["company_name", "phone"],
      members: [
        { row_id: "row-2a", row_no: 3, row_status: "ok", error_code: null, target_id: null,
          fields: { company_name: "远航科技有限公司", phone: "13800000011" } },
        { row_id: "row-2b", row_no: 4, row_status: "ok", error_code: null, target_id: null,
          fields: { company_name: "远航科技有限责任公司", phone: "13800000012" } },
      ],
    },
    {
      group_id: "grp-defer",
      group_key: "g3",
      level: 2,
      similarity: 0.88,
      auto_decided: false,
      read_only: false,
      group_reason: "地址相似",
      decided: true,
      decision: "defer",
      master_ref: null,
      field_choices: {},
      field_names: ["company_name"],
      members: [
        { row_id: "row-3a", row_no: 5, row_status: "ok", error_code: null, target_id: null,
          fields: { company_name: "海川物流有限公司" } },
        { row_id: "row-3b", row_no: 6, row_status: "ok", error_code: null, target_id: null,
          fields: { company_name: "海川物流有限公司" } },
      ],
    },
  ],
};

describe("DedupPage", () => {
  it("shows the decided-over-total progress counter", () => {
    render(<DedupPage data={data} />);
    const progress = screen.getByTestId("progress");
    expect(progress.textContent).toContain("已裁决");
    expect(progress.textContent).toContain("2");
    expect(screen.getByTestId("progress-total").textContent).toBe("3");
  });

  it("orders undecided groups before decided ones in the list", () => {
    render(<DedupPage data={data} />);
    const cards = screen.getAllByTestId("group-card");
    const decidedFlags = cards.map((c) => c.getAttribute("data-decided"));
    const firstUndecided = decidedFlags.indexOf("false");
    const firstDecided = decidedFlags.indexOf("true");
    // An undecided card must appear before any decided card.
    expect(firstUndecided).toBeLessThan(firstDecided);
  });

  it("renders the three action buttons", () => {
    render(<DedupPage data={data} />);
    expect(screen.getByTestId("btn-merge")).toBeInTheDocument();
    expect(screen.getByTestId("btn-distinct")).toBeInTheDocument();
    expect(screen.getByTestId("btn-defer")).toBeInTheDocument();
  });

  it("submits a defer decision through the callback", async () => {
    const onDecide = vi.fn().mockResolvedValue(undefined);
    render(<DedupPage data={data} onDecide={onDecide} />);
    // Select the undecided merge group explicitly.
    const undecidedCard = screen
      .getAllByTestId("group-card")
      .find((c) => c.getAttribute("data-group-id") === "grp-merge");
    expect(undecidedCard).toBeTruthy();
    fireEvent.click(undecidedCard!);
    fireEvent.click(screen.getByTestId("btn-defer"));
    expect(onDecide).toHaveBeenCalledWith("grp-merge", {
      decision: "defer",
      expected_version: 0,
    });
  });

  it("submits a merge decision with master and field choices", async () => {
    const onDecide = vi.fn().mockResolvedValue(undefined);
    render(<DedupPage data={data} onDecide={onDecide} />);
    const undecidedCard = screen
      .getAllByTestId("group-card")
      .find((c) => c.getAttribute("data-group-id") === "grp-merge");
    fireEvent.click(undecidedCard!);
    // choose a differing field value from the second member
    const choice = screen
      .getAllByTestId("field-choice")
      .find((r) => r.getAttribute("data-field") === "company_name" && r.getAttribute("data-row-id") === "row-2b");
    expect(choice).toBeTruthy();
    fireEvent.click(choice!);
    fireEvent.click(screen.getByTestId("btn-merge"));
    expect(onDecide).toHaveBeenCalledTimes(1);
    const [groupId, payload] = onDecide.mock.calls[0];
    expect(groupId).toBe("grp-merge");
    expect(payload.decision).toBe("merge");
    expect(payload.field_choices.company_name).toBe("row-2b");
  });
});
