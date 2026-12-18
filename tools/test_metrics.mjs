// No network. Optional argument: a local copy of https://gc.zgo.at/count.js.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const metrics = read('../docs/metrics.js');
const vendor = process.argv[2] && readFileSync(process.argv[2], 'utf8');
const endpoint = 'https://slimshotpdf.goatcounter.com/count';
const home = 'https://example.test/slimshot-pdf/';
for (const name of ['index', 'pro', 'privacy']) {
  const html = read(`../docs/${name}.html`);
  assert.match(html, /<meta name="referrer" content="no-referrer">/);
  assert.equal(html.split('src="metrics.js"').length, 2);
  assert.doesNotMatch(html, /data-goatcounter|gc\.zgo\.at|data-pro-click/);
  if (name !== 'pro') {
    assert.match(html, /href="pro\.html\?src=site"/);
    assert.doesNotMatch(html, /href="pro\.html"/);
  }
}
function visit(page, href, {navigator = {}, frame = false} = {}) {
  let tag;
  const hits = [];
  const ctx = vm.createContext({URL, location: new URL(href), screen: {width: 999},
    localStorage: {getItem: () => null},
    navigator: {...navigator, sendBeacon(url) {
      const parsed = new URL(url);
      assert.equal(parsed.origin + parsed.pathname, endpoint);
      assert.deepEqual([...parsed.searchParams.keys()].filter(k => k !== 'rnd').sort(), parsed.searchParams.has('e') ? ['e','p'] : ['p']);
      hits.push([parsed.searchParams.get('p'), parsed.searchParams.get('e')]);
      return true;
    }},
    document: {body: {dataset: {page}}, referrer: 'https://private.test/EMAIL', title: 'SECRET',
      createElement(name) {assert.equal(name, 'script'); return {dataset: {}};},
      querySelector(selector) {assert.equal(selector, 'script[data-goatcounter]'); return tag;},
      head: {appendChild(el) {assert.equal(tag, undefined); tag = el;}}},
    history: {replaceState(_s, _t, url) {ctx.location = new URL(url);}}});
  ctx.window = ctx.self = ctx.parent = ctx;
  ctx.top = frame ? {} : ctx;
  vm.runInContext(metrics, ctx);
  vm.runInContext(metrics, ctx); // Accidental repeated initialization on the same document.
  if (tag) {
    assert.equal(tag.src, 'https://gc.zgo.at/count.js');
    assert.equal(tag.dataset.goatcounter, endpoint);
    assert.equal(tag.referrerPolicy, 'no-referrer');
    assert.equal(tag.crossOrigin, 'anonymous');
    assert.equal(ctx.goatcounter.no_onload, true);
    assert.equal(ctx.goatcounter.no_events, true);
    if (vendor) {
      assert.equal(tag.integrity, 'sha384-' + createHash('sha384').update(vendor).digest('base64'));
      vm.runInContext(vendor, ctx);
    } else {
      ctx.goatcounter.count = vars => {
        const url = new URL(endpoint);
        for (const [key, value] of Object.entries(ctx.goatcounter.get_data(vars))) if (value !== undefined) url.searchParams.set(key, value);
        ctx.navigator.sendBeacon(url.href);
      };
    }
    tag.onload();
  }
  return {hits, url: ctx.location.href, loaded: Boolean(tag)};
}
const view = ['/slimshot-pdf/pro.html', null];
const event = ['event/pro-upgrade-clicked', 'true'];
for (const src of ['ext', 'site']) {
  const v = visit('pro', `${home}pro.html?src=${src}&email=SECRET#private`);
  assert.deepEqual(v.hits, [view, event]);
  assert.equal(v.url, home + 'pro.html?email=SECRET#private');
  assert.deepEqual(visit('pro', v.url).hits, [view]);
}
assert.deepEqual(visit('pro', home + 'pro.html?src=EMAIL').hits, [view]);
for (const [page, path] of [['index', '/slimshot-pdf/'], ['privacy', '/slimshot-pdf/privacy.html']]) {
  assert.deepEqual(visit(page, home + 'private?email=SECRET').hits, [[path, null]]);
}
for (const options of [{navigator: {doNotTrack:'1'}}, {navigator:{globalPrivacyControl:true}}, {frame:true}]) {
  assert.equal(visit('pro', home + 'pro.html?src=ext', options).loaded, false);
}
assert.equal(visit('index', 'http://example.test/').loaded, false);
assert.equal(visit('unknown', home).loaded, false);
console.log(`PASS offline website analytics (${vendor ? 'pinned official count.js' : 'simulated counter'}): fixed payloads, marked arrivals, refresh, duplicate init, DNT/GPC and frame guards.`);
