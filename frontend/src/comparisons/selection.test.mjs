import test from 'node:test'
import assert from 'node:assert/strict'
import {initialSelection, selectedRevisions, graph} from './selection.ts'

const revision = {invariant_id: 5, version: 2}
const witness = {...revision, key: 'TLS', mapping_path: [{mapping_id: 12, review_sequence: 3}]}
const unrelated = {base: [], target: []}
const deletion = {base: [{component_id: 21, invariants: [witness]}], target: []}
test('selects a traced change and preserves the deleted baseline witness', () => {
  assert.equal(initialSelection([unrelated, deletion]), deletion)
  assert.equal(graph(3, 9, deletion.base[0].component_id), '/graph?sid=3&impact=9&component=21')
})
test('requirement filter matches exact revisions across both sides', () => {
  const older = {...revision, version: 1}
  const addition = {base: [], target: [{component_id: 42, invariants: [witness]}]}
  for (const selected of [deletion, addition]) assert.deepEqual(selectedRevisions([older, revision], selected), [revision])
  assert.deepEqual(selectedRevisions([revision], unrelated), [])
  assert.deepEqual(selectedRevisions([older, revision], null), [older, revision])
})
