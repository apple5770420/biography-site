(() => {
  const auditSelector = '#site-audit';
  const rendered = new WeakSet();
  const route = /^\/works\/[a-z-]+\/(?:battle\/|storyboard\/)?$/;
  const make = (tag, text = '') => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  const get = async url => {
    const response = await fetch(url, {signal: AbortSignal.timeout(18000), cache: 'no-cache'});
    if (!response.ok) throw new Error('頁面無法讀取');
    return response;
  };

  async function inspect(doc, base, index, titleSourcesFor) {
    const {findShots, statesFor, labels} = window.biographyShotAssets;
    const titleSources = await titleSourcesFor(doc, base);
    if (!titleSources) return {titleManifestUnavailable: true};
    const shots = findShots(doc);
    const differences = [];
    const broken = new Set();
    const hasFile = url => {
      if (!index || url.origin !== location.origin) return true;
      let path = url.pathname.slice(1);
      try { path = decodeURIComponent(path); } catch {}
      if (index.has(path)) return true;
      broken.add(url.pathname);
      return false;
    };
    if (!doc.querySelector('script[data-work-layout]')) differences.push('作品頁未標記共用排版');
    if (!doc.querySelector('#opening,#s00,#shot-00,.opening-figure,.work-opening,[data-opening]')) differences.push('未找到人物介紹圖區塊');
    if (!doc.querySelector('#timeline,#work-timeline,.timeline,.timelinegrid,[aria-label*="時間軸"]')) differences.push('未找到時間軸標記');
    if (!doc.querySelector('a[data-work-cover],a[data-portrait-open],a[data-oda-cover],video[data-inline-cover-video]')) differences.push('未找到封面動畫入口');
    if (!doc.querySelector('script[src*="site-music.js"]')) differences.push('未載入站內背景音樂程式');
    if (![...doc.querySelectorAll('a,button')].some(node => /下載.{0,8}(?:手冊|離線)|離線.{0,8}(?:手冊|下載)/.test(node.textContent.trim()))) differences.push('未找到離線手冊下載入口');
    if (!shots.length) differences.push('未找到可跳轉的分鏡');
    const gaps = new Map();
    const reviews = new Map();
    let audioMissing = 0;
    for (const shot of shots) {
      const states = statesFor(shot, {base, hasFile, titleSource: titleSources[shot.id]?.[2]});
      for (const [position, [state]] of states.entries()) {
        if (position === 4) {
          if (state === 'missing') audioMissing++;
          continue;
        }
        const target = state === 'missing' ? gaps : ['draft', 'review'].includes(state) ? reviews : null;
        if (target) {
          const items = target.get(labels[position]) || [];
          items.push(shot.id);
          target.set(labels[position], items);
        }
      }
    }
    return {differences, gaps, reviews, broken, audioMissing, total: shots.length};
  }

  function jumpLink(href, text) {
    const link = make('a', text);
    link.href = href;
    return link;
  }

  function addShots(parent, summary, map, url) {
    if (!map.size) return;
    const group = make('details');
    group.append(make('summary', summary));
    const list = make('ul');
    for (const [label, ids] of map) {
      const row = make('li', label + '（' + ids.length + ' 鏡）');
      for (const id of ids) row.append(' ', jumpLink(url + '#' + id, '第 ' + Number(id.match(/\d+$/)[0]) + ' 鏡'));
      list.append(row);
    }
    group.append(list);
    parent.append(group);
  }

  function auditCard(work, result) {
    const item = make('article');
    item.append(make('h3', work.name));
    if (!result || result.titleManifestUnavailable) {
      item.dataset.kind = 'failed';
      const message = result?.titleManifestUnavailable
        ? '字卡清單無法讀取，請重新檢查。'
        : '作品頁無法完成檢查。';
      item.append(make('p', message), jumpLink(work.url, '開啟作品頁'));
      return item;
    }
    const {differences, gaps, reviews, broken, audioMissing, total} = result;
    item.dataset.kind = [gaps.size ? 'missing' : '', differences.length ? 'layout' : '',
      broken.size ? 'broken' : ''].filter(Boolean).join(' ');
    const count = new Set([...gaps.values()].flat()).size;
    item.append(make('p', `${total} 鏡 · ${count} 鏡有圖資缺件 · ${differences.length} 項頁面差異`));
    if (differences.length) item.append(make('p', differences.join('、') + '。'));
    if (broken.size) {
      const dead = make('details');
      dead.append(make('summary', `${broken.size} 個站內素材路徑未列入發布`));
      const list = make('ul');
      for (const path of broken) list.append(make('li', path));
      dead.append(list);
      item.append(dead);
    }
    addShots(item, '圖資缺件鏡號', gaps, work.url);
    addShots(item, '草樣與格式待核', reviews, work.url);
    if (audioMissing) item.append(make('p', `${audioMissing} 鏡未列有聲預演。`));
    item.append(jumpLink(work.url + '#shot-assets', '開啟作品素材總覽'));
    return item;
  }

  function setup(panel) {
    if (rendered.has(panel)) return;
    rendered.add(panel);
    const works = [...document.querySelectorAll('#all-people article.issue')].flatMap(card => {
      const link = [...card.querySelectorAll('.issue-body a[href]')].find(anchor =>
        anchor.origin === location.origin && route.test(anchor.pathname.replace(/index\.html$/, '')));
      if (!link) return [];
      return [{name: card.querySelector('h3')?.textContent.trim() || link.textContent, url: link.origin + link.pathname}];
    });
    const filter = panel.querySelector('select');
    const retry = panel.querySelector('button');
    const status = panel.querySelector('output');
    const list = panel.querySelector('.site-audit-results');
    let summary = '';
    const applyFilter = () => {
      const kind = filter.value;
      let shown = 0;
      for (const item of list.children) {
        item.hidden = kind !== 'all' && !item.dataset.kind.split(' ').includes(kind);
        if (!item.hidden) shown++;
      }
      if (!summary) return;
      const result = shown ? `此篩選顯示 ${shown} 部作品` : '此篩選沒有符合的作品';
      status.textContent = kind === 'all' ? summary : `${summary} · ${result}`;
    };

    async function run() {
      if (retry.getAttribute('aria-disabled') === 'true') return;
      retry.setAttribute('aria-disabled', 'true');
      summary = '';
      list.replaceChildren();
      status.textContent = '正在讀取發布清單…';
      const index = await get('/site-audit-files.json').then(r => r.json()).then(files => new Set(files)).catch(() => null);
      const titleSourcesFor = window.biographyShotAssets.createTitleSourcesReader();
      let checked = 0;
      const progressStep = Math.ceil(works.length / 4);
      const results = [];
      async function scan(offset) {
        for (let i = offset; i < works.length; i += 4) {
          try {
            const response = await get(works[i].url);
            const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
            results[i] = await inspect(doc, response.url, index, titleSourcesFor);
          } catch { results[i] = null; }
          checked++;
          if (checked < works.length && checked % progressStep === 0) {
            status.textContent = `已檢查 ${checked}／${works.length} 部作品`;
          }
        }
      }
      await Promise.all([0, 1, 2, 3].map(scan));
      const cards = works.map((work, index) => auditCard(work, results[index]));
      const counts = kind => cards.filter(item => item.dataset.kind.split(' ').includes(kind)).length;
      list.replaceChildren(...cards);
      summary = `${works.length} 部作品 · ${counts('missing')} 部有圖資缺件 · ${counts('layout')} 部有頁面差異` +
        (counts('failed') ? ` · ${counts('failed')} 部未能檢查` : '') +
        (index ? '' : ' · 發布清單無法讀取，站內檔案未核對');
      applyFilter();
      retry.removeAttribute('aria-disabled');
    }

    filter.addEventListener('change', applyFilter);
    retry.addEventListener('click', run);
    run();
  }

  document.addEventListener('toggle', event => {
    if (event.target.matches?.(auditSelector) && event.target.open) setup(event.target);
  }, true);
  function openDeepLink() {
    const panel = document.querySelector(auditSelector);
    if (panel && location.hash === auditSelector) {
      panel.open = true;
      setup(panel);
    }
  }
  document.addEventListener('click', event => {
    if (event.target.closest?.('a[href="#site-audit"]')) {
      const panel = document.querySelector(auditSelector);
      if (panel) panel.open = true;
    }
  });
  window.addEventListener('hashchange', openDeepLink);
  new MutationObserver(openDeepLink).observe(document.body, {childList: true});
  openDeepLink();
})();
