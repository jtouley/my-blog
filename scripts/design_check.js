#!/usr/bin/env node
/* Opens the site in Chromium and reports what's broken (errors, exit 1) and what to look at (warnings).

     node scripts/design_check.js <built folder or address> [post ...] [--all] [--changed list] [--only] [--out _design]

   Pages: home, about, 404, the newest three posts, and any post named (its file, part of its URL, or a path).
   Every page is opened at three widths in light, dark and forced colours, and every rule reads computed styles. Links,
   the feed, the menu and the 404 page are checked once for the whole site (site_checks.js).
   --changed names a file with a pull request's changed files, separated by NUL and named from the
   current folder. Its posts are opened too, and breakage
   in what it didn't touch is listed without failing it. --only opens those posts and no other page: use it on a build
   with future posts, whose homepage isn't what readers see.
   A warning is a reason to look, not a verdict. Thresholds, selectors and accepted exceptions: design_rules.json.
   Needs the playwright and axe-core packages. Exit 0: no errors. 1: errors. 2: the check couldn't run. */
'use strict';
const fs = require('fs');
const http = require('http');
const path = require('path');
const checks = require('./site_checks.js');

const ROOT = path.resolve(__dirname, '..');
const RULES = JSON.parse(fs.readFileSync(path.join(__dirname, 'design_rules.json'), 'utf8'));
const THEMES = ['light', 'dark', 'forced'];
const TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json',
  '.xml': 'application/xml', '.svg': 'image/svg+xml', '.png': 'image/png', '.gif': 'image/gif', '.jpg': 'image/jpeg',
  '.webp': 'image/webp', '.mp4': 'video/mp4', '.woff2': 'font/woff2', '.txt': 'text/plain'};

class Unusable extends Error {}

function load(name) {
  try { return require(name); } catch (e) {
    if (e.code !== 'MODULE_NOT_FOUND') throw e;
    throw new Unusable(`The ${name} package isn't installed where Node looks for it (NODE_PATH, or a node_modules above scripts/).`);
  }
}

function options(argv) {
  const o = {target: null, posts: [], all: false, only: false, changed: null, out: '_design'};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--all') o.all = true;
    else if (a === '--only') o.only = true;
    else if (a === '--changed') { o.changed = argv[++i]; if (!o.changed) throw new Unusable('--changed needs a file'); }
    else if (a === '--out') { o.out = argv[++i]; if (!o.out) throw new Unusable('--out needs a folder'); }
    else if (a.startsWith('--')) throw new Unusable(`Unknown option ${a}`);
    else if (!o.target) o.target = a;
    else o.posts.push(a);
  }
  if (!o.target) throw new Unusable('Usage: node scripts/design_check.js <built folder or address> [post ...] [--all] [--changed list] [--only] [--out folder]');
  return o;
}

/* The site's address, from _config.yml: posts use full URLs for their own images, and those must come from the build. */
function siteAddress() {
  const text = fs.readFileSync(path.join(ROOT, '_config.yml'), 'utf8');
  const get = (key) => (text.match(new RegExp(`^${key}:\\s*["']?([^"'#\\s]*)`, 'm')) || [])[1] || '';
  return {base: get('baseurl').replace(/\/$/, '') + '/', live: get('url') + get('baseurl').replace(/\/$/, '') + '/', newsletter: get('newsletter')};
}

function serve(folder, base) {
  const root = fs.realpathSync(folder);
  const server = http.createServer((req, res) => {
    let file;
    try {
      const url = decodeURIComponent(new URL(req.url, 'http://x').pathname);
      if (!url.startsWith(base)) throw new Error('outside the site, as on the live one');
      file = path.join(root, url.slice(base.length));
      if (file !== root && !file.startsWith(root + path.sep)) throw new Error('outside the site');
      if (fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
      const size = fs.statSync(file).size;
      const range = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range || '');
      const head = {'content-type': TYPES[path.extname(file)] || 'application/octet-stream', 'accept-ranges': 'bytes'};
      if (range && +range[1] < size) {
        const start = +range[1], end = Math.min(range[2] ? +range[2] : size - 1, size - 1);
        res.writeHead(206, {...head, 'content-length': end - start + 1, 'content-range': `bytes ${start}-${end}/${size}`});
        fs.createReadStream(file, {start, end}).pipe(res);
      } else {
        res.writeHead(200, {...head, 'content-length': size});
        fs.createReadStream(file).pipe(res);
      }
    } catch (e) {
      const page = path.join(root, '404.html');
      res.writeHead(404, {'content-type': TYPES['.html']}).end(fs.existsSync(page) ? fs.readFileSync(page) : 'not found');
    }
  });
  return new Promise((done) => server.listen(0, '127.0.0.1', () => done(server)));
}

/* Runs in the page. Returns warnings, and the errors only the page can see. Nothing here reads a stylesheet. */
function measure({rules, page, theme}) {
  const L = rules.limits, S = rules.site, found = [];
  const all = [...document.body.querySelectorAll('*')].filter((e) => !['SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT'].includes(e.tagName));
  const css = new Map(), style = (e) => css.get(e) || css.set(e, getComputedStyle(e)).get(e);
  const seen = new Map(), shown = (e) => {
    if (!seen.has(e)) { const r = e.getBoundingClientRect(); seen.set(e, r.width > 0 && r.height > 0 && r.right > 0 && e.checkVisibility({visibilityProperty: true})); }
    return seen.get(e);
  };
  const text = (e) => (e.innerText ?? e.textContent ?? '').replace(/\s+/g, ' ').trim();
  const own = (e) => [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data).join(' ').replace(/\s+/g, ' ').trim();
  const one = (e) => e.tagName.toLowerCase() + (e.classList.length ? '.' + [...e.classList].map((c) => CSS.escape(c)).join('.') : '');
  const name = (e) => {
    const parts = [one(e)];
    for (let p = e.parentElement; p && p !== document.body && parts.length < 3; p = p.parentElement)
      if (p.classList.length || ['HEADER', 'FOOTER', 'MAIN', 'NAV'].includes(p.tagName) || p === e.parentElement) parts.unshift(one(p));
    return parts.join(' ');
  };
  const short = (s) => (s.length > 60 ? s.slice(0, 57) + '...' : s);
  const pseudo = (e, which) => { const s = getComputedStyle(e, which); return ['none', 'normal'].includes(s.content) ? null : s; };
  const skins = (e) => [['', style(e)], ['::before', pseudo(e, '::before')], ['::after', pseudo(e, '::after')]].filter((x) => x[1]);

  /* Any colour syntax, read back as channels from a canvas. */
  const pen = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d', {willReadFrequently: true});
  const colours = new Map();
  const rgb = (c) => {
    if (!colours.has(c)) { pen.clearRect(0, 0, 1, 1); pen.fillStyle = '#000'; pen.fillStyle = c; pen.fillRect(0, 0, 1, 1); colours.set(c, [...pen.getImageData(0, 0, 1, 1).data]); }
    return colours.get(c);
  };
  const spread = (c) => Math.max(c[0], c[1], c[2]) - Math.min(c[0], c[1], c[2]);
  const hex = (c) => '#' + c.slice(0, 3).map((v) => v.toString(16).padStart(2, '0')).join('');
  const solid = (c) => c[3] > 200;

  /* A finding belongs to the post when its own text causes it; anything the stylesheet does belongs to the site. */
  const inPost = (e) => page.kind === 'post' && !!e.closest(S.post_text);
  const styledByPost = (e) => { const p = e.closest('.prose'); return page.kind === 'post' && !!p && (!!e.closest('[style]') || !!p.querySelector('style')); };
  const flag = (rule, e, value, fromText) => found.push({level: 'warning', rule, selector: typeof e === 'string' ? e : name(e), value,
    group: typeof e !== 'string' && (fromText ? inPost(e) : styledByPost(e)) ? 'post' : 'site',
    excepted: typeof e === 'string' ? undefined : (rules.exceptions.find((x) => x.rule === rule && e.closest(x.selector)) || {}).why});
  const fail = (rule, e, value) => found.push({level: 'error', rule, selector: typeof e === 'string' ? e : name(e), value, group: 'site'});

  /* Breakage */
  const wide = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  if (wide > 1) {
    const scrolls = (e) => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) if (style(p).overflowX !== 'visible') return true; return false; };
    const out = all.filter((e) => shown(e) && e.getBoundingClientRect().right > document.documentElement.clientWidth + 1 && !scrolls(e));
    fail('overflow', out.at(-1) || 'html', `${wide}px wider than the screen`);
  }
  for (const img of document.images) if (!img.alt.trim() && !['presentation', 'none'].includes(img.getAttribute('role')) && !img.closest('[aria-hidden=true]')) fail('image-alt', img, short(img.src.split('/').pop()));
  const tops = page.kind === 'home' ? [...document.querySelectorAll(S.top_post)].slice(0, 3) : [];
  const kinds = tops.map((post) => {
    const picture = post.querySelector(S.picture), title = short(text(post.querySelector(S.top_link) || post));
    if (!picture || !shown(picture)) { fail('no-picture', post, picture ? `Hidden: ${title}` : title); return null; }
    const known = Object.keys(S.picture_kinds).find((k) => post.querySelector(S.picture_kinds[k]));
    return {title, picture, kind: known || 'other: ' + [...picture.querySelectorAll('*')].map(one).filter((v, i, a) => a.indexOf(v) === i).slice(0, 6).join(' ')};
  });

  /* Forced colours drop backgrounds, so a mark drawn with one can vanish. The other rules don't apply there. */
  if (theme === 'forced') {
    const canvas = rgb(style(document.body).backgroundColor);
    for (const pic of document.querySelectorAll('figure')) {
      const marks = [...pic.querySelectorAll('*')].filter((e) => !e.childNodes.length && !['IMG', 'BR', 'VIDEO', 'CANVAS'].includes(e.tagName) && !e.closest('svg') && shown(e));
      const lost = marks.filter((e) => { const b = rgb(style(e).backgroundColor); return (!solid(b) || hex(b) === hex(canvas)) && !['Top', 'Left', 'Right', 'Bottom'].some((s) => parseFloat(style(e)[`border${s}Width`]) > 0); });
      if (lost.length) flag('forced-colors-mark', lost[0], `${lost.length} of ${marks.length} marks`);
    }
    return found;
  }

  kinds.forEach((k, i) => { const twin = k && kinds.slice(0, i).find((o) => o && o.kind === k.kind); if (twin) flag('same-picture', k.picture, `${k.kind}: "${k.title}" and "${twin.title}"`); });

  /* Paper and ink. The page's own background can sit on body or html. */
  const screenArea = innerWidth * innerHeight;
  const paperOf = [document.body, document.documentElement].find((e) => solid(rgb(getComputedStyle(e).backgroundColor)));
  for (const e of [paperOf, ...all].filter(Boolean)) {
    const c = rgb(getComputedStyle(e).backgroundColor);
    if (!solid(c)) continue;
    const r = e.getBoundingClientRect();
    if (e !== paperOf && (!shown(e) || r.width * r.height < screenArea * L.paper_min_share)) continue;
    const who = e === paperOf ? 'page background' : e;
    if (Math.min(...c.slice(0, 3)) > 200) { if (spread(c) > L.paper_spread) flag('tinted-paper', who, `${hex(c)}, spread ${spread(c)}`); }
    else if (Math.max(...c.slice(0, 3)) < 70 && (spread(c) > L.ink_spread || (Math.max(...c.slice(0, 3)) > 0 && Math.max(...c.slice(0, 3)) <= L.near_black))) flag('tinted-black', who, `background ${hex(c)}`);
  }
  const inks = new Set();
  for (const e of all) {
    if (!own(e) || !shown(e)) continue;
    const c = rgb(style(e).color), top = Math.max(c[0], c[1], c[2]);
    if (solid(c) && top > 0 && top < 70 && (spread(c) > L.ink_spread || top <= L.near_black) && !inks.has(hex(c))) { inks.add(hex(c)); flag('tinted-black', e, `text ${hex(c)}`); }
  }

  const headings = 'h1, h2, h3, h4, h5, h6';
  const sides = ['Top', 'Right', 'Bottom', 'Left'];
  const big = parseFloat(getComputedStyle(document.body).fontSize) * L.big_number_ratio;
  const isLine = (e, s) => parseFloat(s) > 0 && parseFloat(s) <= L.hairline_max_thickness && e.getBoundingClientRect().width >= L.hairline_min_width;
  const lines = {site: [], post: []}, numbered = [], hovers = [], cards = new Map();
  const beforeHeading = (e) => { const n = e.nextElementSibling; return !!n && (n.matches(headings) || !!n.querySelector(':scope > :is(h1, h2, h3, h4, h5, h6):first-child')); };

  for (const e of all) {
    if (!shown(e) || e.parentElement.closest('svg')) continue;
    const s = style(e), words = own(e), r = e.getBoundingClientRect(), heading = e.matches(headings), code = !!e.closest('code, pre, kbd, samp');

    /* Colour is for evidence. */
    if (!e.closest(S.evidence)) {
      const uses = [];
      for (const [which, k] of skins(e)) {
        const loud = (label, c) => { const v = rgb(c); if (v[3] > 25 && spread(v) > L.accent_spread) uses.push(`${which} ${label} ${hex(v)}`.trim()); };
        if (which || words) { loud('text', k.color); if (k.textDecorationLine !== 'none' && k.textDecorationColor !== k.color) loud('underline', k.textDecorationColor); }
        loud('background', k.backgroundColor);
        for (const side of sides) if (parseFloat(k[`border${side}Width`]) > 0) loud('border', k[`border${side}Color`]);
        if (k.outlineStyle !== 'none') loud('outline', k.outlineColor);
      }
      if (e.tagName === 'svg') for (const shape of e.querySelectorAll('*')) for (const p of ['fill', 'stroke']) { const v = getComputedStyle(shape)[p]; if (/^(rgb|color|okl|lab|lch)/.test(v) && rgb(v)[3] > 25 && spread(rgb(v)) > L.accent_spread) uses.push(`${p} ${hex(rgb(v))}`); }
      if (uses.length) flag('accent-not-evidence', e, [...new Set(uses)].join(', '));
    }
    for (const [which, k] of skins(e)) if (/gradient\(/.test(k.backgroundImage + k.borderImageSource + k.maskImage)) flag('gradient', e, which + short((k.backgroundImage + k.borderImageSource + k.maskImage).match(/[\w-]*gradient\(.*/)[0]));

    /* Labels, dots, arrows, numbers and emoji */
    if (words && !code) {
      const full = text(e), typed = words.replace(/[^\p{L}]/gu, ''), shout = typed.length >= 5 && typed === typed.toUpperCase() && typed !== typed.toLowerCase();
      const upper = s.textTransform === 'uppercase' && typed.length > 1;
      const track = (parseFloat(s.letterSpacing) || 0) / parseFloat(s.fontSize);
      if (full.length <= L.eyebrow_max_chars && (upper || (shout && (words.includes(' ') || track >= L.eyebrow_min_tracking_em))) && (track >= L.eyebrow_min_tracking_em || heading || beforeHeading(e)))
        flag('eyebrow', e, `"${short(full)}", tracking ${track.toFixed(2)}em`, !upper);
      if (/[·•‧∙]/.test(words) && full.length <= L.dot_max_chars) flag('middle-dot', e, `"${short(full)}"`, true);
      if (/^\s*(0\d(?![\d:.])|\d{1,2}[.)]\s)/.test(heading ? full : words) && !e.closest('table, li, time, figure') && (heading || words.length <= 4 || /^0\d\s*\W/.test(words))) numbered.push(e);
      if (/^[^\p{L}\d]*\d[\d.,:/]*\s?\p{L}{0,2}[^\p{L}\d]*$/u.test(words) && parseFloat(s.fontSize) >= big) flag('big-number', e, `"${short(words)}" at ${Math.round(parseFloat(s.fontSize))}px`);
    }
    for (const [which, k] of skins(e)) if (which && !code) {
      if (/[·•‧∙]/.test(k.content) && !e.matches('li')) flag('middle-dot', e, `${which} ${k.content}`);
      if (/decimal-leading-zero/.test(k.content)) numbered.push(e);
      if (/[→↗➜➔»›⟶]/.test(k.content) && e.closest('a, button')) flag('arrow-link', e, `${which} ${k.content}`);
    }
    if (e.matches('a, button, [role=button]') && /[→↗➜➔»›⟶]\s*$|^\s*[→↗➜➔»›⟶]/.test(text(e))) flag('arrow-link', e, `"${short(text(e))}"`, true);
    if ((heading || e.matches('nav a, ' + S.older_link)) && !e.closest('.toc') && /\p{Emoji_Presentation}|\p{Extended_Pictographic}\uFE0F/u.test(text(e))) flag('emoji-heading', e, `"${short(text(e))}"`, true);

    /* Boxes and lines */
    const w = sides.map((side) => (s[`border${side}Style`] === 'none' || !rgb(s[`border${side}Color`])[3] ? 0 : parseFloat(s[`border${side}Width`])));
    if (!e.matches('img, video, pre, code, input, button, textarea, select') && parseFloat(s.borderTopLeftRadius) >= L.card_min_radius && r.width >= L.card_min_width && r.height >= L.card_min_height) {
      if (s.boxShadow !== 'none') flag('card', e, `radius ${s.borderTopLeftRadius}, shadow ${short(s.boxShadow)}`);
      else if (Math.max(...w) > 0 || rgb(s.backgroundColor)[3]) { const key = name(e); cards.set(key, [...(cards.get(key) || []), e]); }
    }
    sides.forEach((side, i) => { const rest = Math.max(...w.filter((_, j) => j !== i)), c = rgb(s[`border${side}Color`]); if (w[i] >= rest + L.side_border_min && spread(c) > L.accent_spread) flag('side-border', e, `${side.toLowerCase()} ${w[i]}px ${hex(c)}`); });
    if (!e.closest('table, body > header, body > footer, svg')) {
      const open = !w[1] && !w[3], filled = r.height <= L.hairline_max_thickness && rgb(s.backgroundColor)[3] > 25;
      const n = open ? isLine(e, w[0]) + isLine(e, w[2]) : 0;
      if (n || (filled && r.width >= L.hairline_min_width)) lines[e.tagName === 'HR' && inPost(e) ? 'post' : 'site'].push(...Array(n || 1).fill(e));
    }

    /* Motion */
    if (s.animationName !== 'none') flag('animation', e, `animation ${s.animationName}`);
    const moves = s.transitionProperty.split(', ').map((p, i, a) => [p, parseFloat(s.transitionDuration.split(', ')[i % s.transitionDuration.split(', ').length])]).filter(([p, d]) => d > 0);
    if (parseFloat(s.opacity) < 1 && moves.some(([p]) => ['opacity', 'all'].includes(p))) flag('animation', e, `waits at opacity ${s.opacity} to fade in`);
    else if (moves.some(([p]) => ['transform', 'translate', 'scale', 'box-shadow', 'all'].includes(p))) hovers.push(e);

    /* Type */
    if (heading) {
      const whole = text(e);
      for (const part of e.querySelectorAll('em, i, b, strong, span, mark, u')) {
        const p = style(part), bit = text(part);
        if (!bit || bit.length >= whole.length || part.closest('code') || !shown(part)) continue;
        const how = [p.color !== s.color && 'colour', p.fontStyle !== s.fontStyle && 'italic', p.fontFamily !== s.fontFamily && 'typeface', rgb(p.backgroundColor)[3] && 'highlight', p.backgroundImage !== 'none' && 'fill', p.textDecorationLine !== 'none' && 'underline', p.fontWeight !== s.fontWeight && 'weight'].filter(Boolean);
        if (how.length) flag('accented-word', part, `"${short(bit)}" by ${how.join(', ')}`, !part.classList.length);
      }
    }
    if (words) {
      const face = s.fontFamily.split(',')[0].replace(/["']/g, '').trim(), mono = rules.fonts.mono.includes(face), fine = heading ? rules.fonts.headings : rules.fonts.text;
      if (mono ? !e.closest(rules.fonts.mono_allowed) : !fine.includes(face)) flag('font', e, face + (heading ? ' on a heading' : ''));
    }
  }

  for (const [key, set] of cards) if (set.length >= L.card_repeat) flag('card', set[0], `${set.length} alike, radius ${style(set[0]).borderTopLeftRadius}`);
  if (hovers.length >= L.hover_repeat) flag('animation', hovers[0], `${hovers.length} elements move or lift on a transition`);
  if (numbered.length >= L.numbered_repeat) flag('numbered-marker', numbered[0], `${numbered.length}, starting "${short(text(numbered[0]))}"`, true);
  for (const group of ['site', 'post']) if (lines[group].length > L.hairlines_allowed) flag('hairline', lines[group][0], `${lines[group].length} on the page`, group === 'post');
  if (page.kind === 'post') {
    const first = document.querySelector('.prose > *'), pic = first && first.matches('img, a, p, div, figure') && (first.matches('img') ? first : first.querySelector('img'));
    const words = pic && text(first).length - [...first.querySelectorAll('figcaption')].reduce((n, c) => n + text(c).length, 0);
    if (pic && !words) flag('cover-image', pic, short(pic.src.split('/').pop()), true);
  }
  return found;
}

/* The built pages, as paths under the base. The HTML that pictures were drawn from isn't a page. */
function built(folder) {
  return fs.readdirSync(folder, {recursive: true}).map((f) => f.split(path.sep).join('/')).filter((f) => f.endsWith('.html') && !f.startsWith('assets/')).map((f) => encodeURI(f.replace(/(^|\/)index\.html$/, '$1')));
}

/* Where Jekyll put a post, or null if this build left it out. */
function pageOf(post, pages) {
  const [, y, m, d, name] = /^(\d{4})-(\d\d)-(\d\d)-(.+)\.\w+$/.exec(path.basename(post)) || [];
  if (!name) return null;
  const slug = name.replace(/[^\p{M}\p{L}\p{Nd}._~!$&'()+,;=@]+/gu, '-').replace(/^-|-$/g, ''), decoded = pages.map(decodeURI);
  const at = [`/${y}/${m}/${d}/${slug}.html`, `/${slug}.html`].map((end) => decoded.findIndex((p) => ('/' + p).endsWith(end))).find((i) => i >= 0);
  return at === undefined ? null : pages[at];
}

/* What a pull request changed. Its posts, wherever they are in this build, and whether it touched the site around them. */
function changes(file, pages) {
  const names = fs.readFileSync(file, 'utf8').split('\0').filter(Boolean), posts = names.filter((n) => /^_posts\/.*\.(md|markdown|html)$/.test(n) && fs.existsSync(n));
  const left = posts.filter((n) => !pageOf(n, pages)), hidden = (n) => /^---\s[\s\S]*?^published:\s*false\s*$[\s\S]*?^---/m.test(fs.readFileSync(n, 'utf8'));
  return {posts: posts.map((n) => pageOf(n, pages)).filter(Boolean), missing: left.filter((n) => !hidden(n)),
    site: names.some((n) => !/^(_posts\/|docs\/|assets\/images\/|\.claude\/|[^/]+\.md$)/.test(n)),
    look: names.some((n) => /^(_layouts\/|_includes\/|_config\.yml$|index\.)/.test(n))};
}

async function pool(jobs, size, run) {
  const queue = [...jobs];
  await Promise.all(Array.from({length: Math.min(size, queue.length)}, async () => { while (queue.length) await run(queue.shift()); }));
}

/* One finding per rule, selector and measured value, with the pages, widths and themes it was seen in. */
function merge(raw) {
  const rows = new Map();
  for (const {page, width, theme, ...f} of raw) {
    const key = JSON.stringify([f.level, f.group, f.rule, f.selector, f.value, f.elsewhere]);
    if (!rows.has(key)) rows.set(key, {...f, pages: new Set(), widths: new Set(), themes: new Set()});
    const row = rows.get(key);
    row.pages.add(page);
    if (width) { row.widths.add(width); row.themes.add(theme); }
  }
  const order = Object.keys(RULES.rules);
  return [...rows.values()].map((f) => ({...f, pages: [...f.pages].sort(), widths: [...f.widths].sort((a, b) => a - b), themes: THEMES.filter((t) => f.themes.has(t))}))
    .sort((a, b) => order.indexOf(a.rule) - order.indexOf(b.rule) || a.selector.localeCompare(b.selector) || a.value.localeCompare(b.value));
}

/* Page text ends up in a public job summary: keep it one line, in code, with nothing that closes the cell. */
const cell = (s) => '`' + String(s).replace(/[`|\r\n<>]/g, ' ').slice(0, 260) + '`';
const shortPage = (p) => p.replace(/\.html$/, '').replace(/\/$/, '').split('/').pop().slice(0, 60);

function report(findings, info) {
  const errors = findings.filter((f) => f.level === 'error' && !f.elsewhere), elsewhere = findings.filter((f) => f.elsewhere), warnings = findings.filter((f) => f.level === 'warning' && !f.excepted);
  const table = (rows) => ['| Rule | Selector | Measured | Pages | Seen at |', '|---|---|---|---|---|',
    ...[...new Set(rows.map((f) => f.rule))].flatMap((rule) => {
      const mine = rows.filter((f) => f.rule === rule), most = mine[0].level === 'error' ? mine.length : RULES.check.rows_per_rule;
      const few = (pages) => (mine[0].level === 'error' ? pages : pages.slice(0, 2)), lines = mine.slice(0, most).map((f) => `| ${rule} | ${cell(f.selector)} | ${cell(f.value)} | ${few(f.pages).map((p) => cell(shortPage(p))).join(', ')}${f.pages.length > few(f.pages).length ? ` and ${f.pages.length - 2} more` : ''} | ${f.widths.length ? `${f.widths.join(', ')}; ${f.themes.join(', ')}` : 'every view'} |`);
      return mine.length > most ? [...lines, `| ${rule} | ${mine.length - most} more in findings.json | | | |`] : lines;
    })].join('\n');
  const section = (title, rows, note) => {
    const names = [...new Set(rows.map((f) => f.rule))];
    return [`## ${title} (${rows.length})`, '', note, '', rows.length ? names.map((r) => `- **${r}**: ${RULES.rules[r]}`).join('\n') + '\n\n' + table(rows) : 'None.', ''].join('\n');
  };
  const excepted = [...new Set(findings.filter((f) => f.excepted).map((f) => `- **${f.rule}** on ${cell(f.selector)}: ${f.excepted}`))];
  return ['# ' + info.title, '', `${info.pages} pages, ${info.views} views, ${info.seconds} seconds. ${info.linked} pages' links. Errors: ${errors.length}. Warnings: ${warnings.length}.`, '',
    section('Errors', errors, 'Something is broken. These fail the check.'),
    ...(elsewhere.length ? [section('Broken, but not by this pull request', elsewhere, "These were there before, so they don't fail this check. They still need fixing.")] : []),
    section('Site', warnings.filter((f) => f.group === 'site'), 'From the layouts and the stylesheet. Each one is a reason to look: say whether it is a default or a choice, and why.'),
    section('Post content', warnings.filter((f) => f.group === 'post'), "From a post's own text or pictures, so a change to the site didn't cause it."),
    '## Accepted on purpose', '', excepted.join('\n') || 'None.', ''].join('\n');
}

async function main() {
  const started = Date.now(), opt = options(process.argv.slice(2)), {chromium} = load('playwright');
  load('axe-core');
  const axe = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
  const site = siteAddress(), url = /^https?:\/\//.test(opt.target);
  if (!url && !fs.existsSync(path.join(opt.target, 'index.html'))) throw new Unusable(`No index.html in ${opt.target}. Build the site first.`);
  const server = url ? null : await serve(opt.target, site.base);
  const base = url ? opt.target.replace(/\/?$/, '/') : `http://127.0.0.1:${server.address().port}${site.base}`;
  const browser = await chromium.launch();
  try {
    const raw = [], contexts = {};
    for (const theme of THEMES) {
      const c = contexts[theme] = await browser.newContext({colorScheme: theme === 'dark' ? 'dark' : 'light', forcedColors: theme === 'forced' ? 'active' : 'none'});
      /* Nothing leaves the site: its own full URLs come from this build, and other hosts are left out. */
      await c.route((u) => !u.href.startsWith(new URL(base).origin + '/') && u.protocol.startsWith('http'), (route) => {
        const u = route.request().url();
        return u.startsWith(site.live) ? route.fulfill({status: 302, headers: {location: base + u.slice(site.live.length), 'access-control-allow-origin': '*'}}) : route.abort('blockedbyclient');
      });
    }

    const home = await contexts.light.newPage();
    const answer = await home.goto(base).catch((e) => { throw new Unusable(`Can't open ${base}: ${e.message.split('\n')[0]}`); });
    if (!answer.ok()) throw new Unusable(`${base} answered ${answer.status()}`);
    const listed = await home.evaluate(({top_post, top_link, older_link}) => [...new Set([...document.querySelectorAll(`${top_post} :is(${top_link}), ${older_link}`)].map((a) => a.href))], RULES.site);
    const everything = url ? ['', 'about/', '404.html'] : built(opt.target);
    const pr = opt.changed ? changes(opt.changed, everything) : null;
    if (opt.only && pr && pr.missing.length) throw new Unusable(`Jekyll left out ${pr.missing.join(', ')}. Check the file name (YYYY-MM-DD-title.md) and the front matter.`);
    const wanted = new Set(opt.only ? [] : opt.all ? listed : listed.slice(0, RULES.check.newest_posts));
    for (const p of opt.posts) {
      const slug = path.basename(p).replace(/^\d{4}-\d\d-\d\d-/, '').replace(/\.(md|markdown|html)$/, '');
      const hit = listed.find((u) => u.includes(`/${slug}.html`)) || (/\.html$/.test(p) ? new URL(p.replace(/^\//, ''), base).href : listed.find((u) => u.includes(slug)));
      if (!hit) throw new Unusable(`No post matches ${p}. Posts dated in the future aren't in a normal build.`);
      wanted.add(hit);
    }
    const mineToFix = new Set((pr ? pr.posts : []).map((p) => base + p));
    for (const u of mineToFix) wanted.add(u);
    const pages = opt.only ? [] : [{kind: 'home', url: base}];
    for (const extra of opt.only ? [] : ['about/', '404.html']) if ((await home.request.get(base + extra)).ok()) pages.push({kind: 'page', url: base + extra});
    for (const u of wanted) pages.push({kind: 'post', url: u});
    /* A pull request answers for the posts it changed, for the homepage if it changed one that's on it, and for every
       page if it changed the site itself. A post that never had a picture fails only a change to the homepage's design:
       posts bring their own picture and styles, and one post's pull request can't answer for another's. */
    const elsewhere = (f, at) => f.level === 'error' && !!pr && (f.rule === 'no-picture' && !f.value.startsWith('Hidden') ? !pr.look : !pr.site && !mineToFix.has(at) && !(at === base && mineToFix.size));
    const tool = {tab: home, base, site, rules: RULES, prose: '.prose', pages: everything, get: (u, method) => home.request.fetch(u, {method})};
    const linked = await checks.links(tool);
    for (const f of [...linked.found, ...await checks.feed(tool), ...(opt.only ? [] : [...await checks.notFound(tool), ...await checks.navigation(tool)])]) raw.push(f);
    await home.close();

    /* Clear only what an earlier run wrote. */
    const shots = path.join(opt.out, 'screenshots');
    fs.rmSync(shots, {recursive: true, force: true});
    fs.mkdirSync(shots, {recursive: true});
    const jobs = pages.flatMap((page) => THEMES.flatMap((theme) => RULES.check.widths.map((width) => ({page, theme, width}))));
    await pool(jobs, RULES.check.pages_at_once, async ({page, theme, width}) => {
      const label = page.url === base ? 'home' : decodeURIComponent(page.url.slice(base.length)), tab = await contexts[theme].newPage();
      const add = (f) => {
        if (url && f.rule === 'no-picture') f = {...f, level: 'warning'}; // a house rule, not something a reader finds broken
        raw.push({...f, ...(elsewhere(f, page.url) ? {elsewhere: true} : {}), page: label, width, theme});
      };
      const broken = (rule, selector, value) => add({level: 'error', rule, selector, value, group: 'site'});
      const mine = (u) => u.startsWith(new URL(base).origin) && !u.endsWith('/favicon.ico');
      tab.on('pageerror', (e) => broken('script-error', 'script', e.message.split('\n')[0]));
      tab.on('console', (m) => { if (m.type() === 'error' && !/^Failed to load resource/.test(m.text())) broken('script-error', 'console', m.text().split('\n')[0]); });
      const weights = new Map();
      tab.on('response', (r) => { if (r.ok() && mine(r.url())) weights.set(r.url(), +r.headers()['content-length'] || 0); });
      tab.on('response', (r) => { if (r.status() >= 400 && mine(r.url()) && r.url() !== page.url) broken('missing-asset', r.request().resourceType(), `${r.status()} ${new URL(r.url()).pathname}`); });
      tab.on('requestfailed', (r) => { if (mine(r.url()) && r.failure().errorText !== 'net::ERR_ABORTED') broken('missing-asset', r.resourceType(), `${r.failure().errorText} ${new URL(r.url()).pathname}`); });
      await tab.setViewportSize({width, height: 900});
      const res = await tab.goto(page.url, {waitUntil: 'load'});
      if (!res.ok()) throw new Unusable(`${page.url} answered ${res.status()}`);
      await tab.evaluate(() => document.fonts.ready.then(() => {}));
      for (const f of await tab.evaluate(measure, {rules: RULES, page, theme})) add(f);
      if (theme !== 'forced') for (const f of await tab.evaluate(checks.works, {rules: RULES, page, theme, live: site.live + page.url.slice(base.length), newsletter: site.newsletter})) add(f);
      if (theme === 'light') {
        const heavy = [...weights.values()].reduce((a, b) => a + b, 0) / 1024, [most] = [...weights].sort((a, b) => b[1] - a[1])[0] || [''];
        if (heavy > RULES.limits.page_weight_kb) add({level: 'warning', rule: 'page-weight', selector: new URL(most).pathname.split('/').pop(), value: `${(heavy / 1024).toFixed(1)} MB in all; this is the largest file`, group: page.kind === 'post' ? 'post' : 'site'});
        const shift = await tab.evaluate(() => new Promise((done) => { let sum = 0; new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) sum += e.value; }).observe({type: 'layout-shift', buffered: true}); setTimeout(() => done(sum), 100); }));
        if (shift > RULES.limits.layout_shift) add({level: 'warning', rule: 'layout-shift', selector: 'page', value: shift.toFixed(2), group: page.kind === 'post' ? 'post' : 'site'});
      }

      if (theme === 'forced' ? page.kind === 'home' && width === 1280 : RULES.check.screenshot_widths.includes(width)) {
        const file = `${shortPage(label)}-${width}-${theme}.png`;
        const height = Math.min(await tab.evaluate(() => document.documentElement.scrollHeight), RULES.check.screenshot_max_height);
        await tab.setViewportSize({width, height});
        await tab.screenshot({path: path.join(shots, file)});
      }
      if (theme !== 'forced' && RULES.check.axe_widths.includes(width)) {
        await tab.evaluate(axe);
        const violations = await tab.evaluate((content) => axe.run(document, {resultTypes: ['violations']}).then((r) => r.violations.map((v) => ({id: v.id, impact: v.impact, count: v.nodes.length, target: v.nodes[0].target.flat().join(' '), inText: v.nodes.every((n) => { try { return !!document.querySelector(n.target[0]).closest(content); } catch (e) { return false; } })}))), RULES.site.post_text);
        for (const v of violations) add({level: ['serious', 'critical'].includes(v.impact) ? 'error' : 'warning', rule: 'axe', selector: v.target, value: `${v.id} (${v.impact}), ${v.count} place${v.count > 1 ? 's' : ''}`, group: page.kind === 'post' && v.inText ? 'post' : 'site'});
      }
      /* Last, because these change the page. */
      if (theme === 'light' && width === 390 && page.kind === 'post') for (const f of await checks.sections(tab, RULES.site)) add(f);
      if (theme === 'light' && width === 1280) for (const f of await checks.keyboard(tab, RULES.site)) add(f);
      await tab.close();
    });

    const findings = merge(raw);
    const info = {title: opt.only ? 'Changed posts' : 'Site check', linked: linked.pages, pages: pages.length, views: jobs.length, seconds: ((Date.now() - started) / 1000).toFixed(1)};
    fs.writeFileSync(path.join(opt.out, 'findings.json'), JSON.stringify(findings, null, 1) + '\n');
    const text = report(findings, info);
    fs.writeFileSync(path.join(opt.out, 'summary.md'), text);
    console.log(text);
    console.log(`Screenshots and findings.json: ${path.resolve(opt.out)}`);
    return findings.some((f) => f.level === 'error' && !f.elsewhere) ? 1 : 0;
  } finally {
    await browser.close();
    if (server) { server.closeAllConnections(); server.close(); }
  }
}

main().then((code) => { process.exitCode = code; }, (e) => { console.error(e instanceof Unusable ? e.message : e.stack); process.exitCode = 2; });
