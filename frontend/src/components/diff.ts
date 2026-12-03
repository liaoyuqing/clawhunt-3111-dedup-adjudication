import type { DedupGroup, MemberFieldValue } from "../types/duplicates";

/**
 * A field is a "difference field" when its value is not identical across all
 * members of the group. Only these rows/pairs can be highlighted.
 */
export function computeDiffFields(group: DedupGroup): Set<string> {
  const diff = new Set<string>();
  for (const field of group.field_names) {
    const values = new Set(
      group.members.map((m) => normalize(m.fields[field])),
    );
    if (values.size > 1) {
      diff.add(field);
    }
  }
  return diff;
}

export function normalize(value: string | null | undefined): string {
  return (value ?? "").trim();
}

/**
 * The reference member is the group master when one is chosen, otherwise the
 * first member. A cell is "different" when it does not match the reference.
 */
export function referenceRowId(group: DedupGroup, masterRef?: string | null): string {
  if (masterRef && group.members.some((m) => m.row_id === masterRef)) {
    return masterRef;
  }
  return group.members[0]?.row_id ?? "";
}

/**
 * A cell is highlighted when its field's values vary across the group, i.e. the
 * whole row for a differing field is marked so the reviewer sees the conflict
 * at a glance in the side-by-side table.
 */
export function isCellDifferent(
  members: MemberFieldValue[],
  _member: MemberFieldValue,
  field: string,
): boolean {
  const distinct = new Set(members.map((m) => normalize(m.fields[field])));
  return distinct.size > 1;
}
