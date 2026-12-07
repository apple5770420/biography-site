(() => {
  const findShots = doc => [...doc.querySelectorAll('[id]')].filter(node =>
    /^(?:shot-|s)\d{2,3}$/.test(node.id) && Number(node.id.match(/\d+$/)[0]) > 0);

  const columns = [
    {label: '含字卡主圖', description: /含字卡|主分鏡|主圖|main storyboard/i, file: /(?:^|[-_])main(?:[-_.]|$)/i},
    {label: '動畫底圖', description: /動畫底圖|無字底圖|無字動畫|乾淨底圖|無字主圖/i, file: /(?:^|[-_])(?:base|clean)(?:[-_.]|$)/i},
    {label: '透明字卡', description: /透明.*字卡|字卡.*透明|透明.*PNG/i, file: /(?:^|[-_])overlay(?:[-_.]|$)/i},
    {label: '八宮格', description: /八宮格|兩欄四列|2\s*[×x*]\s*4/i, file: /(?:board|grid)[-_]?(?:\d|[._-])/i},
    {label: '有聲預演', description: /有聲|現場聲|配音|原聲|對白音軌/i},
  ];
  const image = /\.(?:webp|png|avif|jpe?g|gif)$/i;
  const video = /\.(?:mp4|webm|mov|m4v)$/i;
  const audio = /\.(?:m4a|mp3|wav|oga|ogg|aac|flac)$/i;
  const draft = /草樣|暫用|占位|佔位|示意圖/;
  const missing = /(?:待製|待補|缺件)/;
  function createTitleSourcesReader() {
    let titleManifest;
    return async function titleSourcesFor(doc, base) {
      if (!doc.querySelector('script[src^="/shot-titles/cards.js"]')) return {};
      let manifest;
      if (doc === document && window.biographyReadShotScenes) {
        manifest = await window.biographyReadShotScenes().catch(() => null);
      } else {
        titleManifest ??= fetch('/shot-titles/scenes.json', {signal: AbortSignal.timeout(8000), cache: 'no-cache'})
          .then(response => response.ok ? response.json() : null)
          .catch(() => null);
        manifest = await titleManifest;
      }
      if (!manifest) return null;
      const route = new URL(base).pathname.replace(/index\.html$/, '').replace(/\/?$/, '/');
      return manifest[route]?.[1] || {};
    };
  }

  function filesFor(shot, base, hasFile) {
    const files = new Map();
    for (const node of shot.querySelectorAll('img, a[href], video, video source, audio, audio source')) {
      const source = node.getAttribute('href') || node.getAttribute('src') || node.getAttribute('data-src');
      if (!source || !URL.canParse(source, base)) continue;
      const url = new URL(source, base);
      if (!/^https?:$/.test(url.protocol)) continue;
      const path = url.pathname;
      if (!image.test(path) && !video.test(path) && !audio.test(path)) continue;
      if (!hasFile(url)) continue;
      const caption = node.closest('figure')?.querySelector('figcaption');
      const label = [node.getAttribute('alt'), node.getAttribute('aria-label'), node.textContent,
        caption?.textContent].filter(Boolean).join(' ');
      const key = url.origin + path;
      const file = files.get(key) ?? {path, name: path.split('/').at(-1), labels: [], sceneReference: false};
      file.labels.push(label);
      file.sceneReference ||= node.matches('img[data-scene-reference]');
      files.set(key, file);
    }
    return [...files.values()];
  }

  function statesFor(shot, {base = document.baseURI, hasFile = () => true, titleSource} = {}) {
    const files = filesFor(shot, base, hasFile);
    const source = titleSource && new URL(titleSource, base);
    const sourceImage = source && [...shot.querySelectorAll('img[src]')].find(image =>
      new URL(image.getAttribute('src'), base).href === source.href);
    const canExportTitle = sourceImage && hasFile(source);
    // Catalogue audits parse static HTML, before the download buttons exist.
    const hasPublishedAnimationBase = canExportTitle && source.origin === new URL(base).origin &&
      !sourceImage.hasAttribute('data-scene-reference') &&
      !draft.test([sourceImage.alt, sourceImage.closest('figure')?.querySelector('figcaption')?.textContent].join(' '));
    const stills = files.filter(file => image.test(file.path) && !file.sceneReference);
    const hasSceneReference = files.some(file => file.sceneReference);
    const matches = (column, file) => column.file.test(file.name) ||
      file.labels.some(label => column.description.test(label));
    const dedicated = columns.slice(1, 4).map(column => stills.filter(file => matches(column, file)));
    const excluded = new Set(dedicated.flat());
    const main = stills.filter(file => !excluded.has(file) &&
      (matches(columns[0], file) || file.labels.some(label => /9[:：]16.*(?:分鏡|場景參考圖)/.test(label)) ||
        /(?:shot|frame)[-_]?0?\d+(?:[_-]v\d+)?\./i.test(file.name)));
    const clips = files.filter(file => video.test(file.path));
    const linkedAudio = clips.some(file => file.labels.some(label => columns[4].description.test(label))) ||
      (clips.length && files.some(file => audio.test(file.path)));
    const pending = [...shot.querySelectorAll('p,li,span,small,figcaption')]
      .map(node => node.textContent.trim()).filter(text => text.length <= 100 && missing.test(text));
    const isPending = column => pending.some(text => column.description.test(text));
    const stillStates = [main, ...dedicated].map((items, index) => {
      if (index === 0 && hasPublishedAnimationBase) return ['listed', '可產生 JPG'];
      if (items.length) {
        return items.every(file => file.labels.some(label => draft.test(label)))
          ? ['draft', '草樣']
          : index === 0 && !items.some(file => file.labels.some(label => /含字卡/.test(label)))
            ? ['review', '主圖格式待核'] : ['listed', '已有素材'];
      }
      if (index === 1 && hasPublishedAnimationBase) return ['listed', '已有素材'];
      if (index === 2 && canExportTitle) return ['listed', '可產生 PNG'];
      if (index === 0 && hasSceneReference) return ['missing', '僅有場景參考'];
      return isPending(columns[index]) ? ['missing', '待製'] : ['missing', '未列素材'];
    });
    return [...stillStates, linkedAudio ? ['listed', '已有聲音素材']
      : clips.length ? ['review', '音軌待驗']
      : ['missing', isPending(columns[4]) ? '待製' : '未列素材']];
  }

  window.biographyShotAssets = {findShots, statesFor, createTitleSourcesReader, labels: columns.map(column => column.label)};
  const shots = findShots(document);
  if (!shots.length) return;

  const make = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const panel = make('details', '', 'shot-assets');
  panel.id = 'shot-assets';
  const title = make('summary', '素材總覽');
  const controls = make('div', '', 'shot-assets-controls');
  const toggle = make('input');
  toggle.type = 'checkbox';
  toggle.disabled = true;
  const label = make('label');
  label.append(toggle, ' 只看缺件');
  const type = make('select');
  type.setAttribute('aria-label', '缺件素材類型');
  type.append(new Option('所有素材', 'all'), new Option('四項圖資', 'stills'),
    ...columns.map(({label}, index) => new Option(label, String(index))));
  type.hidden = true;
  const status = make('output');
  status.setAttribute('role', 'status');
  status.setAttribute('aria-atomic', 'true');
  const retry = make('button', '重新檢查');
  retry.type = 'button';
  retry.hidden = true;
  controls.append(label, type, status, retry);
  const hint = make('p', '可在各鏡下載即時產生的含字卡 JPG 或透明字卡 PNG。待製、未列素材與僅有場景參考都算缺件，草樣與待驗項目另列。', 'shot-assets-hint');
  const list = make('ol', '', 'shot-assets-list');
  panel.append(title, controls, hint, list);
  let titleSources;
  let loading = false;

  function render() {
    type.hidden = !toggle.checked;
    const rows = shots.map(shot => {
      const states = statesFor(shot, {titleSource: titleSources[shot.id]?.[2]});
      const row = make('li');
      const number = shot.id.match(/\d+$/)[0];
      const heading = shot.querySelector('h2,h3')?.textContent.trim().replace(/^\d+\s*[·．　]?\s+/, '');
      const link = make('a', `第 ${number} 鏡${heading ? ' · ' + heading : ''}`);
      link.href = '#' + shot.id;
      link.addEventListener('click', event => {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        for (let parent = shot.parentElement; parent; parent = parent.parentElement) {
          if (parent.matches('details:not([open])')) parent.open = true;
        }
        if (location.hash !== link.hash) {
          if (window.frameElement?.hasAttribute('data-site-work')) location.replace(link.hash);
          else location.hash = link.hash;
        }
        shot.scrollIntoView({block: 'start', behavior: 'instant'});
        const target = [...shot.querySelectorAll('h2,h3')].find(node => node.getClientRects().length) || shot;
        if (!target.hasAttribute('tabindex')) target.tabIndex = -1;
        target.focus({preventScroll: true});
      });
      const cells = make('dl');
      states.forEach(([state, text], index) => {
        const cell = make('div');
        cell.dataset.state = state;
        cell.append(make('dt', columns[index].label), make('dd', text));
        cells.append(cell);
      });
      const hasGap = states.some(([state]) => state === 'missing');
      const matchesFilter = states.some(([state], index) => state === 'missing' &&
        (type.value === 'all' || (type.value === 'stills' && index < 4) || type.value === String(index)));
      row.hidden = toggle.checked && !matchesFilter;
      row.append(link, cells);
      return {row, hasGap, matchesFilter};
    });
    list.replaceChildren(...rows.map(({row}) => row));
    const totalWithGaps = rows.filter(row => row.hasGap).length;
    if (toggle.checked) {
      const matchingCount = rows.filter(row => row.matchesFilter).length;
      const scope = type.selectedOptions[0].textContent;
      const result = matchingCount ? `${matchingCount} 鏡有缺件` : '無缺件（0 鏡）';
      status.textContent = `篩選「${scope}」${result}。全作品 ${totalWithGaps}／${shots.length} 鏡有缺件。`;
    } else {
      status.textContent = `共 ${shots.length} 鏡，${totalWithGaps} 鏡有缺件。`;
    }
  }

  toggle.addEventListener('change', render);
  type.addEventListener('change', render);
  async function checkMaterials() {
    if (titleSources || loading) return;
    loading = true;
    retry.setAttribute('aria-disabled', 'true');
    status.textContent = '正在核對素材…';
    const readTitleSources = createTitleSourcesReader();
    titleSources = await readTitleSources(document, document.baseURI);
    loading = false;
    retry.removeAttribute('aria-disabled');
    if (!titleSources) {
      status.textContent = '無法讀取字卡清單，請重新檢查。';
      retry.hidden = false;
      return;
    }
    if (document.activeElement === retry) title.focus();
    retry.hidden = true;
    toggle.disabled = false;
    render();
  }
  retry.addEventListener('click', checkMaterials);
  panel.addEventListener('toggle', () => {
    if (panel.open) checkMaterials();
  });
  // Put the overview next to the work navigation, regardless of the legacy page template.
  const masthead = document.querySelector('.work-masthead');
  const main = document.querySelector('main');
  if (masthead) masthead.after(panel);
  else if (main) main.prepend(panel);
  else if (shots[0].parentElement.matches('ol, ul')) shots[0].parentElement.before(panel);
  else shots[0].before(panel);
  function openFromAnchor() {
    if (location.hash !== '#shot-assets') return;
    panel.open = true;
    panel.scrollIntoView({block: 'start', behavior: 'instant'});
  }

  window.addEventListener('hashchange', openFromAnchor);
  if (location.hash === '#shot-assets') {
    panel.open = true;
    const navigation = new AbortController();
    const {signal} = navigation;
    const cancel = () => navigation.abort();
    for (const event of ['pointerdown', 'touchmove', 'wheel', 'keydown', 'hashchange']) {
      window.addEventListener(event, cancel, {passive: true, signal});
    }
    // The layout above the panel can still change after native fragment navigation.
    const align = () => requestAnimationFrame(() => {
      if (signal.aborted) return;
      cancel();
      openFromAnchor();
    });
    if (document.readyState === 'complete') align();
    else window.addEventListener('load', align, {once: true, signal});
  }
})();
