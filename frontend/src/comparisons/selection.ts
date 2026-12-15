export type Witness = { invariant_id: number; version: number; key: string; mapping_path: { mapping_id: number; review_sequence: number }[] }
type Match = { component_id: number; invariants: Witness[] }
export type Change = { path: string; kind: string; qualified_name: string; change: string; base_path?:string;base_name?:string;match_basis?:string;definition_edited?:boolean; base: Match[]; target: Match[] }
export type Revision = { invariant_id: number; version: number; base_tests: number[]; target_tests: number[]; target_test_candidates: number[] }
export const revisionKey = (r: {invariant_id:number; version:number}) => `${r.invariant_id}:${r.version}`
export const graph = (sid: number, impact: number, component: number) => `/graph?sid=${sid}&impact=${impact}&component=${component}`
export function witnesses(change: Change) {
  return [...change.base, ...change.target].flatMap(match => match.invariants)
}
export function initialSelection(changes: Change[]) {
  return changes.find(change => witnesses(change).length) ?? changes[0] ?? null
}
export function selectedRevisions(changes: Revision[], selected: Change | null) {
  if (!selected) return changes
  const keys = new Set(witnesses(selected).map(revisionKey))
  return changes.filter(revision => keys.has(revisionKey(revision)))
}
