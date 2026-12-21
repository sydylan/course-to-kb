// Skool classroom listing. Run on a classroom page (https://www.skool.com/<group>/classroom/<courseId>)
// in your logged-in Chrome, with Claude in Chrome's javascript_tool.
//
// Every Skool page embeds its data in <script id="__NEXT_DATA__">, written when the page loads and not
// updated by in-app navigation, so this fetches the current address again. The course tree is
// props.pageProps.course; each node's metadata has title, desc, videoLink, videoId, videoLenMs, resources.
//
// Two video kinds; check BOTH, or native lessons get missed:
//   metadata.videoLink                       hosted elsewhere, nearly always Loom -> use the link
//   metadata.videoId with no videoLink       hosted by Skool                      -> use the lesson's id
// Links are returned without query strings, because the browser tool refuses output that has them.
await (async () => {
  const html = await (await fetch(location.href, { credentials: 'include' })).text();
  const el = new DOMParser().parseFromString(html, 'text/html').getElementById('__NEXT_DATA__');
  if (!el) return 'no page data: open a classroom page while logged in';
  const pp = JSON.parse(el.textContent).props.pageProps;
  const plain = (link) => {
    try {
      const u = new URL(link);
      const yt = /(^|\.)youtube\.com$/.test(u.hostname) && u.searchParams.get('v');
      return yt ? 'https://youtu.be/' + yt : u.origin + u.pathname;
    } catch (e) { return 'unparsed' }
  };
  const out = [], seen = new Set();
  const walk = (node, depth, parent) => {
    const c = node.course || node;
    if (!c || typeof c !== 'object') return;
    const md = c.metadata || {};
    if (c.id && !seen.has(c.id) && (md.title || c.name)) {
      seen.add(c.id);
      let resources = [];
      if (md.resources) { try { resources = JSON.parse(md.resources).map(r => r.title || plain(r.url)) } catch (e) { resources = ['unparsed'] } }
      out.push({ depth, id: c.id, title: md.title || c.name, unitType: c.unitType, parent,
        video: md.videoLink ? plain(md.videoLink) : md.videoId ? 'skool-native' : null,
        minutes: md.videoLenMs ? Math.round(md.videoLenMs / 60000) : null, textLength: (md.desc || '').length, resources });
    }
    (node.children || c.children || []).forEach(ch => walk(ch, depth + 1, md.title || c.name));
  };
  if (pp.course) walk(pp.course, 0, null);
  return JSON.stringify({ classroom: location.origin + location.pathname, count: out.length, modules: out }, null, 1);
})()
