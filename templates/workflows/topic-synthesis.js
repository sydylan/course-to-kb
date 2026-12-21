// Workflow template: write the topic pages from the checked notes, then trace every claim back.
//
// args: { kb, briefs: { topic, verify }, pattern, topics: [{ slug, title, brief, sources: ['04-shaping.md', ...] }], doneWrite?: [], doneVerify?: [] }
//   pattern   a finished topic page to match, e.g. templates/examples/topic-page.md
//   brief     a paragraph naming everything the page must cover. It is the writer's spec and the
//             checker's yardstick.
//   sources   file names under kb/lessons/, or paths under kb/ such as 'recordings/R01-….md'
export const meta = {
  name: 'course-to-kb-topics',
  description: 'Write cross-lesson topic pages from the verified notes, then check every claim against the notes it cites',
  phases: [
    { title: 'Write', detail: 'one agent per topic page, working only from the notes on disk' },
    { title: 'Verify', detail: 'one agent per pair of pages: trace claims to cited notes, fix, fill gaps' },
  ],
}

const A = args || {}
const KB = A.kb
const doneWrite = new Set(A.doneWrite || []), doneVerify = new Set(A.doneVerify || [])

const WRITE_SCHEMA = { type: 'object', properties: {
  file: { type: 'string' }, sourcesRead: { type: 'array', items: { type: 'string' } }, wordCount: { type: 'number' },
  disagreementsRecorded: { type: 'array', items: { type: 'string' } }, openQuestions: { type: 'array', items: { type: 'string' } },
  problems: { type: 'array', items: { type: 'string' } } }, required: ['file', 'sourcesRead', 'wordCount', 'disagreementsRecorded', 'openQuestions', 'problems'] }
const VERIFY_SCHEMA = { type: 'object', properties: {
  files: { type: 'array', items: { type: 'string' } }, claimsChecked: { type: 'number' }, errorsFound: { type: 'number' },
  correctionsMade: { type: 'array', items: { type: 'string' } }, additionsMade: { type: 'array', items: { type: 'string' } },
  brokenLinksFixed: { type: 'number' }, verdict: { type: 'string', enum: ['accurate', 'corrected', 'needs-rework'] },
  problems: { type: 'array', items: { type: 'string' } } }, required: ['files', 'claimsChecked', 'errorsFound', 'correctionsMade', 'additionsMade', 'brokenLinksFixed', 'verdict', 'problems'] }

const srcList = (t) => t.sources.map(s => `- ${KB}/kb/${s.includes('/') ? s : 'lessons/' + s}`).join('\n')

phase('Write')
const todo = (A.topics || []).filter(t => !doneWrite.has(t.slug))
log(`Write: ${todo.length} topic pages (${doneWrite.size} already written)`)
const written = await parallel(todo.map(t => () => agent(
  `Read the brief at ${A.briefs.topic} first and follow it exactly.

Deliverable: ${KB}/kb/topics/${t.slug}.md, titled "${t.title}".

What the page must cover:
${t.brief}

Pattern file, for structure, tone, heading style and citation style (match it): ${A.pattern}

Source notes, each to be read in full:
${srcList(t)}

Return the structured report: file path, the notes files you actually read in full, word count, each disagreement you recorded, open questions the notes could not settle, and problems. If the notes had nothing on something the brief asks for, leave it out of the page and say so here; do not fill the gap from general knowledge.`,
  { label: `write:${t.slug}`, phase: 'Write', schema: WRITE_SCHEMA, agentType: 'general-purpose' })))
const bySlug = {}
todo.forEach((t, i) => { bySlug[t.slug] = written[i] })
const failed = todo.filter(t => !bySlug[t.slug]).map(t => t.slug)
if (failed.length) log(`writers failed for: ${failed.join(', ')}`)

phase('Verify')
const toVerify = (A.topics || []).filter(t => !doneVerify.has(t.slug) && (bySlug[t.slug] || doneWrite.has(t.slug)))
const pairs = []
for (let i = 0; i < toVerify.length; i += 2) pairs.push(toVerify.slice(i, i + 2))
log(`Verify: ${toVerify.length} pages in ${pairs.length} checks`)
const checks = (await parallel(pairs.map(pair => () => agent(
  `Read the brief at ${A.briefs.verify} first and follow it exactly. Pages to check and correct in place:
${pair.map(t => `- ${KB}/kb/topics/${t.slug}.md ("${t.title}")`).join('\n')}

What each page was asked to cover:
${pair.map(t => `### ${t.title}\n${t.brief}`).join('\n\n')}

The writers reported: ${JSON.stringify(pair.map(t => bySlug[t.slug] ? { file: bySlug[t.slug].file, disagreementsRecorded: bySlug[t.slug].disagreementsRecorded, openQuestions: bySlug[t.slug].openQuestions, problems: bySlug[t.slug].problems } : 'written in an earlier run'))}

Read every notes file either page cites, in full. Return the structured report with the real counts and a verdict per the brief.`,
  { label: `verify:${pair.map(t => t.slug).join('+')}`, phase: 'Verify', schema: VERIFY_SCHEMA, agentType: 'general-purpose' })))).filter(Boolean)

log(`${todo.length - failed.length}/${todo.length} pages written; ${checks.length}/${pairs.length} checks completed`)
return { written: todo.map(t => ({ topic: t.slug, result: bySlug[t.slug] })), checks, failed }
