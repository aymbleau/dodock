// @dokos: portal field metadata behavior.
import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";

const mocks = vi.hoisted(() => ({ useDoctypeMeta: vi.fn() }));
vi.mock("../useDoctypeMeta", () => ({ useDoctypeMeta: mocks.useDoctypeMeta }));

import { useListFieldMeta } from "../useListFieldMeta";

describe("useListFieldMeta", () => {
  it("does not fetch DocType metadata when the host supplies fields", () => {
    mocks.useDoctypeMeta.mockClear();
    const meta = useListFieldMeta("Sales Invoice", true);
    expect(meta.value).toBeNull();
    expect(mocks.useDoctypeMeta).not.toHaveBeenCalled();
  });

  it("keeps metadata-backed behavior when fields are not supplied", () => {
    const expected = { name: "Sales Invoice", fields: [] };
    mocks.useDoctypeMeta.mockReturnValue({ meta: ref(expected) });
    const meta = useListFieldMeta("Sales Invoice", false);
    expect(meta.value).toEqual(expected);
    expect(mocks.useDoctypeMeta).toHaveBeenCalledWith("Sales Invoice");
  });
});
