(() => {
  const workPath = /^\/works\/[a-z-]+\/(?:battle\/|storyboard\/)?$/;
  const shotId = /^(?:shot-|s)([0-9]{2,3})$/;
  const route = value => new URL(value, location.href).pathname.replace(/index\.html$/, '');
  const progressKey = path => 'biography:shot:' + path;
  const normalize = text => text.normalize('NFKC').toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const aliases = {
    'yonai-mitsumasa': '米內光正 米内光政 Mitsumasa Yonai 終戰',
    'inoue': 'Shigeyoshi Inoue 珊瑚海',
    'yamamoto': 'Isoroku Yamamoto 中途島',
    'macarthur': 'Douglas MacArthur 韓戰 仁川',
    'chiang-kai-shek': '蔣介石 Chiang Kai-shek',
    'lee-teng-hui': 'Lee Teng-hui 台灣',
    'chinggis-khan': 'Genghis Khan 成吉思汗',
    'franklin-roosevelt': '小羅斯福 FDR Franklin Delano Roosevelt',
    'dwight-eisenhower': '艾森豪威爾 Dwight D Eisenhower',
  };
  const political = new Set(['yonai-mitsumasa', 'chiang-ching-kuo',
    'franklin-roosevelt', 'ito-hirobumi', 'lee-teng-hui', 'duan-qirui']);
  const mixed = new Set(['dwight-eisenhower', 'kabayama-sukenori', 'wen-tianxiang']);
  const make = (tag, text, props = {}) => Object.assign(document.createElement(tag), {textContent: text}, props);
  const status = () => {
    const node = make('output', '');
    node.setAttribute('role', 'status');
    return node;
  };
  const button = (text, label) => {
    const node = make('button', text, {type: 'button'});
    if (label) node.setAttribute('aria-label', label);
    return node;
  };
  const catalogues = new WeakMap();
  let search = {query: '', theme: ''};

  function readProgress(path) {
    try {
      const item = JSON.parse(localStorage.getItem(progressKey(path)));
      return item && shotId.test(item.id) && Number(shotId.exec(item.id)[1]) > 0 ? item : null;
    } catch { return null; }
  }

  function cards(main) {
    return [...main.querySelectorAll('article.issue')].flatMap(card => {
      const body = card.querySelector('.issue-body');
      const work = [...(body?.querySelectorAll('a[href]') || [])]
        .find(link => link.origin === location.origin && workPath.test(route(link.href)));
      if (!work) return [];
      const path = route(work.href);
      const slug = path.split('/')[2];
      const text = [...body.querySelectorAll('h3, p')].map(el => el.textContent).join(' ');
      return [{card, body, path, slug, text: normalize(`${text} ${slug} ${aliases[slug] || ''}`)}];
    });
  }

  function updateResume(entries) {
    for (const {body, path} of entries) {
      const saved = readProgress(path);
      if (!saved) continue;
      const link = body.querySelector('.biography-resume, .tc-resume') || make('a', '');
      link.classList.add('biography-resume');
      link.href = path + '#' + saved.id;
      link.textContent = '繼續第 ' + Number(shotId.exec(saved.id)[1]) + ' 鏡';
      if (!link.isConnected) (body.querySelector('.inline-links') || body).append(link);
    }
  }

  function setupCatalogue() {
    const main = document.querySelector('main#main');
    if (!main) return;
    if (!catalogues.has(main)) catalogues.set(main, cards(main));
    const entries = catalogues.get(main);
    updateResume(entries);
    const grid = main.querySelector('#all-people');
    if (!grid || main.querySelector('.biography-search') || !entries.length) return;

    const form = make('form', '', {id: 'find-people', className: 'biography-search'});
    form.setAttribute('role', 'search');
    form.setAttribute('aria-label', '人物搜尋');
    const query = make('input', '', {type: 'search', value: search.query, placeholder: '人名、外文名或事件'});
    query.setAttribute('aria-label', '搜尋人物');
    const theme = make('select', '');
    theme.setAttribute('aria-label', '依題材篩選');
    theme.append(new Option('全部題材', ''), new Option('戰爭', 'war'), new Option('政治外交', 'politics'));
    theme.value = search.theme;
    const count = status();
    const clear = button('清除');
    const update = () => {
      search = {query: query.value, theme: theme.value};
      const tokens = normalize(query.value).split(' ').filter(Boolean);
      let visible = 0;
      for (const item of entries) {
        const {card, slug, text} = item;
        const matchingTheme = !theme.value || mixed.has(slug) ||
          political.has(slug) === (theme.value === 'politics');
        card.hidden = !(matchingTheme && tokens.every(token => text.includes(token)));
        if (!card.hidden) visible++;
      }
      count.textContent = visible ? `${visible} 位人物` : '找不到符合的人物';
      clear.hidden = !query.value && !theme.value;
    };
    query.addEventListener('input', update);
    theme.addEventListener('change', update);
    clear.addEventListener('click', () => {
      query.value = theme.value = '';
      update();
      query.focus();
    });
    form.addEventListener('submit', event => { event.preventDefault(); update(); });
    form.append(query, theme, clear, count);
    grid.before(form);
    for (const link of main.querySelectorAll('a[href="#all-people"]')) link.hash = form.id;
    update();
  }

  const promptSelector = 'textarea[data-seed], textarea.seed, pre.seed, textarea[id^="seed"], pre[id^="seed"], textarea[id$="-prompt"], textarea[id^="prompt-"], pre[id^="prompt-"]';

  function setupShots() {
    const path = route(location.href);
    if (!workPath.test(path)) return;
    const shots = [...document.querySelectorAll('[id]')].filter(el => {
      const number = shotId.exec(el.id);
      return number && Number(number[1]) > 0;
    });
    if (!shots.length) return;

    const bar = make('nav', '', {className: 'biography-shot-tools'});
    bar.setAttribute('aria-label', '快速分鏡操作');
    const previous = button('‹', '上一鏡');
    const next = button('›', '下一鏡');
    const picker = make('select', '');
    picker.setAttribute('aria-label', '跳到鏡號');
    const board = button('八宮格', '看這一鏡的八宮格');
    const copy = button('複製全文', '複製全文（本鏡 Seedance 指令）');
    const notice = status();
    const dismiss = button('關閉手動複製');
    dismiss.className = 'biography-copy-dismiss';
    dismiss.hidden = true;
    const manual = make('textarea', '', {hidden: true, readOnly: true});
    manual.setAttribute('aria-label', '可手動複製的指令全文');
    const findBoard = shot => {
      const link = [...shot.querySelectorAll('.work-shot-actions a[href^="#"]')]
        .find(el => el.textContent.trim() === '看八宮格');
      if (link) return document.getElementById(link.hash.slice(1));
      return shot.querySelector('.beat-board, .eight-shot, .verified-board, [data-board-number]') ||
        [...shot.querySelectorAll('details')].find(el =>
          el.querySelector('img, a[download]') && /八宮格/.test(el.querySelector('summary')?.textContent || '')) ||
        shot.querySelector('img[src*="board"], img[src*="grid"], img[alt*="八宮格"]')?.closest('figure');
    };
    const boards = shots.map(findBoard);
    const prompts = shots.map(shot => shot.querySelector(promptSelector));
    shots.forEach((shot, index) => {
      const number = shotId.exec(shot.id)[1];
      const label = shot.querySelector('h2,h3')?.textContent.trim().replace(/^\d{1,3}\s*[·．　]?[\s　]+/, '') || '';
      picker.append(new Option(`第 ${number} 鏡${label ? ' · ' + label : ''}`, String(index)));
    });
    bar.append(previous, picker, next, board, copy, notice, dismiss, manual);
    const clearance = make('div', '', {className: 'biography-shot-clearance'});
    clearance.setAttribute('aria-hidden', 'true');
    const skipTimeline = document.querySelector("body > .work-skip-timeline");
    if (skipTimeline) skipTimeline.after(bar, clearance);
    else document.body.prepend(bar, clearance);
    const viewport = document.documentElement;
    viewport.classList.add('biography-has-shot-tools');
    const bottomControls = document.querySelectorAll('.biography-music, .tc-bar');
    const updateScrollPadding = () => {
      viewport.style.setProperty('--biography-tools-height', bar.offsetHeight + 'px');
      let bottom = 0;
      for (const control of bottomControls) {
        if (getComputedStyle(control).position !== 'fixed' || !control.offsetHeight) continue;
        bottom = Math.max(bottom, viewport.clientHeight - control.getBoundingClientRect().top);
      }
      viewport.style.scrollPaddingBottom = bottom ? Math.ceil(bottom + 8) + 'px' : '';
    };
    const controlSize = new ResizeObserver(updateScrollPadding);
    controlSize.observe(bar);
    bottomControls.forEach(control => controlSize.observe(control));
    window.addEventListener('resize', updateScrollPadding, {passive: true});
    updateScrollPadding();

    let selected = -1;
    let request = 0;
    let queued = false;
    let lastSaved = '';
    function remember(shot) {
      if (shot.id === lastSaved) return;
      lastSaved = shot.id;
      try { localStorage.setItem(progressKey(path), JSON.stringify({id: shot.id})); } catch {}
    }
    function showManual(visible) {
      if (manual.hidden === !visible) return;
      manual.hidden = !visible;
      dismiss.hidden = !visible;
      // An immediate shot jump needs the collapsed toolbar height before ResizeObserver runs.
      if (!visible) viewport.style.setProperty('--biography-tools-height', bar.offsetHeight + 'px');
    }
    function closeManual() {
      // Use the reading area the viewer saw before the manual copy panel closes.
      syncVisibleShot(bar.getBoundingClientRect().bottom);
      notice.textContent = '';
      showManual(false);
      (copy.disabled ? picker : copy).focus({preventScroll: true});
    }
    dismiss.addEventListener('click', closeManual);
    bar.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || ![manual, dismiss].includes(event.target)) return;
      event.preventDefault();
      closeManual();
    });
    function select(index) {
      if (index === selected) return;
      selected = index;
      request++;
      picker.value = index;
      const control = document.activeElement;
      previous.disabled = index === 0;
      next.disabled = index === shots.length - 1;
      if ((control === previous || control === next) && control.disabled) {
        picker.focus({preventScroll: true});
      }
      board.disabled = !boards[index];
      copy.disabled = !prompts[index];
      notice.textContent = '';
      showManual(false);
    }
    function jump(target, hash) {
      for (let element = target; element; element = element.parentElement) {
        if (element.matches('details:not([open])')) element.open = true;
      }
      if (hash && location.hash !== '#' + hash) {
        if (window.frameElement?.hasAttribute('data-site-work')) location.replace('#' + hash);
        else location.hash = hash;
      }
      target.scrollIntoView({block: 'start', behavior: 'instant'});
    }
    function openShot(index) {
      const control = document.activeElement;
      select(index);
      remember(shots[index]);
      jump(shots[index], shots[index].id);
      if ([previous, picker, next].includes(control)) {
        const focusTarget = control.disabled ? picker : control;
        focusTarget.focus({preventScroll: true});
      }
    }
    function findAnchor() {
      const id = location.hash.slice(1);
      const exact = document.getElementById(id);
      if (exact || !id.includes('%')) return exact;
      try {
        return document.getElementById(decodeURIComponent(id));
      } catch {
        return null;
      }
    }
    function syncAnchor(revealBoard = false) {
      const element = findAnchor();
      const index = shots.findIndex(shot => element && shot.contains(element));
      if (index < 0) return;
      select(index);
      remember(shots[index]);
      if (revealBoard && boards[index] === element) {
        jump(element);
        if (window.frameElement?.hasAttribute('data-site-work')) {
          // The embedded work can shift after its board and title panels are laid out.
          requestAnimationFrame(() => requestAnimationFrame(() => {
            if (findAnchor() === element &&
                element.getBoundingClientRect().top < bar.getBoundingClientRect().bottom) {
              jump(element);
            }
          }));
        }
      }
    }
    function syncVisibleShot(barBottom) {
      const line = barBottom + Math.min(120, innerHeight * .18);
      const index = shots.findLastIndex(shot => {
        const rect = shot.getBoundingClientRect();
        return rect.top <= line && rect.bottom > barBottom;
      });
      if (index < 0) {
        if (shots[0].getBoundingClientRect().top > line) select(0);
        return;
      }
      select(index);
      remember(shots[index]);
    }
    function syncScroll() {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        // Keep the original shot and its text selection until manual copying ends.
        if (manual.hidden) syncVisibleShot(bar.getBoundingClientRect().bottom);
      });
    }

    picker.addEventListener('change', () => openShot(Number(picker.value)));
    previous.addEventListener('click', () => openShot(selected - 1));
    next.addEventListener('click', () => openShot(selected + 1));
    board.addEventListener('click', () => {
      // A late clipboard result should not cover the board the viewer opened.
      request++;
      notice.textContent = '';
      showManual(false);
      updateScrollPadding();
      const target = boards[selected];
      jump(target, target.id);
      const summary = target.matches('details') && target.querySelector(':scope > summary');
      if (!summary && !target.hasAttribute('tabindex')) target.tabIndex = -1;
      (summary || target).focus({preventScroll: true});
    });
    copy.addEventListener('click', async () => {
      const source = prompts[selected];
      const text = source?.value ?? source?.textContent;
      if (!text?.trim()) {
        notice.textContent = source?.placeholder || '指令載入中，請稍後再試';
        return;
      }
      const current = ++request;
      showManual(false);
      const previousFocus = document.activeElement;
      notice.textContent = '正在複製全文…';
      try {
        await navigator.clipboard.writeText(text);
        if (current === request) notice.textContent = '已複製全文';
      } catch {
        if (current !== request) return;
        manual.value = text;
        showManual(true);
        if (document.activeElement === previousFocus) {
          manual.focus();
          manual.select();
        }
        notice.textContent = '請選取下方全文複製';
      }
    });
    select(0);
    syncAnchor();
    const initialTarget = findAnchor();
    const initialShot = shots.includes(initialTarget);
    if (initialTarget && (initialShot || boards.includes(initialTarget))) {
      const controller = new AbortController();
      const {signal} = controller;
      const cancel = () => controller.abort();
      for (const event of ['wheel', 'touchmove', 'keydown', 'pointerdown', 'hashchange']) {
        window.addEventListener(event, cancel, {passive: true, signal});
      }
      // The toolbar and late-loading content above the anchor can shift the initial position.
      const align = () => requestAnimationFrame(() => requestAnimationFrame(() => {
        if (signal.aborted) return;
        cancel();
        const bounds = initialTarget.getBoundingClientRect();
        const barBottom = bar.getBoundingClientRect().bottom;
        if (initialShot) {
          if (bounds.top < barBottom - 1 || bounds.top > barBottom + Math.min(120, innerHeight * .18)) {
            jump(initialTarget);
          }
          syncAnchor();
        } else if (bounds.bottom <= barBottom || bounds.top >= innerHeight ||
            initialTarget.matches('details:not([open])')) {
          jump(initialTarget);
        }
      }));
      if (document.readyState === 'complete') align();
      else window.addEventListener('load', align, {once: true, signal});
    }
    // Reveal and align a board after the browser handles the fragment.
    window.addEventListener('hashchange', () => syncAnchor(true));
    window.addEventListener('scroll', syncScroll, {passive: true});
  }

  setupCatalogue();
  setupShots();
  // Catalogue navigation replaces main without reloading scripts or the music player.
  if (document.body.hasAttribute('data-people-navigation')) {
    new MutationObserver(setupCatalogue).observe(document.body, {childList: true});
    window.addEventListener('storage', event => {
      if (event.key?.startsWith('biography:shot:')) setupCatalogue();
    });
    window.addEventListener('pageshow', setupCatalogue);
  }
})();
