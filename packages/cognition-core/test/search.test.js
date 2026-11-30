import test from 'node:test';
import assert from 'node:assert/strict';
import { Context } from '@deepseek-ai/cordis';
import WebRuntime from '@deepseek-ai/dsh-web';
import { WEB_SEARCH_MAX_QUERIES } from '@deepseek-ai/dsh-tool-web';
import http from 'node:http';
import { OrderedSearch, registered, registerWebSearch, localStamp, searxngResult, geminiRetryAt, nextPacificMidnight, SEARCH_PROVIDER_ID } from '../src/search.js';

const SEARX = { url: 'http://searx.invalid:8080/search', engines: ['bing', 'yandex'], cooldown_seconds: 30, rest_minutes: 15 };
const page = (results, unresponsive = []) => ({ results, answers: [], unresponsive_engines: unresponsive });
const hit = url => ({ url, title: 'T ' + url, content: 'snippet', engines: ['bing'] });

function harness({ search = { order: ['searxng', 'exa', 'deepseek-official'], searxng: SEARX }, bodies = [], secrets = {} } = {}) {
  let clock = 1_000_000;
  const asked = [], fallback = [], routes = [];
  const deepseek = { id: 'deepseek-official', available: () => true,
    search: async request => { fallback.push(request.query); return { sources: [{ url: 'https://paid.example/' + request.query }], truncated: false }; } };
  const provider = new OrderedSearch({
    settings: () => search, registry: () => new Map([['deepseek-official', deepseek]]),
    secret: async ref => secrets[ref], record: route => routes.push(route), now: () => clock,
    fetch: async url => {
      asked.push(url);
      const body = bodies.shift();
      if (body instanceof Error) throw body;
      return { ok: true, status: 200, json: async () => body };
    },
  });
  return { provider, asked, fallback, routes, advance: seconds => { clock += seconds * 1000; } };
}

test('SearXNG answers first, with the configured engines; within its cooldown the next query goes on', async () => {
  const h = harness({ bodies: [page([hit('https://a.example/1'), hit('https://a.example/1'), hit('https://a.example/2')])] });
  const first = await h.provider.search({ query: 'one', maxResults: 8 });
  assert.deepEqual(first.sources.map(source => source.url), ['https://a.example/1', 'https://a.example/2']);
  assert.equal(first.sources[0].snippet, 'snippet');
  const url = new URL(h.asked[0]);
  assert.equal(url.searchParams.get('format'), 'json');
  assert.equal(url.searchParams.get('engines'), 'bing,yandex');
  const second = await h.provider.search({ query: 'two' });
  assert.equal(second.sources[0].url, 'https://paid.example/two');
  assert.equal(h.asked.length, 1, 'no second SearXNG request inside 30 s');
  assert.match(h.routes[1].route[0].outcome, /^resting, 30 s left/);
  assert.match(h.routes[1].route[1].outcome, /no API key/);
  h.advance(30);
  await h.provider.search({ query: 'three' });
  assert.equal(h.asked.length, 2, 'after the cooldown SearXNG is asked again');
});

test('concurrent queries of one call: one goes to SearXNG, the others to the next backend', async () => {
  const h = harness({ bodies: [page([hit('https://a.example/1')])] });
  const results = await Promise.all(['a', 'b', 'c'].map(query => h.provider.search({ query })));
  assert.equal(h.asked.length, 1);
  assert.deepEqual(h.fallback, ['b', 'c']);
  assert.equal(results[0].sources[0].url, 'https://a.example/1');
});

test('an empty answer from blocked engines falls through and rests SearXNG; a failure does too', async () => {
  const h = harness({ bodies: [page([], [['bing', 'CAPTCHA'], ['yandex', 'access denied']]), new Error('connect ECONNREFUSED')] });
  const blocked = await h.provider.search({ query: 'one' });
  assert.equal(blocked.sources[0].url, 'https://paid.example/one');
  assert.equal(h.routes[0].route[0].outcome, 'no results');
  h.advance(60);
  await h.provider.search({ query: 'two' });
  assert.equal(h.asked.length, 1, 'resting 15 min, not 30 s');
  h.advance(15 * 60);
  await h.provider.search({ query: 'three' });
  assert.equal(h.asked.length, 2);
  assert.match(h.routes.at(-1).route[0].outcome, /^failed: connect ECONNREFUSED/);
  h.advance(60);
  await h.provider.search({ query: 'four' });
  assert.equal(h.asked.length, 2, 'a failure rests it as well');
});

test('an empty answer with a working engine is a miss, not a rest', async () => {
  const h = harness({ bodies: [page([], [['bing', 'CAPTCHA']])] });
  await h.provider.search({ query: 'obscure' });
  h.advance(30);
  assert.ok(h.provider.searxngUntil <= 1_000_000 + 30_000, 'only the ordinary cooldown');
});

test('nothing configured but an empty answer: that answer is the result; nothing at all: a WebError naming each step', async () => {
  const empty = harness({ search: { order: ['searxng'], searxng: SEARX }, bodies: [page([])] });
  assert.deepEqual((await empty.provider.search({ query: 'x' })).sources, []);
  const none = harness({ search: { order: ['searxng', 'exa', 'missing'] } });
  await assert.rejects(none.provider.search({ query: 'x' }), error => error.code === 'WEB_PROVIDER_UNAVAILABLE'
    && /searxng: not configured; exa: no API key; missing: not installed/.test(error.message));
});

test('no search settings keep the shipped DeepSeek search', async () => {
  const h = harness({ search: null });
  assert.equal((await h.provider.search({ query: 'q' })).sources[0].url, 'https://paid.example/q');
  assert.equal(h.asked.length, 0);
});

test('a cancelled call stops instead of falling through', async () => {
  const controller = new AbortController();
  const h = harness();
  h.provider.fetch = async (url, { signal }) => { controller.abort(); signal.throwIfAborted(); };
  await assert.rejects(h.provider.search({ query: 'q' }, controller.signal));
  assert.deepEqual(h.fallback, []);
});

test('Exa: one POST /search with the referenced key, the first highlight as the snippet; an error answer names its detail', async t => {
  const asked = [];
  const answers = [[200, { results: [
    { url: 'https://exa.example/1', title: 'E', highlights: ['  ', 'h'], publishedDate: '2026-10-01T00:00:00.000Z' },
    { url: 'https://exa.example/2', title: '', highlights: [] }] }], [401, { error: 'bad key' }]];
  const server = http.createServer((request, response) => {
    let body = '';
    request.on('data', chunk => { body += chunk; });
    request.on('end', () => {
      asked.push({ method: request.method, url: request.url, headers: request.headers, body: JSON.parse(body) });
      const [status, answer] = answers.shift();
      response.writeHead(status, { 'content-type': 'application/json' }).end(JSON.stringify(answer));
    });
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  const exa = { api_key: { $secret: 'EXA_API_KEY' }, base_url: `http://127.0.0.1:${server.address().port}` };
  const h = harness({ search: { order: ['exa'], exa }, secrets: { EXA_API_KEY: 'k' } });
  h.provider.fetch = globalThis.fetch;
  const result = await h.provider.search({ query: 'q', maxResults: 4 });
  assert.deepEqual(result, { sources: [{ url: 'https://exa.example/1', title: 'E', snippet: 'h',
    publishedAt: '2026-10-01T00:00:00.000Z' }], truncated: false });
  assert.equal(asked[0].method, 'POST');
  assert.equal(asked[0].url, '/search');
  assert.equal(asked[0].headers.authorization, 'Bearer k');
  assert.equal(asked[0].headers['content-type'], 'application/json');
  assert.equal(asked[0].headers.accept, 'application/json');
  assert.equal(asked[0].headers['user-agent'], 'deepseek-harness/0.0.1');
  assert.deepEqual(asked[0].body, { query: 'q', type: 'auto', contents: { highlights: { highlightsPerUrl: 1 } }, numResults: 4 });
  await assert.rejects(h.provider.search({ query: 'r' }), error => error.code === 'WEB_PROVIDER_UNAVAILABLE'
    && /exa: failed: bad key/.test(error.message));
  assert.deepEqual(asked[1].body, { query: 'r', type: 'auto', contents: { highlights: { highlightsPerUrl: 1 } } });
});

test('SearXNG answers and dates map to the seam', () => {
  const { result, blocked } = searxngResult({ results: [{ url: 'https://d.example', title: ' D ', content: '', publishedDate: '2026-10-01T00:00:00' }],
    answers: [{ answer: '42' }, 'forty-two'], unresponsive_engines: [['google', 'access denied']] });
  assert.deepEqual(result, { content: '42\nforty-two', sources: [{ url: 'https://d.example', title: 'D', publishedAt: '2026-10-01T00:00:00' }], truncated: false });
  assert.deepEqual(blocked, ['google']);
});

test('the pinned dsh-web keeps its search providers where registered() reads them', t => {
  const ctx = new Context();
  t.after(() => ctx.fiber.dispose());
  const web = new WebRuntime(ctx, { searchProvider: SEARCH_PROVIDER_ID });
  const provider = { id: 'deepseek-official', available: () => true, search: async () => ({ sources: [], truncated: false }) };
  web.registerSearchProvider(provider);
  assert.equal(registered(web).get('deepseek-official'), provider);
});

const grounded = (...chunks) => ({ candidates: [{ content: { parts: [{ text: 'Gemini says…' }] },
  groundingMetadata: { groundingChunks: chunks.map(([uri, title]) => ({ web: { uri, title } })) } }] });
const REDIRECT = 'https://vertexaisearch.cloud.google.com/grounding-api-redirect/';

function geminiHarness(replies, { order = ['gemini', 'deepseek-official'] } = {}) {
  const h = harness({ search: { order, gemini: { api_key: { $secret: 'GEMINI_API_KEY' } } }, secrets: { GEMINI_API_KEY: 'g' } });
  const calls = [];
  h.provider.fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    if (init.method === 'HEAD') {
      const target = { [REDIRECT + 'a']: 'https://page.example/a', [REDIRECT + 'b']: 'https://page.example/a' }[url];
      if (!target) throw new Error('unreachable');
      return { status: 302, headers: new Headers({ location: target }) };
    }
    const [status, body] = replies.shift();
    return { ok: status === 200, status, json: async () => body };
  };
  return { ...h, calls };
}

test('Gemini: its cited pages are the sources, redirects resolved, its own answer dropped', async () => {
  const h = geminiHarness([[200, grounded([REDIRECT + 'a', 'page.example'], [REDIRECT + 'b', 'dup'], [REDIRECT + 'c', 'other.example'])]]);
  const result = await h.provider.search({ query: 'q' });
  assert.deepEqual(result, { sources: [{ url: 'https://page.example/a', title: 'page.example' },
    { url: REDIRECT + 'c', title: 'other.example' }], truncated: false }, 'deduplicated after resolving; an unresolved link kept');
  const request = h.calls[0];
  assert.match(request.url, /\/models\/gemini-3\.5-flash-lite:generateContent$/);
  assert.equal(request.init.headers['x-goog-api-key'], 'g');
  assert.deepEqual(JSON.parse(request.init.body).tools, [{ google_search: {} }]);
});

test('Gemini: no grounding falls through; no key is skipped', async () => {
  const h = geminiHarness([[200, { candidates: [{ content: { parts: [{ text: 'no search' }] } }] }]]);
  assert.equal((await h.provider.search({ query: 'q' })).sources[0].url, 'https://paid.example/q');
  const none = harness({ search: { order: ['gemini'] } });
  await assert.rejects(none.provider.search({ query: 'q' }), /gemini: no API key/);
});

test('Gemini: a 429 on a daily quota rests it until midnight Pacific; a per-minute one for its retry delay', async () => {
  const daily = { error: { code: 429, message: 'quota', details: [
    { '@type': 'type.googleapis.com/google.rpc.QuotaFailure', violations: [{ quotaId: 'GenerateRequestsPerDayPerProjectPerModel-FreeTier' }] },
    { '@type': 'type.googleapis.com/google.rpc.RetryInfo', retryDelay: '23s' }] } };
  const h = geminiHarness([[429, daily]]);
  const now = Date.UTC(2026, 9, 8, 20, 0);            // 13:00 Pacific daylight time
  h.provider.now = () => now;
  assert.equal((await h.provider.search({ query: 'one' })).sources[0].url, 'https://paid.example/one');
  assert.equal(h.provider.geminiUntil, Date.UTC(2026, 9, 9, 7, 0));
  await h.provider.search({ query: 'two' });
  assert.equal(h.calls.length, 1, 'resting');
  assert.match(h.routes[1].route[0].outcome, /^rate limited, 660 min left/);
  const minute = { error: { code: 429, details: [{ violations: [{ quotaId: 'GenerateRequestsPerMinutePerProjectPerModel-FreeTier' }] },
    { retryDelay: '23.5s' }] } };
  assert.equal(geminiRetryAt(minute, now), now + 24_000);
  assert.equal(geminiRetryAt({}, now), now + 60_000);
});

test('midnight Pacific across both daylight-saving changes', () => {
  assert.equal(nextPacificMidnight(Date.UTC(2026, 10, 1, 8, 0)), Date.UTC(2026, 10, 2, 8, 0));   // 25-hour day
  assert.equal(nextPacificMidnight(Date.UTC(2027, 2, 14, 12, 0)), Date.UTC(2027, 2, 15, 7, 0));  // 23-hour day
});

function toolScope(search) {
  const sections = [], tools = new Map();
  return { sections, tools, scope: {
    systemPrompt: { section: section => sections.push(section), getSectionOrder: () => 2000 },
    tools: { register: definition => tools.set(definition.name, definition), get: name => tools.get(name) },
    // As cordis: an action scope that did not inject `web` refuses the property, and get() looks the service up.
    get web() { throw new Error('cannot get property "web" without inject'); },
    get: name => (name === 'web' ? { search } : undefined) } };
}
const many = (prefix, n) => ({ sources: Array.from({ length: n }, (_, i) => ({ url: `https://${prefix}.example/${i}`, title: `${prefix} ${i}`,
  snippet: 'about ' + prefix, publishedAt: '2026-10-01' })), truncated: false });

test('web_search: DSH\'s output, 10 sources merged round-robin, and titles without snippets', async () => {
  const asked = [];
  const { scope, tools, sections } = toolScope(async request => { asked.push(request); return many(request.query, 8); });
  registerWebSearch(scope);
  const tool = tools.get('web_search');
  const full = await tool.execute({ queries: ['a', 'b', 'a'] }, { signal: new AbortController().signal });
  assert.deepEqual(asked.map(request => [request.query, request.maxResults]), [['a', 10], ['b', 10]]);
  assert.equal(full.sources.length, 10);
  assert.deepEqual(full.sources.slice(0, 3).map(source => source.url), ['https://a.example/0', 'https://b.example/0', 'https://a.example/1']);
  assert.equal(full.truncated, true);
  const text = tool.output.render({}, full)[0].text;
  assert.match(text, /^External web content follows/);
  assert.match(text, /- \[a 0\]\(https:\/\/a\.example\/0\) — about a \(2026-10-01\)/);
  const titles = await tool.execute({ queries: ['a'], detail: 'titles' }, { signal: new AbortController().signal });
  assert.ok(titles.sources.every(source => source.snippet === undefined && source.title && source.publishedAt));
  assert.match(tool.output.render({}, titles)[0].text, /- \[a 0\]\(https:\/\/a\.example\/0\) — \(2026-10-01\)\n/);
  assert.match(sections[0].text({ scope: undefined }), /Use the returned source snippets/, 'no web_fetch registered here');
});

test('web_search: DSH\'s argument errors, and the first failing query fails the call', async () => {
  const { scope, tools } = toolScope(async (request, signal) => {
    if (request.query === 'bad') throw new Error('backend down');
    await new Promise((resolve, reject) => signal.addEventListener('abort', () => reject(signal.reason)));
  });
  registerWebSearch(scope);
  const tool = tools.get('web_search');
  await assert.rejects(tool.execute({ queries: [] }, { signal: new AbortController().signal }), /at least one query/);
  // DSH's own limit, one query over it.
  const over = Array.from({ length: WEB_SEARCH_MAX_QUERIES + 1 }, (_, i) => 'q' + i);
  await assert.rejects(tool.execute({ queries: over }, { signal: new AbortController().signal }),
    new RegExp(`at most ${WEB_SEARCH_MAX_QUERIES} queries`));
  await assert.rejects(tool.execute({ queries: ['slow', 'bad'] }, { signal: new AbortController().signal }), /backend down/);
});

test('every backend\'s snippets are capped (300 characters by default)', async () => {
  const h = harness({ search: { order: ['deepseek-official'] } });
  h.provider.registry = () => new Map([['deepseek-official', { id: 'deepseek-official', available: () => true,
    search: async () => ({ sources: [{ url: 'https://x.example', snippet: 'x'.repeat(1000) }, { url: 'https://y.example', snippet: 'short' }], truncated: false }) }]]);
  const result = await h.provider.search({ query: 'q' });
  assert.equal(result.sources[0].snippet, 'x'.repeat(300) + '…');
  assert.equal(result.sources[1].snippet, 'short');
  h.provider.settings = () => ({ order: ['deepseek-official'], snippet_chars: 50 });
  assert.equal((await h.provider.search({ query: 'q' })).sources[0].snippet.length, 51);
});

test('web_search puts publication times on the conversation\'s clock; a date alone stays', async () => {
  const zone = { timezone: 'Australia/Sydney', utc_offset_minutes: 660 };  // personal-scan: ok (a real zone with daylight time, not the deployment's)
  assert.equal(localStamp('2026-03-30T20:03:39.000Z', zone), '2026-03-31 07:03', 'daylight time, +11');
  assert.equal(localStamp('2026-06-03T10:52:34Z', zone), '2026-06-03 20:52', 'standard time, +10');
  assert.equal(localStamp('2026-10-01T00:00:00', zone), '2026-10-01 10:00', 'no offset: UTC');
  assert.equal(localStamp('2026-10-01', zone), '2026-10-01');
  assert.equal(localStamp('2026-10-01T00:00:00Z', { timezone: 'Not/AZone', utc_offset_minutes: 660 }), '2026-10-01 11:00');
  const { scope, tools } = toolScope(async () => ({ sources: [{ url: 'https://d.example', publishedAt: '2026-03-30T20:03:39.000Z' }], truncated: false }));
  registerWebSearch(scope, { zone });
  const value = await tools.get('web_search').execute({ queries: ['q'], detail: 'titles' }, { signal: new AbortController().signal });
  assert.equal(value.sources[0].publishedAt, '2026-03-31 07:03');
  assert.doesNotMatch(tools.get('web_search').output.render({}, value)[0].text, /\d{2}:\d{2}:\d{2}(\.\d+)?Z/);
});

test('web_search uses the web service the core received by injection, never the scope property', async () => {
  const asked = [];
  const injected = { search: async request => { asked.push(request.query); return many('i', 1); } };
  const { scope, tools } = toolScope(async () => { throw new Error('the fallback lookup should not run'); });
  registerWebSearch(scope, { web: () => injected });
  const value = await tools.get('web_search').execute({ queries: ['q'] }, { signal: new AbortController().signal });
  assert.deepEqual(asked, ['q']);
  assert.equal(value.sources[0].url, 'https://i.example/0');
});
