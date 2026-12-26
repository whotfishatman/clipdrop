"""Stateless WSGI endpoint. Re-resolve each download so it works on cold workers."""
import json
import tempfile
from http.client import HTTPException
from urllib.parse import parse_qs, urlencode

from app import client, resolve
from providers import Job, prepare


def choices(link, clips):
    result = []
    for i, clip in enumerate(clips):
        group = []
        for rate, label, target in clip:
            query = urlencode({'url': link, 'clip': i, 'quality': rate})
            option = {'label': label, 'href': '/api/video?' + query}
            if isinstance(target, Job):
                option.update(original=target.source.url, site=target.source.site)
            else:
                option.update(preview=target)
            group.append(option)
        result.append(group)
    return result


def app(environ, start_response):
    started = False
    common = [('Cache-Control', 'private, no-store'), ('Referrer-Policy', 'no-referrer')]

    def reply(status, data):
        start_response(status, common + [('Content-Type', 'application/json; charset=utf-8')])
        return json.dumps(data).encode()

    def stream(media, filename):
        nonlocal started
        first = media.read(65536)
        if not first:
            raise ValueError('The video was empty.')
        start_response('200 OK', common + [
            ('Content-Type', 'video/mp4'),
            ('Content-Disposition', f'attachment; filename="{filename}"')])
        started = True
        yield first
        while chunk := media.read(65536):
            yield chunk

    if environ.get('REQUEST_METHOD') != 'GET':
        yield reply('405 Method Not Allowed', {'error': 'Use GET.'})
        return
    if environ.get('HTTP_SEC_FETCH_SITE') == 'cross-site':
        yield reply('403 Forbidden', {'error': 'Open Clipport to download.'})
        return
    try:
        params = parse_qs(environ.get('QUERY_STRING', ''), max_num_fields=4)
        link = params.get('url', [''])[0].strip()
        if not link or len(link) > 2048:
            raise ValueError('Enter a valid public video URL.')
        prefix, clips = resolve(link)
        if 'clip' not in params:
            yield reply('200 OK', choices(link, clips))
            return
        index = params['clip'][0]
        quality = params.get('quality', [''])[0]
        if not index.isascii() or not index.isdecimal() or int(index) >= len(clips):
            raise ValueError('Invalid clip number.')
        number = int(index)
        target = next((item for rate, _, item in clips[number] if str(rate) == quality), None)
        if target is None:
            raise ValueError('That resolution is unavailable. Find the video again.')
        filename = f'{prefix}-{number + 1}-{quality}.mp4'
        if isinstance(target, Job):
            with tempfile.TemporaryDirectory(prefix='clipport-') as directory:
                path = prepare(target, directory, hosted=True)
                with path.open('rb') as media:
                    yield from stream(media, filename)
        else:
            with client.open(target, timeout=25) as media:
                if media.headers.get_content_type() != 'video/mp4':
                    raise ValueError('This post did not return an MP4.')
                yield from stream(media, filename)
    except (OSError, HTTPException, UnicodeError, json.JSONDecodeError):
        if not started:
            yield reply('502 Bad Gateway', {'error': 'Could not retrieve the video. Try again later.'})
        else:
            raise
    except ValueError as error:
        yield reply('400 Bad Request', {'error': str(error)})
