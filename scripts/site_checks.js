/* The parts of design_check.js that test whether the site works: links, the feed, the menu, the keyboard, the 404 page,
   the sign-up form, search and sharing details. Each returns findings; the rules are described in design_rules.json.
   Nothing here submits a form or asks another site for anything. */
'use strict';

const broken = (rule, selector, value) => ({level: 'error', rule, selector, value, group: 'site'});
const DATED = /\/(\d{4})\/(\d\d)\/(\d\d)\/([^/]+)\.html$/;
const slashes = (s) => { try { return decodeURIComponent(s); } catch (e) { return s; } };

/* Runs in the page. Reads one page's HTML without running it: its anchors, and every address it points at. */
function read({html, prose}) {
  const doc = new DOMParser().parseFromString(html, 'text/html'), refs = [];
  const add = (e, url, tag) => { if (url && url.trim()) refs.push({url: url.trim(), tag: tag || e.tagName.toLowerCase(), prose: !!e.closest(prose)}); };
  for (const e of doc.querySelectorAll('a[href], area[href], link[href]:not([rel~=preconnect], [rel~=dns-prefetch])')) add(e, e.getAttribute('href'));
  for (const e of doc.querySelectorAll('[src]')) add(e, e.getAttribute('src'));
  for (const e of doc.querySelectorAll('[poster]')) add(e, e.getAttribute('poster'));
  for (const e of doc.querySelectorAll('[srcset]')) for (const part of e.getAttribute('srcset').split(/,\s+/)) add(e, part.trim().split(/\s+/)[0]);
  for (const e of doc.querySelectorAll('meta[property="og:image"], meta[name="twitter:image"], meta[property="twitter:image"]')) add(e, e.content, 'social image');
  return {refs, ids: [...doc.querySelectorAll('[id], a[name]')].flatMap((e) => [e.id, e.getAttribute('name')]).filter(Boolean)};
}

/* Every link and file of the site's own, on every page: it includes the base path, it exists, its #part exists, and a
   post doesn't point at a later post, which isn't there on the day the first one goes live. */
async function links({tab, get, site, base, pages, prose}) {
  const found = [], live = new URL(site.live), cache = new Map(), queue = [...pages], seen = new Set(queue);
  const file = (at) => {
    if (!cache.has(at)) cache.set(at, (async () => {
      const page = at === '' || /(\/|\.html)$/.test(at), res = await get(base + at, page ? 'GET' : 'HEAD');
      return {ok: res.ok(), ...(page && res.ok() ? await tab.evaluate(read, {html: await res.text(), prose}) : {})};
    })());
    return cache.get(at);
  };
  const how = (at) => { const d = DATED.exec('/' + at); return d ? `{{ site.baseurl }}{% post_url ${d[1]}-${d[2]}-${d[3]}-${slashes(d[4])} %}` : `{{ site.baseurl }}/${slashes(at)}`; };
  const check = async (from, ref) => {
    const fail = (rule, value) => found.push({...broken(rule, ref.url, value), page: from || 'home'});
    let u;
    try { u = new URL(ref.url, site.live + from); } catch (e) { return fail('link-missing', "This isn't an address a browser can read"); }
    if (!/^https?:$/.test(u.protocol) || u.host !== live.host) return;
    if (!(u.pathname + '/').startsWith(site.base)) {
      const at = u.pathname.slice(1), there = (await file(at)).ok;
      /* A full address outside the base path is another project's site, unless this one has that page. */
      if (there || !/^(https?:)?\/\//i.test(ref.url)) fail('link-base', there ? `Leaves out ${site.base.slice(0, -1)}. Write ${how(at)}` : `Leaves out ${site.base.slice(0, -1)}, and this site has no such file either`);
      return;
    }
    const at = u.pathname.slice(site.base.length), target = await file(at);
    if (!target.ok) return fail('link-missing', 'Nothing in this build has that address. Fix it, or add the file');
    const here = DATED.exec('/' + from), there = DATED.exec('/' + at);
    if (ref.prose && here && there && there.slice(1, 4).join('') > here.slice(1, 4).join(''))
      fail('link-ahead', `Goes live ${there.slice(1, 4).join('-')}, after this post (${here.slice(1, 4).join('-')}). Take the link out, or name the later post without one`);
    const part = slashes(u.hash.slice(1).split(':~:')[0]);
    if (part && part !== 'top' && target.ids && !target.ids.includes(part)) fail('link-fragment', `That page has no #${part}. Use the id its heading has in the built page`);
    if (target.ids && ref.tag === 'a' && !seen.has(at)) { seen.add(at); queue.push(at); }
  };
  while (queue.length) await Promise.all(queue.splice(0, 8).map(async (from) => { for (const ref of (await file(from)).refs || []) await check(from, ref); }));
  return {found, pages: seen.size};
}

/* The feed readers and Substack use: it parses, and every address in it works from outside the site. */
async function feed({tab, get, site, base}) {
  const fail = (value) => ({...broken('feed', 'feed.xml', value), page: 'feed'});
  const res = await get(base + 'feed.xml', 'GET');
  if (!res.ok()) return [fail(`Answered ${res.status()}`)];
  const read = await tab.evaluate((xml) => {
    const doc = new DOMParser().parseFromString(xml, 'application/xml'), bad = doc.querySelector('parsererror');
    if (bad) return {error: 'Not valid XML: ' + bad.textContent.replace(/\s+/g, ' ').slice(0, 120)};
    return {entries: [...doc.querySelectorAll('entry')].map((e) => {
      const text = e.querySelector('content'), html = new DOMParser().parseFromString(text ? text.textContent : '', 'text/html');
      return {title: (e.querySelector('title') || {}).textContent || '', link: (e.querySelector('link') || {getAttribute: () => ''}).getAttribute('href') || '', dated: !!Date.parse((e.querySelector('published') || {}).textContent),
        /* A relative link in the text is fine if the entry says what it's relative to. */
        loose: text && /^https?:/.test(text.getAttribute('xml:base') || '') ? [] : [...html.querySelectorAll('[href], [src]')].map((x) => x.getAttribute('href') || x.getAttribute('src')).filter((u) => !/^([a-z][a-z\d+.-]*:|\/\/|#)/i.test(u))};
    })};
  }, await res.text());
  if (read.error) return [fail(read.error)];
  if (!read.entries.length) return [fail('Has no posts')];
  const found = [];
  for (const e of read.entries) {
    if (!e.link.startsWith(site.live)) found.push(fail(`"${e.title}" links to ${e.link || 'nothing'}, not a full address on this site`));
    else if (!(await get(base + e.link.slice(site.live.length), 'GET')).ok()) found.push(fail(`"${e.title}" links to a page that isn't there: ${e.link}`));
    if (!e.title.trim() || !e.dated) found.push(fail(`"${e.title}" has no ${e.dated ? 'title' : 'date'}`));
    if (e.loose.length) found.push(fail(`"${e.title}" has a link that only works on the site: ${e.loose[0]}`));
  }
  return found;
}

/* A missing address gets the site's own 404 page, with its styles, from any depth. */
async function notFound({tab, base}) {
  const fail = (value) => ({...broken('not-found', 'a missing address', value), page: '404'}), lost = [];
  const spy = (r) => { if (r.status() >= 400 && !r.request().isNavigationRequest() && r.url().startsWith(new URL(base).origin) && !r.url().endsWith('/favicon.ico')) lost.push(new URL(r.url()).pathname); };
  tab.on('response', spy);
  const res = await tab.goto(base + 'no-such-folder/no-such-page.html', {waitUntil: 'load'});
  tab.off('response', spy);
  if (res.status() !== 404) return [fail(`Answered ${res.status()}, not 404`)];
  const page = await tab.evaluate((home) => ({h1: !!document.querySelector('h1'), home: [...document.querySelectorAll('main a')].some((a) => a.href === home)}), base);
  return [...(page.h1 && page.home ? [] : [fail("Doesn't show this site's 404 page, with a link home")]), ...(lost.length ? [fail(`Its own files don't load: ${lost[0]}`)] : [])];
}

/* Click each menu link, and the newest post, the way a reader on a phone would. */
async function navigation({tab, base, rules}) {
  const S = rules.site, found = [];
  await tab.setViewportSize({width: 390, height: 844});
  await tab.goto(base);
  const menu = await tab.locator(S.menu_link).count();
  if (!menu) found.push({...broken('navigation', S.menu_link, 'The homepage has no menu'), page: 'home'});
  for (const [selector, n] of [...Array.from({length: menu}, (_, i) => [S.menu_link, i]), [`${S.top_post} ${S.top_link}`, 0]]) {
    await tab.goto(base);
    const link = tab.locator(selector).nth(n);
    if (!(await link.count())) continue;
    const {href, words} = await link.evaluate((a) => ({href: a.href, words: a.textContent.trim().slice(0, 60)}));
    try {
      const [res] = await Promise.all([tab.waitForResponse((r) => r.request().isNavigationRequest(), {timeout: 5000}), link.click({timeout: 5000})]);
      await tab.waitForLoadState('load');
      const at = await tab.evaluate((s) => ({url: location.href, h1: !!document.querySelector('h1'), current: [...document.querySelectorAll(s)].filter((a) => a.getAttribute('aria-current') === 'page').map((a) => a.href)}), S.menu_link);
      const wrong = !res.ok() ? `Answers ${res.status()}` : at.url !== href ? `Lands on ${at.url}` : !at.h1 ? 'Opens a page with no heading' : selector === S.menu_link && !at.current.includes(href) ? "The menu doesn't mark the page you're on" : '';
      if (wrong) found.push({...broken('navigation', `"${words}"`, wrong), page: 'home'});
    } catch (e) { found.push({...broken('navigation', `"${words}"`, "Clicking it doesn't open its page"), page: 'home'}); }
  }
  return found;
}

/* As a keyboard user: the first Tab lands on the skip link, Enter skips, and focus shows on everything that takes it.
   Focus moved by the script after a real key press is drawn as if by keyboard; a real Tab for each stop is slow. */
async function keyboard(tab, S) {
  const found = [];
  await tab.evaluate(() => { document.activeElement.blur(); scrollTo(0, 0); });
  await tab.keyboard.press('Tab');
  if (await tab.locator(S.skip_link).count()) {
    if (await tab.evaluate((s) => document.activeElement.matches(s), S.skip_link)) {
      await tab.keyboard.press('Enter');
      if (!(await tab.evaluate((s) => { const to = document.getElementById(document.querySelector(s).hash.slice(1)); return !!to && document.activeElement === to; }, S.skip_link))) found.push(broken('skip-link', S.skip_link, "Doesn't move focus to the writing"));
    } else found.push(broken('skip-link', S.skip_link, "Isn't the first stop"));
  }
  const lost = await tab.evaluate(() => [...document.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex="0"]')].flatMap((e) => {
    e.focus({preventScroll: true});
    if (document.activeElement !== e || !e.matches(':focus-visible')) return []; // hidden or disabled, so not a stop
    const s = getComputedStyle(e), r = e.getBoundingClientRect(), name = e.tagName.toLowerCase() + (e.classList.length ? '.' + e.classList[0] : '');
    const marked = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none', onscreen = r.width > 0 && r.height > 0 && r.right > 0 && r.left < innerWidth;
    return marked && onscreen ? [] : [{name, value: onscreen ? 'Nothing shows that it has focus' : 'Takes focus off the screen'}];
  }));
  return [...found, ...lost.map((f) => broken('focus', f.name, f.value))];
}

/* The list of sections on a phone: closed, opens on a tap, and an entry goes to its heading. */
async function sections(tab, S) {
  const toggle = tab.locator(`${S.sections} > summary`).first();
  if (!(await toggle.count()) || !(await toggle.isVisible())) return [];
  const open = () => tab.evaluate((s) => document.querySelector(s).open, S.sections), before = await open();
  try {
    await toggle.click({timeout: 3000});
    if ((await open()) === before) return [broken('sections', `${S.sections} > summary`, "A tap doesn't open or close the list")];
    if (before) await toggle.click({timeout: 3000});
    await tab.locator(`${S.sections} a`).last().click({timeout: 3000});
    const there = await tab.evaluate(() => { const to = document.getElementById(decodeURIComponent(location.hash.slice(1))); if (!to) return false; const r = to.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; });
    return there ? [] : [broken('sections', `${S.sections} a`, "The last entry doesn't go to its heading")];
  } catch (e) { return [broken('sections', S.sections, "Can't be tapped")]; }
}

/* Runs in the page, before anything is clicked. */
function works({rules, page, theme, live, newsletter}) {
  const S = rules.site, found = [];
  const fail = (rule, selector, value, level = 'error') => found.push({level, rule, selector, value, group: 'site'});
  const meta = (q) => ((document.querySelector(q) || {}).content || '').trim(), plain = (u) => { try { return decodeURI(u); } catch (e) { return u; } };

  if (!document.title.trim()) fail('page-title', 'title', 'Missing or empty');
  if (!meta('meta[name=description]')) fail('description', 'meta[name=description]', 'Missing or empty');
  const canonical = (document.querySelector('link[rel=canonical]') || {getAttribute: () => ''}).getAttribute('href') || '';
  if (plain(canonical) !== plain(live)) fail('canonical', 'link[rel=canonical]', canonical ? `Points at ${canonical}` : 'Missing');
  if (!meta('meta[property="og:image"]')) fail('social-image', 'meta[property="og:image"]', 'Missing', 'warning');

  const paper = [document.body, document.documentElement].map((e) => getComputedStyle(e).backgroundColor.match(/[\d.]+/g).map(Number)).find((c) => c.length < 4 || c[3] > 0) || [255, 255, 255];
  if (theme === 'dark' ? Math.max(...paper.slice(0, 3)) > 100 : Math.min(...paper.slice(0, 3)) < 155) fail('theme', 'page background', `rgb(${paper.slice(0, 3).join(', ')}) in ${theme} mode`);

  /* Code and tables: whatever doesn't fit can be scrolled to. */
  for (const e of document.querySelectorAll('.prose :is(pre, table)')) {
    const room = [];
    for (let p = e; p && p !== document.body; p = p.parentElement) if (p.scrollWidth > p.clientWidth + 1) room.push(p);
    const cut = room.find((p) => ['hidden', 'clip'].includes(getComputedStyle(p).overflowX)), scroller = room.find((p) => ['auto', 'scroll'].includes(getComputedStyle(p).overflowX));
    if (cut && !scroller) fail('cut-off', e.tagName.toLowerCase(), `${cut.scrollWidth - cut.clientWidth}px can't be reached`);
  }

  for (const v of document.querySelectorAll('video')) if (!v.controls && !(v.autoplay && v.muted)) fail('video', 'video', "Has no controls and doesn't start by itself");

  /* The sign-up form is read, never sent. */
  const form = document.querySelector(S.signup);
  if (!form && newsletter && page.kind === 'home') fail('signup', S.signup, 'The homepage has no sign-up form');
  if (form) {
    const wrong = (value) => fail('signup', S.signup, value), box = form.querySelector('input[type=email]'), to = `https://buttondown.com/api/emails/embed-subscribe/${newsletter}`;
    if (form.action !== to || form.method !== 'post') wrong(`Sends to ${form.method} ${form.action}, not post ${to}`);
    if (!box || box.name !== 'email' || !box.required) wrong('Needs a required email box named "email"');
    else {
      if (![...box.labels].some((l) => l.textContent.trim())) wrong('The email box has no label');
      const typed = box.value, takes = (v) => { box.value = v; return box.checkValidity(); };
      if (takes('') || takes('not an address') || !takes('name@example.com')) wrong("Doesn't tell a good address from a bad one");
      box.value = typed;
    }
    if (!form.querySelector('button[type=submit], button:not([type]), input[type=submit]')) wrong('Has no button to send it');
  }
  return found;
}

module.exports = {links, feed, notFound, navigation, keyboard, sections, works};
