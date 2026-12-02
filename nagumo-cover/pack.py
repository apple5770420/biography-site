from copy import copy
from pathlib import Path
from zipfile import ZipFile

path = 'works/nagumo-chuichi/index.html'
cover = '/works/nagumo-chuichi/assets/Nagumo_Opening_9x16.webp'
media = 'https://raw.githubusercontent.com/apple5770420/biography-site/main/nagumo-cover/'
head = '''<link rel="stylesheet" href="/portrait-cover.css" data-web-only>
<style data-web-only>
#cover-animation {position:relative;overflow:hidden;scroll-margin-top:1rem}
#cover-animation:not([hidden]) {display:block}
#cover-animation img {display:block;width:100%;height:100%;object-fit:contain}
</style>'''
player = f'''<div class="work-cover portrait-inline" id="cover-animation" data-web-only hidden>
<a class="portrait-play" href="{media}Nagumo_Intro.mp4" data-work-cover="{media}Nagumo_Intro_Voice.m4a" aria-label="播放南雲忠一 8 秒有聲封面" aria-controls="nagumo-intro-video"><img src="{cover}" width="1080" height="1920" alt="南雲忠一人物介紹圖"><span aria-hidden="true">▶</span></a>
<video id="nagumo-intro-video" playsinline webkit-playsinline disablepictureinpicture disableremoteplayback preload="none" poster="{cover}" tabindex="0" aria-label="南雲忠一 8 秒有聲封面" hidden></video>
<p class="portrait-status" role="status"></p>
</div>
<script data-web-only>
document.addEventListener('DOMContentLoaded', () => {{
  const still = document.querySelector('.work-hero > img.work-cover');
  const player = document.getElementById('cover-animation');
  if (still) still.replaceWith(player);
  player.hidden = false;
}});
</script>'''
with ZipFile('biography-site.zip') as old, ZipFile('nagumo-site.zip', 'w') as new:
    page = old.read(path).decode()
    assert 'data-work-layout="nagumo-chuichi"' in page
    assert 'id="cover-animation"' not in page
    assert "const feedback = document.querySelector('[role=status]');" in page
    page = page.replace("const feedback = document.querySelector('[role=status]');", "const feedback = document.getElementById('offline-status');", 1)
    page = page.replace('</head>', head + '</head>', 1)
    page = page.replace('</body>', player + '</body>', 1)
    for item in old.infolist():
        if item.is_dir():
            new.writestr(copy(item), b'')
        else:
            new.writestr(copy(item), page.encode() if item.filename == path else old.read(item))
with ZipFile('nagumo-site.zip') as new:
    assert new.testzip() is None and new.read(path).decode() == page
assert Path('nagumo-site.zip').stat().st_size < 100 * 1024 * 1024
