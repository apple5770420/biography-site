from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

source, video, audio, destination = map(Path, sys.argv[1:])
asset_dir = 'works/oda-nobunaga/assets/'
playback = """(() => {
  let audioContext;
  let originalSound;
  const AudioEngine = window.AudioContext || window.webkitAudioContext;
  const soundBuffer = url => {
    audioContext ||= new AudioEngine();
    originalSound ||= fetch(url).then(response => {
      if (!response.ok) throw Error('Cover sound unavailable');
      return response.arrayBuffer();
    }).then(bytes => audioContext.decodeAudioData(bytes)).catch(error => {
      originalSound = undefined;
      throw error;
    });
    return originalSound;
  };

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
    let buffer;
    let source;
    let loadingTimer;
    const stopSound = () => {
      if (!source) return;
      source.stop();
      source.disconnect();
      source = undefined;
    };
    const playSound = () => {
      stopSound();
      if (!buffer || video.paused || video.seeking || video.currentTime >= buffer.duration) return;
      source = audioContext.createBufferSource();
      source.buffer = buffer;
      source.playbackRate.value = video.playbackRate;
      source.connect(audioContext.destination);
      source.start(0, video.currentTime);
    };
    const restore = (message = '') => {
      listeners.abort();
      clearTimeout(loadingTimer);
      stopSound();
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
    for (const type of ['pause', 'waiting', 'seeking']) video.addEventListener(type, stopSound, options);
    video.addEventListener('playing', () => {
      status.textContent = '';
      playSound();
    }, options);
    for (const type of ['seeked', 'ratechange']) video.addEventListener(type, playSound, options);
    window.addEventListener('pagehide', () => restore(), options);
    card.addEventListener('keydown', event => {
      if (event.key === 'Escape') restore();
    }, options);

    link.hidden = true;
    video.hidden = false;
    video.focus({preventScroll: true});
    const start = sound => {
      if (listeners.signal.aborted || video.hasAttribute('src')) return;
      clearTimeout(loadingTimer);
      buffer = sound;
      video.muted = Boolean(sound);
      status.textContent = '';
      video.src = link.href;
      video.play().catch(() => {
        if (!listeners.signal.aborted) status.textContent = '請點影片上的播放鍵。';
      });
    };
    if (!AudioEngine) { start(); return; }
    status.textContent = '載入影片與現場聲…';
    try {
      const sound = soundBuffer(new URL('Oda_Nobunaga_Cover_Sound.m4a', link.href));
      const ready = audioContext.state === 'running' ? Promise.resolve() : audioContext.resume();
      loadingTimer = setTimeout(() => start(), 2000);
      Promise.all([sound, ready]).then(([decoded]) => {
        start(audioContext.state === 'running' ? decoded : undefined);
      }, () => start());
    } catch {
      start();
    }
  });
})();

"""

with ZipFile(source) as base, ZipFile(destination, 'w', ZIP_DEFLATED) as updated:
    for info in base.infolist():
        name = info.filename
        data = base.read(info)
        if name == 'site-music.js':
            previous = data.decode()
            end = previous.index('})();\n\n') + len('})();\n\n')
            assert "a[data-oda-cover]" in previous[:end]
            data = (playback + previous[end:]).encode()
        elif name.endswith('.html') and b'data-oda-cover' in data:
            data = data.replace(b'/site-music.js?v=oda-cover"', b'/site-music.js?v=oda-cover-sound"')
            data = data.replace(b'Oda_Nobunaga_Cover_Intro_Animation.mp4"', b'Oda_Nobunaga_Cover_Intro_Animation.mp4?v=sound"')
        elif name == asset_dir + video.name:
            data = video.read_bytes()
        updated.writestr(info, data)
    updated.write(audio, asset_dir + audio.name)
