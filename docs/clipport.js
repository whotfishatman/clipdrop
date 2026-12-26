'use strict';

function postId(link) {
  const match = link.trim().match(/^https?:\/\/(?:(?:www|mobile|m)\.)?(?:x|twitter)\.com\/(?:\w+|i\/web)\/status(?:es)?\/(\d{1,20})(?:[/?#].*)?$/i);
  if (!match) throw Error('Paste a full public X or Twitter post URL.');
  return match[1];
}

function variants(data, id) {
  const videos = data?.tweet?.media?.videos;
  if (!Array.isArray(videos)) return [];
  return videos.map((video, index) => {
    const formats = Array.isArray(video?.formats) ? video.formats : [];
    const choices = new Map();
    for (const item of [...formats, {url: video?.url, container: 'mp4'}]) {
      const url = item?.url;
      if (item?.container !== 'mp4' || typeof url !== 'string' ||
          !/^https:\/\/video\.twimg\.com\/[^?#]+\.mp4(?:\?|$)/i.test(url)) continue;
      const rate = Number.isSafeInteger(item.bitrate) && item.bitrate > 0 ? item.bitrate : 0;
      if (choices.has(url) && choices.get(url).rate >= rate) continue;
      const size = url.match(/\/(\d+x\d+)\//)?.[1];
      choices.set(url, {
        preview: url, rate, label: size?.replace('x', ' × ') || 'MP4',
        filename: 'x-' + id + '-' + (index + 1) + '-' + (size || 'video') + '.mp4'
      });
    }
    return [...choices.values()].sort((a,b) => b.rate - a.rate);
  }).filter(choices => choices.length);
}

function platform(link) {
  try {
    const url = new URL(link);
    if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || url.port) return '';
    const host = url.hostname.replace(/^(www|mobile|m|old)\./, '');
    return new Map([
      ['x.com', 'X'], ['twitter.com', 'X'], ['youtube.com', 'YouTube'], ['youtu.be', 'YouTube'],
      ['reddit.com', 'Reddit'], ['redd.it', 'Reddit'], ['threads.net', 'Threads'], ['threads.com', 'Threads']
    ]).get(host) || '';
  } catch {
    return '';
  }
}

async function lookup(link, local, hosted = false) {
  const id = local || hosted ? null : postId(link);
  const endpoint = hosted ? '/api/video?url=' + encodeURIComponent(link)
                         : local ? '/lookup?url=' + encodeURIComponent(link)
                         : 'https://api.fxtwitter.com/i/status/' + id;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), (local || hosted) ? 70000 : 25000);
  let response, data;
  try {
    response = await fetch(endpoint, {signal: controller.signal, referrerPolicy: 'no-referrer'});
    if (response.status === 429) throw Error('Too many requests. Wait a minute and try again.');
    if (!response.ok && !local && !hosted) throw Error('Post unavailable. Check the link or try again later.');
    data = await response.json();
  } finally {
    clearTimeout(timer);
  }
  if (!response.ok) throw Error(data?.error || 'Lookup failed. Try again later.');
  const clips = local || hosted ? data : variants(data, id);
  if (!clips?.length) throw Error('No downloadable MP4 found in this post.');
  return clips;
}

// Keep browser buffering bounded when direct file streaming is unavailable.
const maxBytes = 96 * 1024 * 1024;
async function transfer(url, controller, writer, progress) {
  const response = await fetch(url, {signal: controller.signal, redirect: 'error'});
  if (!response.ok || !/^video\/mp4(?:;|$)/i.test(response.headers.get('content-type'))) {
    throw Error('Unexpected media');
  }
  const total = Number(response.headers.get('content-length'));
  if (!writer && total > maxBytes) throw Error('Large file');
  const reader = response.body.getReader();
  const chunks = [];
  let bytes = 0;
  while (true) {
    const {done, value} = await reader.read();
    if (done) break;
    controller.signal.throwIfAborted();
    bytes += value.length;
    if (writer) await writer.write(value);
    else {
      if (bytes > maxBytes) throw Error('Large file');
      chunks.push(value);
    }
    progress((bytes / 1048576).toFixed(1) + ' MiB' +
      (total > 0 ? ' (' + Math.floor(bytes * 100 / total) + '%)' : ''));
  }
  controller.signal.throwIfAborted();
  if (!bytes) throw Error('Empty video');
  if (writer) return writer.close();
  return new Blob(chunks, {type: 'video/mp4'});
}

function render(choices, index) {
  const card = document.createElement('article');
  const video = document.createElement('video');
  video.controls = video.playsInline = true;
  video.preload = 'metadata';
  const quality = document.createElement('select');
  quality.setAttribute('aria-label', 'Quality for video ' + (index + 1));
  choices.forEach((item,i) => quality.add(new Option(item.label + (i ? '' : ' · Best'), i)));
  const save = document.createElement(choices[0].href ? 'a' : 'button');
  save.textContent = 'Download MP4 ↓';
  const open = document.createElement('a');
  open.target = '_blank';
  open.rel = 'noopener noreferrer';
  open.className = 'secondary';
  open.textContent = 'Open video ↗';
  const status = document.createElement('p');
  status.setAttribute('role', 'status');
  function update() {
    const item = choices[quality.value];
    if (item.preview) video.src = open.href = item.preview;
    else {
      open.href = item.original;
      open.textContent = 'View original ↗';
    }
    if (item.href) save.href = item.href;
    status.textContent = '';
  }
  quality.onchange = update;
  update();
  if (!choices[0].href) {
    let active;
    save.onclick = async () => {
      if (active) {
        active.abort();
        return;
      }
      const item = choices[quality.value];
      active = new AbortController();
      quality.disabled = true;
      save.textContent = 'Cancel';
      status.textContent = 'Preparing download…';
      let writer, timer, timedOut = false;
      function resetTimeout() {
        clearTimeout(timer);
        timer = setTimeout(() => { timedOut = true; active.abort(); }, 30000);
      }
      try {
        if (window.showSaveFilePicker) {
          const handle = await window.showSaveFilePicker({suggestedName: item.filename});
          writer = await handle.createWritable();
        }
        resetTimeout();
        const blob = await transfer(item.preview, active, writer, text => {
          resetTimeout();
          status.textContent = text;
        });
        if (blob) {
          const link = document.createElement('a');
          link.href = URL.createObjectURL(blob);
          link.download = item.filename;
          document.body.append(link);
          link.click();
          link.remove();
          setTimeout(() => URL.revokeObjectURL(link.href), 10000);
        }
        status.textContent = blob ? 'Download sent to your browser.' : 'Video saved.';
      } catch (error) {
        const cancelled = active.signal.aborted || error.name === 'AbortError';
        active.abort();
        if (writer) await writer.abort().catch(() => {});
        status.textContent = timedOut ? 'Download stalled. Retry or open the video to save it.'
          : cancelled ? 'Download cancelled.'
          : error.message === 'Large file' ? 'Large file. Use Open video and save it from your browser.'
          : 'Direct download failed. Use Open video and save it from your browser.';
      } finally {
        clearTimeout(timer);
        active = null;
        quality.disabled = false;
        save.textContent = 'Download MP4 ↓';
      }
    };
  }
  if (choices[0].preview) card.append(video);
  else {
    const heading = document.createElement('h2');
    heading.textContent = choices[0].site + ' · MP4';
    card.append(heading);
    save.onclick = () => {
      status.textContent = 'Preparing the MP4. Your browser will start saving it when it’s ready.';
    };
  }
  card.append(quality, save, open, status);
  document.querySelector('section').append(card);
}

if (typeof document !== 'undefined') {
  const form = document.querySelector('form');
  const input = form.querySelector('input');
  const button = form.querySelector('button');
  const message = document.querySelector('[role=status]');
  const local = document.documentElement.dataset.mode === 'local';
  const pages = location.hostname.endsWith('.github.io');
  const handoff = document.querySelector('aside');
  function highlight() {
    const site = platform(input.value);
    document.querySelectorAll('.platforms span').forEach(tag =>
      tag.classList.toggle('active', tag.textContent === site));
    handoff.hidden = true;
    message.textContent = '';
  }
  input.addEventListener('input', highlight);
  if (!pages && location.hash) {
    const link = new URLSearchParams(location.hash.slice(1)).get('url');
    if (platform(link)) input.value = link;
    history.replaceState(null, '', location.pathname);
    highlight();
  }
  form.onsubmit = async event => {
    event.preventDefault();
    if (document.querySelector('article select:disabled')) {
      message.textContent = 'Finish or cancel your download before looking up another post.';
      return;
    }
    document.querySelector('section').replaceChildren();
    const site = platform(input.value);
    if (!site) {
      message.textContent = 'Enter a public link from one of the four supported platforms.';
      return;
    }
    if (pages && site !== 'X') {
      document.querySelector('#handoff').href = 'https://clipport-pi.vercel.app/#url=' + encodeURIComponent(input.value.trim());
      handoff.hidden = false;
      message.textContent = site + ' downloads are available on the full site.';
      return;
    }
    button.disabled = input.readOnly = true;
    message.textContent = 'Looking for videos…';
    try {
      const link = input.value.trim();
      let clips;
      try {
        clips = await lookup(link, local, !local && !pages && site !== 'X');
      } catch (error) {
        if (local || pages || site !== 'X') throw error;
        clips = await lookup(link, false, true);
      }
      clips.forEach(render);
      message.textContent = clips.length === 1 ? 'Video ready' : clips.length + ' videos found';
    } catch (error) {
      message.textContent = error.name === 'Error' ? error.message :
        'Could not reach ' + (local ? 'the local server' : pages ? 'FxTwitter' : 'Clipport') + '. Please try again later.';
    } finally {
      button.disabled = input.readOnly = false;
    }
  };
}

if (typeof module !== 'undefined') module.exports = {platform, postId, variants, lookup, transfer};
