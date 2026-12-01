from pathlib import Path
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile

source, media, destination = map(Path, sys.argv[1:])
poster = '/works/oda-nobunaga/assets/Oda_Nobunaga_Opening.png'
clip = '/works/oda-nobunaga/assets/Oda_Nobunaga_Cover_Intro_Animation.mp4'
pages = (
    'index.html',
    'people/index.html',
    'people/jp/index.html',
    'works/openings/index.html',
    'works/oda-nobunaga/index.html',
)

def replace_once(text, pattern, substitute):
    updated, count = re.subn(pattern, substitute, text, count=1, flags=re.S)
    if count != 1:
        raise ValueError(f'Missing site markup: {pattern}')
    return updated

def player(image, classes=''):
    return (
        '<div class="oda-cover"><a class="oda-cover-play ' + classes + '" '
        f'href="{clip}" data-oda-cover aria-label="播放織田信長 8 秒封面動畫">'
        f'{image}<span aria-hidden="true">▶</span></a>'
        f'<video controls muted playsinline preload="none" poster="{poster}" '
        'aria-label="織田信長封面動畫" hidden></video>'
        '<p class="oda-cover-status" role="status"></p></div>'
    )

styles = """
.oda-cover { position: relative; aspect-ratio: 9 / 16; }
.oda-cover .oda-cover-play, .oda-cover video {
  display: block; position: absolute; inset: 0; width: 100%; height: 100%;
}
.oda-cover [hidden] { display: none; }
.oda-cover img, .oda-cover video { width: 100%; height: 100%; object-fit: contain; }
.oda-cover video { background: #080b12; }
.oda-cover-play span {
  position: absolute; inset: 50% auto auto 50%; transform: translate(-50%, -50%);
  display: grid; place-items: center; width: 3rem; aspect-ratio: 1; border-radius: 50%;
  border: 1px solid #e7ce9b; background: #10141ddd; color: #fff2d1; font-size: 1.15rem;
}
.oda-cover-status { position: absolute; inset: .35rem .35rem auto; margin: 0;
  padding: .3rem; background: #10141de8; color: #fff2d1; pointer-events: none; }
.oda-cover-status:empty { display: none; }
"""
playback = """(() => {
  document.addEventListener('click', event => {
    const link = event.target.closest?.('a[data-oda-cover]');
    if (!link || event.defaultPrevented || event.button !== 0 ||
        event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;

    event.preventDefault();
    const card = link.closest('.oda-cover');
    const video = card.querySelector('video');
    const status = card.querySelector('[role=status]');
    const listeners = new AbortController();
    const options = {signal: listeners.signal};
    const restore = (message = '') => {
      listeners.abort();
      const focused = document.activeElement === video;
      video.hidden = true;
      video.removeAttribute('src');
      video.load();
      link.hidden = false;
      status.textContent = message;
      if (focused && link.isConnected) link.focus({preventScroll: true});
    };

    video.addEventListener('ended', () => restore(), options);
    video.addEventListener('error', () => restore('影片暫時無法載入，請再點一次封面。'), options);
    window.addEventListener('pagehide', () => restore(), options);
    card.addEventListener('keydown', event => {
      if (event.key === 'Escape') restore();
    }, options);
    status.textContent = '';
    link.hidden = true;
    video.hidden = false;
    video.muted = true;
    video.src = link.href;
    video.focus({preventScroll: true});
    video.play().catch(() => {
      if (!listeners.signal.aborted) status.textContent = '請點影片上的播放鍵。';
    });
  });
})();

"""

with ZipFile(source) as base, ZipFile(destination, 'w', ZIP_DEFLATED) as updated:
    for info in base.infolist():
        name = info.filename
        data = base.read(info)
        if name in pages:
            page = data.decode()
            if name == pages[-1]:
                page = replace_once(page, r'(<figure class="portrait">)(<img [^>]+>)',
                                    lambda m: m[1] + player(m[2]))
            else:
                page = replace_once(page, r'(id="oda-nobunaga"><)a ([^>]+)>(<img [^>]+>)</a>',
                                    lambda m: m[1][:-1] + player(m[3], 'issue-photo' if name != pages[3] else ''))
            page = re.sub(r'(/site-music\.(?:js|css))\?v=[^" ]+', r'\1?v=oda-cover', page)
            data = page.encode()
        elif name == 'site-music.js':
            data = playback.encode() + data
        elif name == 'site-music.css':
            data += styles.encode()
        updated.writestr(info, data)
    updated.write(media, clip.lstrip('/'))
