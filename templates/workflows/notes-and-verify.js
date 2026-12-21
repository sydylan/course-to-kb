// Workflow template: write notes for every lesson, then have a different agent check each file.
//
// args: { kb, raw, briefs: { notes, verify }, lessons: [...], dir?, doneWrite?: [...], doneVerify?: [...] }
//   kb        knowledge base root
//   raw       its source/raw folder (read only for agents)
//   briefs    paths to the filled notes-brief.md and verify-brief.md
//   lessons   [{ n: '04', slug: '04-shaping', minutes: 15 }, ...] from lessons.tsv
//   dir       'lessons' (default) or 'recordings'
//   doneWrite / doneVerify   slugs already finished on disk, so an interrupted run can resume:
//             `ls kb/lessons` for written, `grep -l "Re-checked" kb/lessons/*.md` for checked
export const meta = {
  name: 'course-to-kb-notes',
  description: 'Write paraphrased, timestamped notes for every lesson from local transcripts, then independently re-check and correct each file',
  phases: [
    { title: 'Write', detail: 'one agent per batch of lessons, from transcript.md + lesson text + handout pages' },
    { title: 'Verify', detail: 'independent agent per 1-2 files: re-read the source in full, correct in place, count corrections' },
  ],
}

const A = args || {}
const KB = A.kb, RAW = A.raw, DIR = A.dir || 'lessons'
const doneWrite = new Set(A.doneWrite || []), doneVerify = new Set(A.doneVerify || [])

const WRITE_SCHEMA = { type: 'object', properties: {
  files: { type: 'array', items: { type: 'string' } },
  unreadable: { type: 'array', items: { type: 'string' } },
  contradictions: { type: 'array', items: { type: 'string' } },
  sharedVideos: { type: 'array', items: { type: 'string' } },
  glossary: { type: 'array', items: { type: 'string' } } }, required: ['files'] }
const VERIFY_SCHEMA = { type: 'object', properties: {
  files: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, corrections: { type: 'integer' }, list: { type: 'array', items: { type: 'string' } } }, required: ['file', 'corrections'] } },
  unresolved: { type: 'array', items: { type: 'string' } },
  contradictions: { type: 'array', items: { type: 'string' } } }, required: ['files'] }

// Batch by length: total about 60 minutes of video per writer, max 4 lessons, long ones alone.
function batches(items) {
  const sorted = [...items].sort((a, b) => (a.minutes || 0) - (b.minutes || 0))
  const out = []; let cur = [], mins = 0
  for (const l of sorted) {
    if (cur.length && (mins + (l.minutes || 0) > 60 || cur.length >= 4 || (l.minutes || 0) > 40)) { out.push(cur); cur = []; mins = 0 }
    cur.push(l); mins += l.minutes || 0
  }
  if (cur.length) out.push(cur)
  return out
}

phase('Write')
const todo = (A.lessons || []).filter(l => !doneWrite.has(l.slug))
const writeBatches = batches(todo)
log(`Write: ${todo.length} lessons in ${writeBatches.length} batches (${doneWrite.size} already written)`)
const written = (await parallel(writeBatches.map(b => () => agent(
  `Read the brief at ${A.briefs.notes} first and follow it exactly. Then write the notes file for each of these lessons, one file each, to ${KB}/kb/${DIR}/<slug>.md:
${b.map(l => `- ${l.n} · ${l.slug} (${l.minutes || '?'} min): raw at ${RAW}/${DIR}/${l.slug}/`).join('\n')}
Read each lesson's transcript.md in full if it has one (in chunks if long), its lesson-text.md if present, and every image under attachments/*.pages/ and frames/ if present, before writing. Return the structured report the brief asks for.`,
  { label: `write:${b.map(l => l.n).join('+')}`, phase: 'Write', schema: WRITE_SCHEMA, agentType: 'general-purpose' })))).filter(Boolean)
log(`Write: ${written.reduce((a, w) => a + (w.files || []).length, 0)} files reported`)

phase('Verify')
const onDisk = new Set([...doneWrite, ...written.flatMap(w => (w.files || []).map(f => f.split('/').pop().replace(/\.md$/, '')))])
const toVerify = (A.lessons || []).filter(l => !doneVerify.has(l.slug) && onDisk.has(l.slug))
const missing = (A.lessons || []).filter(l => !onDisk.has(l.slug)).map(l => l.slug)
if (missing.length) log(`Not written, run again: ${missing.join(', ')}`)
// Pairs of short lessons, singles for anything over 30 minutes.
const pairs = []; let cur = []
for (const l of [...toVerify].sort((a, b) => (a.minutes || 0) - (b.minutes || 0))) {
  if ((l.minutes || 0) > 30) { pairs.push([l]); continue }
  cur.push(l); if (cur.length === 2) { pairs.push(cur); cur = [] }
}
if (cur.length) pairs.push(cur)
log(`Verify: ${toVerify.length} files in ${pairs.length} checks (${doneVerify.size} already checked)`)
const checks = (await parallel(pairs.map(p => () => agent(
  `Read the brief at ${A.briefs.verify} first and follow it exactly. Independently re-check and correct in place:
${p.map(l => `- ${KB}/kb/${DIR}/${l.slug}.md  against  ${RAW}/${DIR}/${l.slug}/`).join('\n')}
Read each source in full, including any images under attachments/*.pages/ and frames/, before reading the notes. Return the structured report the brief asks for, with the real correction count per file.`,
  { label: `verify:${p.map(l => l.n).join('+')}`, phase: 'Verify', schema: VERIFY_SCHEMA, agentType: 'general-purpose' })))).filter(Boolean)

const counts = checks.flatMap(c => c.files || []).map(f => `${f.file.split('/').pop().split('-')[0]} ${f.corrections}`)
log(`Verify: ${counts.length} files, ${checks.flatMap(c => c.files || []).reduce((a, f) => a + (f.corrections || 0), 0)} corrections`)
// Append the counts to kb/_reports/verify-counts.txt yourself after the run (format: "NN count" per line).
return {
  missing, written: written.flatMap(w => w.files), unreadable: written.flatMap(w => w.unreadable || []),
  contradictions: [...written.flatMap(w => w.contradictions || []), ...checks.flatMap(c => c.contradictions || [])],
  sharedVideos: written.flatMap(w => w.sharedVideos || []), glossary: written.flatMap(w => w.glossary || []),
  verifyCounts: counts, unresolved: checks.flatMap(c => c.unresolved || []),
}
