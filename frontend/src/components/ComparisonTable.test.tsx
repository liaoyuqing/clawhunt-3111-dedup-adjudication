import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { ComparisonTable } from "./ComparisonTable";
import type { DedupGroup } from "../types/duplicates";

function makeGroup(): DedupGroup {
  return {
    group_id: "grp-merge",
    group_key: "g-merge",
    level: 2,
    similarity: 0.93,
    auto_decided: false,
    read_only: false,
    group_reason: "企业名称高度相似",
    decided: false,
    decision: null,
    master_ref: null,
    field_choices: {},
    field_names: ["company_name", "credit_code", "contact_name", "phone", "address"],
    members: [
      {
        row_id: "row-a",
        row_no: 3,
        row_status: "ok",
        error_code: null,
        target_id: null,
        fields: {
          company_name: "远航科技有限公司",
          credit_code: "91330000MA2A0002AA",
          contact_name: "李四",
          phone: "13800000011",
          address: "示例市示例路 1 号",
        },
      },
      {
        row_id: "row-b",
        row_no: 4,
        row_status: "ok",
        error_code: null,
        target_id: null,
        fields: {
          company_name: "远航科技有限责任公司",
          credit_code: "91330000MA2A0002BB",
          contact_name: "李肆",
          phone: "13800000012",
          address: "示例市示例路 2 号",
        },
      },
    ],
  };
}

describe("AC4 comparison table highlight", () => {
  it("highlights cells whose values differ across members", () => {
    const group = makeGroup();
    render(
      <ComparisonTable
        group={group}
        masterRef="row-a"
        fieldChoices={{}}
        allowFieldChoice
        onFieldChoice={vi.fn()}
      />,
    );

    // company_name differs between the two members -> both member cells highlighted.
    const nameCells = screen
      .getAllByTestId("value-cell")
      .filter((c) => c.getAttribute("data-field") === "company_name");
    expect(nameCells).toHaveLength(2);
    for (const cell of nameCells) {
      expect(cell.getAttribute("data-diff")).toBe("true");
      expect(cell.className).toContain("value-cell--diff");
    }
    expect(within(nameCells[0]).getByText("远航科技有限公司")).toBeInTheDocument();
  });

  it("does not highlight a field whose values are identical", () => {
    const group = makeGroup();
    // Make address identical across members.
    group.members[1].fields.address = group.members[0].fields.address;
    render(
      <ComparisonTable
        group={group}
        masterRef="row-a"
        fieldChoices={{}}
        allowFieldChoice
        onFieldChoice={vi.fn()}
      />,
    );
    const addressCells = screen
      .getAllByTestId("value-cell")
      .filter((c) => c.getAttribute("data-field") === "address");
    for (const cell of addressCells) {
      expect(cell.getAttribute("data-diff")).toBe("false");
      expect(cell.className).not.toContain("value-cell--diff");
    }
  });

  it("offers a single-choice radio per differing field when merging is allowed", () => {
    const group = makeGroup();
    const onFieldChoice = vi.fn();
    render(
      <ComparisonTable
        group={group}
        masterRef="row-a"
        fieldChoices={{}}
        allowFieldChoice
        onFieldChoice={onFieldChoice}
      />,
    );
    const radios = screen.getAllByTestId("field-choice");
    // One radio per (member, differing field).
    expect(radios.length).toBeGreaterThan(0);
    // The radio group name is per field so only a single value can be chosen.
    const names = new Set(radios.map((r) => (r as HTMLInputElement).name));
    expect(names.size).toBe(new Set(radios.map((r) => r.getAttribute("data-field"))).size);
  });

  it("hides per-field choices for a read-only group", () => {
    const group = makeGroup();
    group.read_only = true;
    render(
      <ComparisonTable
        group={group}
        masterRef="row-a"
        fieldChoices={{}}
        allowFieldChoice={false}
        onFieldChoice={vi.fn()}
      />,
    );
    expect(screen.queryByTestId("field-choice")).toBeNull();
  });
});
