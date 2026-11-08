import { describe, expect, it } from "vitest";
import { getSortOptions, resolveSortOptions } from "../getSortOptions"; // @dokos: explicit field options

const STANDARD = [
  { label: "Name", value: "name", fieldname: "name" },
  { label: "Created On", value: "creation", fieldname: "creation" },
  { label: "Last Modified", value: "modified", fieldname: "modified" },
  { label: "Modified By", value: "modified_by", fieldname: "modified_by" },
  { label: "Owner", value: "owner", fieldname: "owner" },
];

describe("getSortOptions", () => {
  // @dokos: cover portal-provided options and metadata fallback.
  it("uses only explicit options, including an empty list", () => {
    expect(resolveSortOptions([{ label: "Date", fieldname: "posting_date" }], [])).toEqual([
      { label: "Date", value: "posting_date", fieldname: "posting_date" },
    ]);
    expect(resolveSortOptions([], [])).toEqual([]);
    expect(resolveSortOptions(undefined, [])).toEqual(STANDARD);
  });
  it("maps a value field to a {label, value, fieldname} option", () => {
    expect(
      getSortOptions([
        { fieldname: "status", fieldtype: "Select", label: "Status" },
      ])
    ).toEqual([
      { label: "Status", value: "status", fieldname: "status" },
      ...STANDARD,
    ]);
  });

  it("drops no-value fieldtypes and label-less fields", () => {
    const result = getSortOptions([
      { fieldname: "sb", fieldtype: "Section Break" },
      { fieldname: "items", fieldtype: "Table", label: "Items" },
      { fieldname: "logo", fieldtype: "Image", label: "Logo" },
      { fieldname: "nolabel", fieldtype: "Data" },
      { fieldname: "title", fieldtype: "Data", label: "Title" },
    ]);
    expect(result).toEqual([
      { label: "Title", value: "title", fieldname: "title" },
      ...STANDARD,
    ]);
  });
});
