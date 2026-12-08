"""Assemble the existing Pages ZIP with independently uploaded update archives."""
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path, PurePosixPath
import json
import re
from zipfile import ZIP_DEFLATED, ZipFile

from people_card_copy import CARD_PAGES, update_cards, update_catalog

root = Path(__file__).resolve().parent
site = root / "biography-site.zip"
out = root / "biography-site.build.tmp"
togo_metadata = "togo-update-base.json"
guan_yu_metadata = "guan-yu-copy-update-base.json"
dialogue_metadata = "dialogue-language-base.json"
timeline_metadata = "work-timeline-keyboard-base.json"
lee_metadata = "lee-opening-load-base.json"
catalogue_pages = set(CARD_PAGES) | {"people/kr/index.html"}
cover_posters_script = b"""<script>
new MutationObserver(records => {
  for (const {target: video} of records) {
    if (video.matches('video[data-cover-poster]:not([hidden])')) {
      video.poster = video.dataset.coverPoster;
      delete video.dataset.coverPoster;
    }
  }
}).observe(document.body, {subtree: true, attributes: true, attributeFilter: ['hidden']});
</script>
"""


def respect_portrait_data_saver(source):
    """Keep speculative audio downloads off when the browser requests less data."""
    start = b"  if ('IntersectionObserver' in window) {\n    const nearbyPortraits"
    end = b"\n  document.addEventListener('click', event => {\n    const cover = event.target.closest?.('[data-portrait-open]');"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Unexpected portrait audio preload handlers")
    before, preloads = source.split(start, 1)
    preloads, after = preloads.split(end, 1)
    indented = b"\n".join(b"  " + line if line else line for line in (start + preloads).rstrip().split(b"\n"))
    return before + b"  if (navigator.connection?.saveData !== true) {\n" + indented + b"\n  }\n" + end + after


def localize_storyboard_references(base, updates):
    """Package the exact reference images linked by the published work pages."""
    manifest = json.loads((root / "storyboard-references.json").read_text())
    pages, images = {}, {}
    for page, references in manifest.items():
        html = updates.get(page, base).read(page)
        for url, expected_hash in references.items():
            revision, filename = url.rsplit("/", 2)[-2:]
            destination = f"works/storyboard-reference/{revision}/{filename}"
            original, local = url.encode(), f"/{destination}".encode()
            if original not in html and local not in html:
                continue
            image = (root / filename).read_bytes()
            if sha256(image).hexdigest() != expected_hash:
                raise ValueError(f"Reference image differs from the published original: {filename}")
            if destination in base.namelist() and base.read(destination) != image:
                raise ValueError(f"Conflicting reference image: {destination}")
            images[destination] = image
            html = html.replace(original, local)
        pages[page] = html
    return {**pages, **images}


try:
    with ExitStack() as stack:
        base = stack.enter_context(ZipFile(site))
        first = stack.enter_context(ZipFile(root / "Togo_Website_Update_01.zip"))
        second = stack.enter_context(ZipFile(root / "Togo_Website_Update_02.zip"))
        guan_yu = stack.enter_context(ZipFile(root / "Guan_Yu_Copy_Update.zip"))
        dialogue = stack.enter_context(ZipFile(root / "Dialogue_Language_Update.zip"))
        timeline = stack.enter_context(ZipFile(root / "Work_Timeline_Keyboard_Update.zip"))
        lee = stack.enter_context(ZipFile(root / "Lee_Opening_Load_Update.zip"))
        expected = json.loads(first.read(togo_metadata))["replace_only_if_base_sha256_matches"]
        expected.update(json.loads(guan_yu.read(guan_yu_metadata))["replace_only_if_base_sha256_matches"])
        expected.update(json.loads(dialogue.read(dialogue_metadata))["replace_only_if_base_sha256_matches"])
        expected.update(json.loads(timeline.read(timeline_metadata))["replace_only_if_base_sha256_matches"])
        expected.update(json.loads(lee.read(lee_metadata))["replace_only_if_base_sha256_matches"])
        updates = {}
        for archive in (first, second, guan_yu, dialogue, timeline, lee):
            for entry in archive.infolist():
                name = entry.filename
                if name in {togo_metadata, guan_yu_metadata, dialogue_metadata, timeline_metadata, lee_metadata} or entry.is_dir():
                    continue
                pure = PurePosixPath(name)
                if name in updates or pure.is_absolute() or ".." in pure.parts:
                    raise ValueError(f"Unexpected update path: {name}")
                updates[name] = archive
        yonai = stack.enter_context(ZipFile(root / "Yonai_Website_Update_01.zip"))
        yonai_metadata = "yonai-update-base.json"
        yonai_manifest = json.loads(yonai.read(yonai_metadata))
        guarded = yonai_manifest["replace_only_if_base_sha256_matches"]
        references = localize_storyboard_references(base, updates)
        references["works/wen-tianxiang/prompts.json"] = (root / "Wen_Tianxiang_Prompts.json").read_bytes()
        for name, old_hash in expected.items():
            current_hash = sha256(base.read(name)).hexdigest()
            updated_hash = sha256(updates[name].read(name)).hexdigest()
            allowed_hashes = {old_hash, updated_hash}
            if name in references:
                allowed_hashes.add(sha256(references[name]).hexdigest())
            if name in guarded:
                allowed_hashes.add(sha256(yonai.read(name)).hexdigest())
            if current_hash not in allowed_hashes:
                raise ValueError(f"Update must be merged with the newer copy of {name}")
        yonai_parts = [yonai]
        for number in range(2, 13):
            path = root / f"Yonai_Website_Update_{number:02d}.zip"
            if path.is_file():
                yonai_parts.append(stack.enter_context(ZipFile(path)))
        yonai_names = set()
        offline = yonai_manifest.get("offline_manual", {})
        manual_members = offline.get("members", [])
        manual_parts = {}
        if manual_members != [f"yonai-offline-parts/{i:02d}.bin" for i in range(len(manual_members))]:
            raise ValueError("Unexpected offline manual part names")
        for part in yonai_parts:
            for entry in part.infolist():
                name = entry.filename
                if entry.is_dir() or name == yonai_metadata:
                    continue
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or name in references or name in yonai_names:
                    raise ValueError(f"Unexpected Yonai update path: {name}")
                yonai_names.add(name)
                if name in manual_members:
                    manual_parts[name] = part.read(name)
                    continue
                if name in guarded:
                    current = updates.get(name, base).read(name)
                    if sha256(current).hexdigest() not in {guarded[name], sha256(part.read(name)).hexdigest()}:
                        raise ValueError(f"Yonai update must be merged with the newer copy of {name}")
                elif not name.startswith("works/yonai-mitsumasa/"):
                    raise ValueError(f"Yonai update has no replacement guard: {name}")
                updates[name] = part
        if offline:
            manual_name = "works/yonai-mitsumasa/Yonai_Mitsumasa_180s_Manual_v2.html"
            if offline["path"] != manual_name or manual_name in updates or manual_name in references:
                raise ValueError("Unexpected offline manual destination")
            manual = b"".join(manual_parts[part] for part in manual_members)
            if sha256(manual).hexdigest() != offline["sha256"]:
                raise ValueError("Offline manual content failed verification")
            references[manual_name] = manual
        cover_pages = stack.enter_context(ZipFile(root / "Biography_Cover_Player_Update.zip"))
        cover_paths = (
            "index.html",
            "people/index.html",
            "people/jp/index.html",
            "people/us/index.html",
            "works/openings/index.html",
            "works/inoue/index.html",
            "works/macarthur/index.html",
            "works/yonai-mitsumasa/index.html",
            "covers/cover-player.css",
            "site-music.js",
        )
        if set(cover_pages.namelist()) != set(cover_paths):
            raise ValueError("Unexpected cover player update paths")
        for name in cover_paths:
            references[name] = cover_pages.read(name)
        music = respect_portrait_data_saver(references["site-music.js"])
        portrait_end = b"    video.addEventListener('ended', () => restoreCover(), listeners);"
        if music.count(portrait_end) != 1:
            raise ValueError("Unexpected catalogue portrait player")
        references["site-music.js"] = music.replace(
            portrait_end,
            ("    card.addEventListener('keydown', event => {\n"
             "      if (event.key !== 'Escape' || document.fullscreenElement || video.webkitDisplayingFullscreen) return;\n"
             "      event.preventDefault();\n"
             "      restoreCover('已停止播放封面。');\n"
             "    }, listeners);\n").encode("utf-8") + portrait_end,
        )
        inoue_page = "works/inoue/index.html"
        mobile_figure = b".layout figure{width:min(100%,260px)}"
        references[inoue_page] = references[inoue_page].replace(
            mobile_figure, b".layout figure{width:min(100%,360px);margin-inline:auto}", 1
        )
        references[inoue_page] = re.sub(
            rb'(<a href="/works/eight-reference/i-([0-9]{2})\.webp" download)>(?=<img\b)',
            lambda match: match[1] + f' aria-label="下載第 {match[2].decode("ascii")} 鏡八宮格視覺試畫">'.encode(),
            references[inoue_page],
        )
        references[inoue_page] = references[inoue_page].replace(
            b'class="inoue-board-view"', b'class="inoue-board-view work-button"'
        )
        oda_page = "works/oda-nobunaga/index.html"
        references[oda_page] = re.sub(
            rb'(<img src="assets/shot-[0-9]{2}-main\.webp")(?= alt=)',
            rb'\1 width="1080" height="1920"',
            updates.get(oda_page, base).read(oda_page),
        )
        for slug in ("inoue", "macarthur", "yonai-mitsumasa"):
            for suffix in ("20261204.mp4", "voice.m4a"):
                name = f"covers/{slug}-intro-{suffix}"
                references[name] = (root / name).read_bytes()
        for name in CARD_PAGES + ("people/catalog.json",):
            source = references[name] if name in references else updates.get(name, base).read(name)
            transform = update_catalog if name == "people/catalog.json" else update_cards
            references[name] = transform(source)
        for name in ("biography-tools.js", "biography-tools.css", "shot-assets.js", "shot-assets.css", "site-audit.js", "site-audit.css"):
            references[name] = (root / name).read_bytes()
        references["shot-titles/cards.js"] = (root / "shot-titles/cards.js").read_bytes()

        yelu_prefix = "works/yelu-chucai/"
        yelu_opening = "/" + yelu_prefix + "assets/Yelu_Chucai_Opening_9x16.png"
        yelu_url = "/" + yelu_prefix
        yelu_summary = "從中原牧地之議到拒奉空白詔令，看耶律楚材如何以稅制與民生回應朝廷的權力交鋒。"
        yelu_meta = "3 分鐘 · 23 鏡 · 製作中"
        with ZipFile(root / "Yelu_Website_Update_01.zip") as yelu:
            for entry in yelu.infolist():
                name = entry.filename
                if entry.is_dir() or not name.startswith(yelu_prefix) or ".." in Path(name).parts:
                    raise ValueError(f"Unexpected Yelu update path: {name}")
                if name in references or name in updates or name in base.namelist():
                    raise ValueError(f"Duplicate Yelu update path: {name}")
                references[name] = yelu.read(entry)
        for name in (yelu_prefix + "index.html", yelu_opening[1:],
                     yelu_prefix + "Yelu_Chucai_180s_Manual_R3.html"):
            if name not in references:
                raise ValueError(f"Missing Yelu published file: {name}")
        # Keep the R3 web page and self-contained download on the same copy behavior.
        yelu_copy_original = (
            '  if(document.execCommand("copy")){status(button,"已複製全文");'
            'if(field.id==="all-text"){field.hidden=true;field.style.display="none";}}'
        ).encode("utf-8")
        yelu_copy_supported = '''  let copied=false;
  try{copied=document.execCommand?.("copy")===true;}catch{}
  if(copied){
    status(button,"已複製全文");
    if(field.id==="all-text"){
      field.hidden=true;
      field.style.display="none";
      button.focus({preventScroll:true});
    }
  }'''.encode("utf-8")
        for name in (yelu_prefix + "index.html", yelu_prefix + "Yelu_Chucai_180s_Manual_R3.html"):
            references[name] = references[name].replace(yelu_copy_original, yelu_copy_supported, 1)

        yelu_image = (
            f'<img width="1080" height="1920" src="{yelu_opening}" '
            'alt="耶律楚材 9:16 金框開場卡" loading="lazy" decoding="async">'
        )
        yelu_card = (
            '<article class="issue" id="yelu-chucai"><div class="issue-photo">'
            f'<a href="{yelu_url}#opening">{yelu_image}</a></div><div class="issue-body">'
            '<p class="eyebrow">蒙古帝國 · 1229–1244</p><h3>耶律楚材</h3>'
            '<p class="issue-question">留民，方能守土</p>'
            f'<p class="issue-description">{yelu_summary} {yelu_meta}</p>'
            f'<div class="inline-links"><a href="{yelu_url}">開啟人物誌</a>'
            f'<a href="{yelu_url}#opening">3 秒開場卡</a></div></div></article>'
        )
        yelu_figure = (
            f'<figure id="yelu-chucai"><a href="{yelu_opening}">{yelu_image}</a>'
            f'<figcaption><a href="{yelu_url}">耶律楚材</a> · '
            f'<a href="{yelu_url}#opening">3 秒開場卡與下載</a></figcaption></figure>'
        )
        for name, tag, card in (
            ("index.html", "article", yelu_card),
            ("people/index.html", "article", yelu_card),
            ("works/openings/index.html", "figure", yelu_figure),
        ):
            if name == "index.html":
                anchor = rb'<article class="issue" id="yonai-mitsumasa"[^>]*>'
            else:
                anchor = rb'<' + tag.encode() + rb'\b[^>]*\bid="chinggis-khan"[^>]*>'
            references[name], count = re.subn(
                anchor, lambda match: card.encode("utf-8") + b"\n" + match[0], references[name]
            )
            if count != 1:
                raise ValueError(f"Expected one Yelu catalogue insertion point: {name}")
        home_people_link = b'<a class="cover-link" href="/people/">'
        home_yelu_link = (
            f'<a class="cover-link" href="{yelu_url}">新作：耶律楚材</a>\n        '.encode("utf-8")
        )
        if references["index.html"].count(home_people_link) != 1:
            raise ValueError("Expected one homepage cover link to the people catalogue")
        references["index.html"] = references["index.html"].replace(
            home_people_link, home_yelu_link + home_people_link, 1
        )
        people_catalog = json.loads(references["people/catalog.json"])
        people_catalog["countries"].setdefault("mn", "蒙古帝國")
        people_catalog["works"].append({
            "country": "mn", "image": yelu_opening, "meta": yelu_meta,
            "name": "耶律楚材", "text": yelu_summary, "url": yelu_url,
        })
        references["people/catalog.json"] = (json.dumps(people_catalog, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

        public_paths = set(base.namelist()) | updates.keys() | references.keys()
        references["site-audit-files.json"] = json.dumps(
            sorted(name for name in public_paths if re.search(r"\.(?:webp|png|avif|jpe?g|gif|mp4|webm|mov|m4v|m4a|mp3|wav|oga|ogg|aac|flac)$", name, re.I)),
            ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        audit_markup = """
<details class="site-audit" id="site-audit">
  <summary>全站缺件與頁面差異</summary>
  <p>比對人物冊的作品頁。站內素材路徑會對照發布清單，外部連結與畫面細節仍需另行驗證。</p>
  <div class="site-audit-controls">
    <select aria-label="篩選檢查結果">
      <option value="all">全部作品</option><option value="missing">有圖資缺件</option>
      <option value="layout">有頁面差異</option><option value="broken">有未發布路徑</option>
      <option value="failed">未能檢查</option>
    </select>
    <button type="button">重新檢查</button>
    <output role="status"></output>
  </div>
  <div class="site-audit-results"></div>
</details>
""".encode("utf-8")
        work_pages = {name for name in public_paths
                      if re.fullmatch(r"works/[a-z-]+/(?:battle/|storyboard/)?index\.html", name)}
        board_original_pages = {
            "works/macarthur/index.html",
            "works/lee-teng-hui/index.html",
            "works/yamamoto/battle/index.html",
        }
        for name in set(CARD_PAGES) | work_pages:
            source = references[name] if name in references else updates.get(name, base).read(name)
            source = re.sub(
                rb'src="/shot-titles/cards\.js(?:\?v=[^"]*)?"',
                b'src="/shot-titles/cards.js?v=download-feedback"',
                source,
            )
            if name == "works/chiang-kai-shek/index.html":
                preview_changes = (
                    (b"  for (const board of document.querySelectorAll('.beat-board')) {",
                     b"  let stopCurrentPreview;\n  for (const board of document.querySelectorAll('.beat-board')) {"),
                    (b"      timer = null;\n      for (const cell of cells)",
                     b"      timer = null;\n      if (stopCurrentPreview === stop) stopCurrentPreview = undefined;\n      for (const cell of cells)"),
                    ("      if (timer) return stop('已停止');\n      const start = performance.now();".encode(),
                     "      if (timer) return stop('已停止');\n      stopCurrentPreview?.('已停止');\n      const start = performance.now();".encode()),
                    (b"      timer = setInterval(tick,80);\n      tick();",
                     b"      timer = setInterval(tick,80);\n      stopCurrentPreview = stop;\n      tick();"),
                )
                for original, updated in preview_changes:
                    if source.count(original) != 1:
                        raise ValueError("Unexpected Chiang storyboard preview script")
                    source = source.replace(original, updated, 1)
            if name == "works/yamamoto/battle/index.html":
                source = re.sub(
                    rb'(<button type="button" data-eight-copy="#prompt-([0-9]{2})")>',
                    lambda match: match[1] + f' aria-label="複製全文（第 {match[2].decode("ascii")} 鏡 Seedance 指令）">'.encode(),
                    source,
                )
            if name in board_original_pages:
                # Thumbnails keep their destination and show the same warning in text and in the link name.
                source = re.sub(
                    rb'(<a [^>]*target="_blank"[^>]*aria-label=")(' +
                    r'放大第 [0-9]{2} 鏡八宮格'.encode() +
                    rb')(">)(<img [^>]*>)(</a>)',
                    rb'\1\2' + '（另開分頁）'.encode() + rb'\3\4<small>\2' +
                    '（另開分頁）'.encode() + rb'</small>\5',
                    source,
                )
            style = b'<link rel="stylesheet" href="/biography-tools.css?v=8" data-web-only>\n'
            script = b'<script defer src="/biography-tools.js?v=19" data-web-only></script>\n'
            if name in CARD_PAGES:
                style += b'<link rel="stylesheet" href="/site-audit.css?v=3" data-web-only>\n'
            if name == "people/index.html":
                marker = b'<div class="issue-grid" id="all-people">'
                if marker not in source:
                    raise ValueError("Missing people catalogue for site audit")
                source = source.replace(marker, audit_markup + marker, 1)
                source = source.replace(b'href="#all-people">', 'href="#site-audit">全站檢查</a><a href="#all-people">'.encode("utf-8"), 1)
            if name in work_pages or name in CARD_PAGES:
                if name in work_pages:
                    style += b'<link rel="stylesheet" href="/shot-assets.css?v=2" data-web-only>\n'
                script += b'<script defer src="/shot-assets.js?v=12" data-web-only></script>\n'
            if name in CARD_PAGES:
                script += b'<script defer src="/site-audit.js?v=6" data-web-only></script>\n'
            if b"</head>" in source:
                source = source.replace(b"</head>", style + b"</head>", 1)
            else:
                script = style + script
            references[name] = (source.replace(b"</body>", script + b"</body>", 1)
                                if b"</body>" in source else source + b"\n" + script)
        for name in catalogue_pages:
            source = references[name] if name in references else updates.get(name, base).read(name)
            source = re.sub(
                rb'<video\b(?=[^>]*\bhidden(?:\s|>))(?=[^>]*\bpreload="none")[^>]*>',
                lambda match: match[0].replace(b' poster="', b' data-cover-poster="', 1),
                source,
            )
            references[name] = source.replace(b"</body>", cover_posters_script + b"</body>", 1)
        for name in set(base.namelist()) | updates.keys() | references.keys():
            if not name.endswith(".html"):
                continue
            source = references[name] if name in references else updates.get(name, base).read(name)
            if b"data-portrait-open" not in source:
                continue
            revised = re.sub(
                rb'(src="/site-music\.js\?v=[^"]+)"',
                rb'\1-save-data"',
                source,
            )
            if revised != source:
                references[name] = revised
        # Only the newest clipboard attempt may change a copy button's feedback or focus.
        eight_grid = "works/eight-grid.js"
        grid = references.get(eight_grid) or updates.get(eight_grid, base).read(eight_grid)
        anchors = (
            b"    let manualCopy;\n    button.addEventListener('click', async () => {",
            b"        await navigator.clipboard.writeText(text);\n        copied = true;\n      } catch {",
        )
        if any(grid.count(anchor) != 1 for anchor in anchors):
            raise ValueError("Unexpected eight-grid clipboard handlers")
        grid = grid.replace(
            anchors[0],
            b"    let manualCopy, copyAttempt = 0;\n    button.addEventListener('click', async () => {\n"
            b"      const attempt = ++copyAttempt;",
        ).replace(
            anchors[1],
            b"        await navigator.clipboard.writeText(text);\n"
            b"        if (attempt !== copyAttempt) return;\n"
            b"        copied = true;\n      } catch {\n"
            b"        if (attempt !== copyAttempt) return;",
        )
        references[eight_grid] = grid
        with ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=6) as assembled:
            for entry in base.infolist():
                if entry.filename not in updates and entry.filename not in references:
                    assembled.writestr(entry, base.read(entry))
            for name, archive in updates.items():
                if name not in references:
                    assembled.writestr(name, archive.read(name))
            for name, content in references.items():
                assembled.writestr(name, content)
    out.replace(site)
    print(f"Assembled biography-site.zip with {len(updates)} updated files.")
finally:
    out.unlink(missing_ok=True)
