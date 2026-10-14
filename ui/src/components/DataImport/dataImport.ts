import { call, toast } from "frappe-ui";
import type { DataImportStatus } from "./types";

export const getBadgeColor = (status: DataImportStatus) => {
  const colorMap = {
    Pending: "amber",
    Success: "green",
    "Partial Success": "amber",
    Error: "red",
    "Timed Out": "amber",
  } as const;
  return colorMap[status as DataImportStatus] || "gray";
};

export const fieldsToIgnore = [
  "Section Break",
  "Column Break",
  "Tab Break",
  "Attachment Gallery",
  "HTML",
  "Table",
  "Table MultiSelect",
  "Button",
  "Image",
  "Fold",
  "Heading",
];
const TABLE_FIELDTYPES = ["Table", "Table MultiSelect"];

export type PickerField = Partial<DocField> & { fieldname: string };

/** Desk's get_table_fields: the doctype's child tables, without virtual ones. */
export const tableFields = (meta: DocType | null | undefined) =>
  (meta?.fields ?? []).filter(
    (df) => TABLE_FIELDTYPES.includes(df.fieldtype) && !df.is_virtual
  );

/** Desk's get_columns_for_picker for one doctype: an ID, then every field that holds a value. */
export const pickerColumns = (
  meta: DocType | null | undefined
): PickerField[] => [
  { label: t("ID"), fieldname: "name", fieldtype: "Data", reqd: 1 },
  ...(meta?.fields ?? []).filter(
    (df) =>
      !NO_VALUE_FIELDTYPES.includes(df.fieldtype) &&
      !["lft", "rgt"].includes(df.fieldname) &&
      !df.is_virtual
  ),
];

/** One warning per column and no exact repeats, rows first, then columns, then the rest. */
function dedupeWarnings(list: DataImportWarning[]) {
  return [
    ...dedupeRowWarnings(list.filter((w) => w.row)),
    ...longestPerColumn(list.filter((w) => !w.row && w.col)),
    ...dedupeOtherWarnings(list.filter((w) => !w.row && !w.col)),
  ];
}

function dedupeRowWarnings(list: DataImportWarning[]) {
  const seen = new Set<string>();
  return list.filter((warning) => {
    const key = `${warning.row}|${warning.field?.fieldname}|${warning.message}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** The longer message usually lists the rows. */
function longestPerColumn(list: DataImportWarning[]) {
  const byColumn = new Map<number, DataImportWarning>();
  for (const warning of list) {
    const col = warning.col;
    if (col === undefined) continue;
    const previous = byColumn.get(col);
    if (
      !previous ||
      (warning.message || "").length > (previous.message || "").length
    )
      byColumn.set(col, warning);
  }
  // Desk keeps columns in a plain object, so they come out in column order.
  return [...byColumn.entries()]
    .sort(([a], [b]) => a - b)
    .map(([, warning]) => warning);
}

function dedupeOtherWarnings(list: DataImportWarning[]) {
  const byKey = new Map<string, DataImportWarning>();
  for (const warning of list) {
    const key = `${warning.code || ""}|${warning.title || ""}|${
      warning.message || ""
    }`;
    const existing = byKey.get(key);
    if (!existing || (warning.type && !existing.type)) byKey.set(key, warning);
  }
  return [...byKey.values()];
}
