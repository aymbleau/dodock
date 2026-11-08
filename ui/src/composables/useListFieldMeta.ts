// @dokos: allow list controls to run without Desk metadata.
import { computed } from "vue";
import { useDoctypeMeta } from "./useDoctypeMeta";

/** Explicit field options let portal controls avoid requesting Desk-only metadata. */
export function useListFieldMeta(doctype: string, hasExplicitFields: boolean) {
  if (hasExplicitFields) return computed(() => null);
  return useDoctypeMeta(doctype).meta;
}
