const test = require('node:test');
const assert = require('node:assert/strict');
const {postId, variants, lookup, transfer} = require('./docs/clipport.js');
const url = 'https://video.twimg.com/640x360/test.mp4?tag=1';
const link = 'https://x.com/example/status/123?s=20';
const data = videos => ({tweet: {media: {videos}}});

test('post URLs are validated before lookup', () => {
  assert.equal(postId(link), '123');
  assert.equal(postId('https://mobile.twitter.com/i/web/status/123/video/1'), '123');
  assert.throws(() => postId('https://x.com.example.org/a/status/123'));
});

test('invalid formats cannot shadow the fallback MP4', () => {
  const clips = variants(data([null, {url, formats: [null, {url, container:'unknown'}]}]), '123');
  assert.equal(clips[0][0].preview, url);
  assert.deepEqual(variants(data({}), '123'), []);
});

test('keep the best duplicate, reject unrelated hosts and sort by bitrate', () => {
  const formats = [0, 300, 100].map(bitrate => ({url, container:'mp4', bitrate}));
  formats.push({url:'https://video.twimg.com/320x180/b.mp4', container:'mp4', bitrate:200},
               {url:'https://other.com/test.mp4', container:'mp4', bitrate:500});
  const clips = variants(data([{url, formats}, {url}]), '123');
  assert.equal(clips.length, 2);
  assert.deepEqual(clips[0].map(item => item.rate), [300, 200]);
});

test('Pages shares only the ID and reports rate limits', async t => {
  t.mock.method(global, 'fetch', async endpoint => {
    assert.equal(endpoint, 'https://api.fxtwitter.com/i/status/123');
    return new Response(null, {status:429});
  });
  await assert.rejects(lookup(link, false), /Too many/);
});

function download(writer, progress = () => {}) {
  return transfer(url, new AbortController(), writer, progress);
}

test('small MP4 downloads report progress and return a blob', async t => {
  t.mock.method(global, 'fetch', async () => new Response('abcd', {
    headers:{'Content-Type':'video/mp4', 'Content-Length':'4'}
  }));
  let status;
  const blob = await download(null, text => { status = text; });
  assert.match(status, /100%/);
  assert.equal(await blob.text(), 'abcd');
});

test('large downloads require a streaming destination', async t => {
  t.mock.method(global, 'fetch', async () => new Response('abcd', {
    headers:{'Content-Type':'video/mp4', 'Content-Length':'200000000'}
  }));
  await assert.rejects(download(null), /Large file/);
  const calls = [];
  await download({write: bytes => calls.push(bytes.length), close: () => calls.push('closed')});
  assert.deepEqual(calls, [4, 'closed']);
});

test('reject non-video responses', async t => {
  t.mock.method(global, 'fetch', async () => new Response('html'));
  await assert.rejects(download(null), /Unexpected media/);
});

test('local lookup avoids FxTwitter', async t => {
  const clips = [[{href:'/save/123', preview:url}]];
  t.mock.method(global, 'fetch', async endpoint => {
    assert.equal(endpoint, '/lookup?url=' + encodeURIComponent(link));
    return Response.json(clips);
  });
  assert.deepEqual(await lookup(link, true), clips);
});

test('a cancelled transfer stops reading', async t => {
  const controller = new AbortController();
  t.mock.method(global, 'fetch', async (_, {signal}) => {
    const body = new ReadableStream({
      start(stream) {
        stream.enqueue(new Uint8Array([1]));
        signal.addEventListener('abort', () => stream.error(signal.reason));
      }
    });
    return new Response(body, {headers:{'Content-Type':'video/mp4'}});
  });
  await assert.rejects(transfer(url, controller, null, () => controller.abort()), {name:'AbortError'});
});

test('recognize supported domains without accepting lookalikes', () => {
  const {platform} = require('./docs/clipport.js');
  assert.equal(platform('https://youtu.be/abcDefG1234'), 'YouTube');
  assert.equal(platform('https://www.threads.net/@example/post/ABC'), 'Threads');
  assert.equal(platform('https://redd.it/12345'), 'Reddit');
  assert.equal(platform(link), 'X');
  assert.equal(platform('https://www.youtube.com.fake.test/watch'), '');
});

test('non-X links are never sent to FxTwitter', async t => {
  const fetch = t.mock.method(global, 'fetch', async () => Response.json([]));
  const video = 'https://youtu.be/abcDefG1234';
  await assert.rejects(lookup(video, false));
  assert.equal(fetch.mock.callCount(), 0);
  await assert.rejects(lookup(video, true), /No downloadable/);
  assert.equal(fetch.mock.calls[0].arguments[0], '/lookup?url=' + encodeURIComponent(video));
});

test('hosted requests use the same-origin handler for non-X links', async t => {
  const clips = [[{label: '720p', href: '/api/video?clip=0&quality=720'}]];
  const fetch = t.mock.method(global, 'fetch', async () => Response.json(clips));
  for (const link of ['https://youtu.be/abcDefG1234', 'https://redd.it/123', 'https://threads.com/@a/post/b']) {
    assert.deepEqual(await lookup(link, false, true), clips);
    assert.equal(fetch.mock.calls.at(-1).arguments[0], '/api/video?url=' + encodeURIComponent(link));
  }
});
