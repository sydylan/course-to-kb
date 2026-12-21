// Workflow template for bank mode: one agent per source pulls out structured items, one JSON file per
// kind. Afterwards run scripts/merge_banks.py WORK, which merges and de-duplicates without AI.
//
// args: { work, rules, sources: [{ id, about, files: [...] }], kinds?: {...}, done?: [...] }
//   work      folder for the results: extract/<sourceId>/<kind>.json
//   rules     path to the filled RULES.md
//   sources   one per transcript, or per small group of short ones; `about` is a one-line description
//   kinds     the kinds of item to collect and their fields; edit DEFAULT_KINDS to suit the material
//   done      source ids already complete on disk, for resuming
export const meta = {
  name: 'course-to-kb-extract',
  description: 'Pull structured items out of every source, one JSON file per kind, with provenance',
  phases: [{ title: 'Extract', detail: 'one agent per source' }],
}

const DEFAULT_KINDS = {
  questions: 'question (as a beginner would ask it), answer (concrete, numbers included), why_they_ask',
  rules: 'rule (one imperative sentence with its number), when, why',
  procedures: 'task, steps (ordered list), result',
  examples: 'title, setup, numbers, steps (ordered list), result',
  pitfalls: 'mistake, what_happens, how_to_avoid',
  terms: 'term, definition (one plain sentence), example',
  tools: 'tool, used_for, cost, as_of (date)',
  claims: 'claim, evidence_given, how_sure_the_speaker_is',
}

const A = args || {}
const KINDS = A.kinds || DEFAULT_KINDS
const done = new Set(A.done || [])
const SCHEMA = { type: 'object', properties: {
  counts: { type: 'object', properties: Object.fromEntries(Object.keys(KINDS).map(k => [k, { type: 'integer' }])) },
  excluded: { type: 'integer' }, unclear: { type: 'array', items: { type: 'string' } } }, required: ['counts'] }

phase('Extract')
const todo = (A.sources || []).filter(s => !done.has(s.id))
log(`Extracting from ${todo.length} sources (${done.size} already done)`)
const returned = await parallel(todo.map(s => () => agent(
  `Read ${A.rules} first and follow every rule in it.

Extract knowledge from this source: ${s.about}. Read ALL of it, in chunks if long; do not skim or sample:
${s.files.map(f => `- ${f}`).join('\n')}

Write one JSON file per kind to ${A.work}/extract/${s.id}/<kind>.json, each a JSON array. Kinds and their fields:
${Object.entries(KINDS).map(([k, f]) => `- ${k}.json: ${f}`).join('\n')}
Every item also has: topic (a short label, reused across items), _src (a list), note (only if needed), conflict, exclude and reason (only where the rules call for them).

Write each file in one go. If the folder already holds valid files from an interrupted run, keep them and write only the missing ones, but still read the whole source. A kind with nothing in this source gets an empty array. Return the counts.`,
  { label: `extract:${s.id}`, phase: 'Extract', schema: SCHEMA, agentType: 'general-purpose' })))

const missing = todo.filter((s, i) => !returned[i]).map(s => s.id)
const results = todo.map((s, i) => ({ id: s.id, ...returned[i] })).filter(r => r.counts)
if (missing.length) log(`Not finished, run again: ${missing.join(', ')}`)
return { results, missing, next: `run merge_banks.py, from the skill's scripts folder, on ${A.work}` }
