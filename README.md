# Clipdrop by Hatman

[Open Clipdrop](https://whotfishatman.github.io/clipdrop/) to preview videos from a public X or Twitter post, choose a resolution and save the original MP4 without re-encoding.

## Browser downloads

Paste a post URL and select **Find video**. Each clip has its own quality selector. The first option has the highest reported bitrate. Use **Download MP4** to start or **Cancel** to stop a transfer.

The GitHub Pages version sends the numeric post ID to FxTwitter for metadata. Your browser retrieves media directly from video.twimg.com. Browsers that support the file picker can stream to disk. Other browsers buffer up to 96 MiB per transfer. For larger clips or blocked downloads, choose **Open video** and use your browser's save option, or run the local version.

## Local downloads

With Python 3.10 or newer, run `python3 app.py` and open http://127.0.0.1:8765. Stop with Ctrl+C. No API keys or third-party packages are required.

The local server uses the same interface in `docs/` but queries X's syndication endpoint directly, without FxTwitter. It streams the selected file through localhost. Use your browser's download manager to track or cancel downloads. Links expire on server restart or when evicted from the 512-entry cache.

Both modes depend on public services that can change or restrict access. Private posts and HLS-only videos are unsupported. Only save media you have permission to download.

## Offline tests

Run `python3 -m unittest -v` and `node --test test_pages.js` (Node.js 22 or newer). Tests use simulated upstream responses and do not contact X or FxTwitter.
