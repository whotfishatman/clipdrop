# Clipdrop by Hatman

Save public videos as MP4 files. [Open Clipdrop](https://whotfishatman.github.io/clipdrop/) for X, or run the local app for all four platforms.

| Platform | Accepted links | Where it works |
| --- | --- | --- |
| X / Twitter | Public status links, including multi-video posts | Web and local |
| YouTube | Watch, Shorts, embed and youtu.be links | Local |
| Reddit | Native video posts, comments links and redd.it links | Local |
| Threads | Public threads.com and threads.net posts that expose video metadata | Local |

## Local setup

Use Python 3.10 or newer and install [FFmpeg](https://ffmpeg.org/download.html) with ffprobe on your PATH. On macOS with Homebrew, run `brew install ffmpeg`.

From the repository directory on macOS or Linux, run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade -r requirements.txt
python app.py
```

On Windows, create the environment with `py -m venv .venv` and activate it in PowerShell with `.venv\Scripts\Activate.ps1`. Then run the same two Python commands.

Open [the local app](http://127.0.0.1:8765/), paste a public link, choose **Find video**, then select a resolution. Stop the server with Ctrl+C. The app listens only on this computer. X and Threads can run with Python alone.

## How downloads work

- GitHub Pages sends only X post IDs to FxTwitter for metadata. The browser downloads from X. Browsers without direct file streaming buffer up to 96 MiB per transfer. Use **Open video** for larger files.
- On Pages, other links offer **Open local app**. Start the server on the same device first. The link is passed in a URL fragment, prefilled and removed from the address bar. Nothing downloads until you confirm.
- The local app queries X directly and reads public Threads metadata. For both, it streams MP4 files from the source CDN. Cached links expire on restart or eviction.
- YouTube and Reddit use yt-dlp and Deno. FFmpeg combines separate video and audio streams when available. Clips marked silent have no detected audio. Temporary files are removed after transfer. Allow disk space for both tracks and the final MP4. Preparation may take several minutes before the browser shows the download. The app limits preparation to two concurrent jobs, 15 minutes per job and a yt-dlp size limit of 2 GiB per stream.

Only save videos you have permission to download. Private, login-only, DRM-protected and live videos are unsupported. Reddit may require sign-in on some networks. If a Reddit share link fails, use the full comments URL. Threads sometimes omits video URLs from public pages. If YouTube or Reddit changes, update the packages with the install command above.

## Offline tests

Run `python -m unittest -v` and `node --test test_pages.js` (Node.js 22 or newer). Tests simulate upstream responses.
