// Whop course capture: run these steps in your logged-in Chrome, one at a time, with
// Claude in Chrome's javascript_tool (action "javascript_exec"; top-level await is fine).
// Works only for courses your account can open.
//
// How Whop works (as of 2026): the web app calls POST /api/graphql/<OperationName> with the
// session cookies. Three operations do everything: listCourses(experienceId), CoreFetchChapters
// (courseId -> chapters -> lessons with muxAsset.durationSeconds) and CoreFetchLesson (lesson id ->
// title, ProseMirror content, attachments with signed URLs, muxAsset.signedPlaybackId +
// signedVideoPlaybackToken). The exact query text for the last two is copied from the app's own
// requests, so they keep working when fields change. Mux's HLS master playlist lists subtitle
// tracks; the English one is fetched segment by segment and joined into one WebVTT.
//
// The javascript_tool refuses to return output containing tokens or query strings. Keep tokens
// inside the page (window.__raw) and move the data out as a file download (step 4), never through
// tool output. Nothing in these steps prints a token.

// ---------------------------------------------------------------------------------------------
// STEP 0  On any lesson page of the course: install a fetch hook that records GraphQL calls.
//         Then click a DIFFERENT lesson in the sidebar (client-side navigation fires the calls).
if (!window.__cap) {
  window.__cap = [];
  const of = window.fetch;
  window.fetch = async function (input, init) {
    const url = typeof input === 'string' ? input : input.url;
    const res = await of.apply(this, arguments);
    try {
      if (url.includes('/api/graphql/')) {
        let body = init && init.body;
        if (!body && input && input.clone) { try { body = await input.clone().text() } catch (e) {} }
        const c = res.clone();
        c.text().then(t => window.__cap.push({ url, body: typeof body === 'string' ? body : String(body), resp: t }));
      }
    } catch (e) {}
    return res;
  };
}
'hooked';

// ---------------------------------------------------------------------------------------------
// STEP 1  Save the app's own query texts and define a gql() helper. Returns the operation names seen.
window.__chapQuery = JSON.parse(window.__cap.find(c => c.url.endsWith('CoreFetchChapters')).body).query;
window.__lessonQuery = JSON.parse(window.__cap.find(c => c.url.endsWith('CoreFetchLesson')).body).query;
window.gql = async (op, query, variables) => {
  const r = await fetch('/api/graphql/' + op, { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ query, variables, operationName: op }), credentials: 'include' });
  return { status: r.status, json: await r.json().catch(e => null) };
};
JSON.stringify([...new Set(window.__cap.map(c => c.url.split('/').pop()))]);

// ---------------------------------------------------------------------------------------------
// STEP 2  Map the whole classroom. Experience IDs are the exp_… segments in the Whop's app URLs;
//         this reads them from the sidebar links. Edit `exps` by hand if the sidebar is collapsed.
const exps = {};
for (const a of document.querySelectorAll('a[href*="/exp_"]')) {
  const m = a.getAttribute('href').match(/\/(exp_[A-Za-z0-9]+)/);
  if (m && !exps[m[1]]) exps[m[1]] = (a.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 30) || m[1];
}
const map = {};
for (const [id, name] of Object.entries(exps)) {
  const r = await gql('A', 'query A($id: ID!){ listCourses(experienceId:$id){ edges{ node{ id title } } } }', { id });
  const courses = (r.json && r.json.data && r.json.data.listCourses ? r.json.data.listCourses.edges.map(e => e.node) : []);
  map[id] = { exp: id, name, err: r.json && r.json.errors ? JSON.stringify(r.json.errors).slice(0, 150) : null, courses: [] };
  for (const c of courses) {
    let chapters = [], err = null;
    try {
    const ch = await gql('CoreFetchChapters', window.__chapQuery, { courseId: c.id });
    chapters = ch.json.data.listCourseChapters.edges.map(e => ({ id: e.node.id, title: e.node.title,
      lessons: e.node.lessons.map(l => ({ id: l.id, title: l.title, type: l.lessonType, embed: l.embedType,
        dur: l.muxAsset ? Math.round(l.muxAsset.durationSeconds) : null, unlock: l.daysFromCourseStartUntilUnlock })) }));
    } catch (e) { err = 'could not read chapters: ' + String(e).slice(0, 100); }
    map[id].courses.push({ id: c.id, title: c.title, err, chapters });
  }
}
window.__map = map;
JSON.stringify(Object.fromEntries(Object.entries(map).map(([k, v]) => [k, { name: v.name, err: v.err, courses: v.courses.map(c => ({ id: c.id, title: c.title, err: c.err,
  chapters: c.chapters.length, lessons: c.chapters.reduce((a, x) => a + x.lessons.length, 0),
  hours: Math.round(c.chapters.reduce((a, x) => a + x.lessons.reduce((b, l) => b + (l.dur || 0), 0), 0) / 360) / 10 })) }])));

// ---------------------------------------------------------------------------------------------
// STEP 3  Fetch every lesson (content, attachments, dates) and its English caption track from Mux.
//         Runs in the background inside the page; poll with STEP 3b. Long courses take a few minutes.
window.__raw = {}; window.__prog = { done: 0, total: 0, errs: [] };
const all = [];
for (const v of Object.values(window.__map)) for (const c of v.courses) for (const ch of c.chapters) for (const l of ch.lessons)
  all.push({ exp: v.exp, expName: v.name, course: c.id, courseTitle: c.title, chapter: ch.title, chapterId: ch.id, ...l });
window.__all = all; window.__prog.total = all.length;
const abs = (u, base) => new URL(u, base).href;
// Signed videos need a token; public ones have a plain playbackId.
window.__hls = (m) => !m ? null : m.signedPlaybackId && m.signedVideoPlaybackToken
  ? 'https://stream.mux.com/' + m.signedPlaybackId + '.m3u8?token=' + m.signedVideoPlaybackToken
  : m.playbackId ? 'https://stream.mux.com/' + m.playbackId + '.m3u8' : null;
// A failed piece must not pass for captions: whisper transcribes the lesson instead.
async function getText(u) {
  for (let i = 0; ; i++) {
    const r = await fetch(u);
    if (r.ok) return r.text();
    if (i === 2) throw new Error('captions: HTTP ' + r.status);
    await new Promise(ok => setTimeout(ok, 1000));
  }
}
async function getVtt(master) {
  const m = await getText(master);
  const subs = m.split('\n').filter(l => l.startsWith('#EXT-X-MEDIA') && l.includes('TYPE=SUBTITLES'));
  const tracks = subs.map(l => ({ name: (l.match(/NAME="([^"]*)"/) || [])[1], lang: (l.match(/LANGUAGE="([^"]*)"/) || [])[1] }));
  const line = subs.find(l => /LANGUAGE="en/.test(l)) || subs[0];
  if (!line) return { tracks: [], vtt: null, lang: null };
  const uri = abs(line.match(/URI="([^"]*)"/)[1], master);
  const lang = (line.match(/LANGUAGE="([^"]*)"/) || [])[1] || null;
  const pl = await getText(uri);
  const segs = pl.split('\n').filter(l => l && !l.startsWith('#')).map(s => abs(s, uri));
  let vtt = ''; for (const s of segs) vtt += await getText(s) + '\n';
  return { tracks, vtt, lang, segs: segs.length };
}
(async () => {
  for (const l of all) {
    try {
      const r = await gql('CoreFetchLesson', window.__lessonQuery, { id: l.id });
      const d = r.json.data.retrieveCourseLesson;
      const rec = { meta: l, title: d.title, order: d.order, content: d.content, lessonType: d.lessonType, createdAt: d.createdAt,
        visibility: d.visibility, embedType: d.embedType, embedId: d.embedId, mainPdf: d.mainPdf,
        attachments: d.attachments ? d.attachments.nodes : [], questions: d.assessmentQuestions || [],
        dur: d.muxAsset ? d.muxAsset.durationSeconds : null, vtt: null, tracks: null };
      window.__raw[l.id] = rec;   // keep the lesson even if its captions fail
      const master = window.__hls(d.muxAsset);
      if (master) { const v = await getVtt(master); rec.vtt = v.vtt; rec.tracks = v.tracks; rec.vttLang = v.lang; rec.segs = v.segs; }
    } catch (e) { window.__prog.errs.push({ id: l.id, t: l.title, e: String(e).slice(0, 200) }); }
    window.__prog.done++;
  }
  window.__prog.finished = true;
})();
'started ' + all.length;

// STEP 3b  Progress (repeat until finished). Summarises what has a caption track and what has not.
for (let i = 0; i < 40 && !window.__prog.finished; i++) await new Promise(r => setTimeout(r, 1000));
const R = Object.values(window.__raw);
JSON.stringify({ prog: window.__prog, vttN: R.filter(r => r.vtt).length, noTrackN: R.filter(r => r.dur && !r.vtt).length,
  noTrackMin: Math.round(R.filter(r => r.dur && !r.vtt).reduce((a, r) => a + r.dur, 0) / 60), noVideo: R.filter(r => !r.dur).map(r => r.title),
  withContent: R.filter(r => (r.content || '').trim().length > 0).length, attN: R.reduce((a, r) => a + r.attachments.length, 0),
  attTypes: [...new Set(R.flatMap(r => r.attachments.map(a => a.contentType)))], trackNames: [...new Set(R.flatMap(r => (r.tracks || []).map(t => t.name + '/' + t.lang)))] });

// ---------------------------------------------------------------------------------------------
// STEP 4  Refresh the signed HLS URLs (they expire) and download the bundle to ~/Downloads.
//         Then: python3 whop_extract.py ~/Downloads/<community>-raw-bundle.json --out <repo>/source/raw --attachments
//         and transcribe the lessons without captions with transcribe_missing.py, the same day.
const COMMUNITY = location.pathname.split('/')[1];
let n = 0; const failed = [];
for (const rec of Object.values(window.__raw)) {
  if (rec.dur || rec.attachments.length || rec.mainPdf) try {
    const r = await gql('CoreFetchLesson', window.__lessonQuery, { id: rec.meta.id });
    const d = r.json.data.retrieveCourseLesson;
    rec.hls = window.__hls(d.muxAsset); if (rec.hls) n++; rec.mainPdf = d.mainPdf;
    rec.attachments = d.attachments ? d.attachments.nodes : rec.attachments;   // fresh signed attachment URLs
  } catch (e) { failed.push(rec.title); }
}
const bundle = { fetchedAt: new Date().toISOString(), community: COMMUNITY, map: window.__map, order: window.__all.map(l => l.id), lessons: window.__raw };
const blob = new Blob([JSON.stringify(bundle)], { type: 'application/json' });
const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = COMMUNITY + '-raw-bundle.json';
document.body.appendChild(a); a.click(); a.remove();
JSON.stringify({ hls: n, size: blob.size, failed });   // anything in `failed` has old or no links: run step 4 again

// ---------------------------------------------------------------------------------------------
// STEP 5 (optional)  A forum: scroll the feed to the end collecting post text, then
//         POST it to recv.py (python3 recv.py INBOX --origin https://whop.com) so no text passes
//         through tool output. The feed scroller is the element with overflow-y: scroll.
const sc = [...document.querySelectorAll('*')].find(e => { const s = getComputedStyle(e); return s.overflowY === 'scroll' && e.scrollHeight > e.clientHeight + 200; });
window.__posts = {};
const grab = () => { for (const el of document.querySelectorAll('[data-post-id],[id^="post_"],article')) { const t = el.innerText.trim(); if (t.length > 20) {
  const k = t.slice(0, 160); const links = [...el.querySelectorAll('a[href]')].map(x => x.href.split('?')[0]);
  if (!window.__posts[k] || window.__posts[k].t.length < t.length) window.__posts[k] = { t, links: [...new Set(links)], seq: Object.keys(window.__posts).length }; } } };
sc.scrollTop = 0; await new Promise(r => setTimeout(r, 800)); grab();
let last = -1, stable = 0;
for (let i = 0; i < 200 && stable < 4; i++) { sc.scrollTop += 600; await new Promise(r => setTimeout(r, 450)); grab(); if (sc.scrollTop === last) { stable++; await new Promise(r => setTimeout(r, 900)); } else stable = 0; last = sc.scrollTop; }
const P = Object.values(window.__posts).sort((a, b) => a.seq - b.seq);
const txt = document.title + '. Captured ' + new Date().toISOString() + '\nSource: ' + location.href + '\nPosts newest first; relative dates are relative to the capture date.\n\n' + P.map(p => p.t + (p.links.length ? '\nLinks: ' + p.links.join(' ') : '')).join('\n\n==========\n\n');
const where = (location.pathname.match(/exp_[A-Za-z0-9]+/) || ['forum'])[0];
const resp = await fetch('http://127.0.0.1:47811/forum-' + where + '.txt', { method: 'POST', body: txt });
JSON.stringify({ posts: P.length, status: resp.status });
