"""Assemble the existing Pages ZIP with independently uploaded update archives."""
from base64 import b64encode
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
        wen_page = "works/wen-tianxiang/index.html"
        wen_source = references.get(wen_page, updates.get(wen_page, base).read(wen_page))
        wen_video = rb'(<video\b[^>]*\bpreload=")metadata(" src="[^"]*/Wen_Tianxiang_Intro\.mp4")'
        references[wen_page], wen_count = re.subn(wen_video, rb'\g<1>none\2', wen_source)
        if wen_count != 1:
            raise ValueError("Unexpected Wen Tianxiang opening video markup")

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
        # The two Inoue board layouts use the same event before starting a preview.
        inoue_previews = (
            ("let stopCurrentBeatPreview\n",
             "let stopCurrentBeatPreview\n"
             "document.addEventListener('biography-stop-board-preview', () => stopCurrentBeatPreview?.(-1))\n"),
            ("    stopCurrentBeatPreview?.(0)\n    stopCurrentBeatPreview = stopPreview",
             "    document.dispatchEvent(new Event('biography-stop-board-preview'))\n"
             "    stopCurrentBeatPreview = stopPreview"),
            ("    output.value = String(index).padStart(2, '0') + ' 秒'\n    if (frame && index < 8)",
             "    output.value = index < 0 ? '已停止預演' : String(index).padStart(2, '0') + ' 秒'\n"
             "    if (frame && index >= 0 && index < 8)"),
        )
        for old, new in inoue_previews:
            old_bytes = old.encode()
            if references[inoue_page].count(old_bytes) != 1:
                raise ValueError("Unexpected Inoue board preview")
            references[inoue_page] = references[inoue_page].replace(old_bytes, new.encode(), 1)
        oda_page = "works/oda-nobunaga/index.html"
        references[oda_page] = re.sub(
            rb'(<img src="assets/shot-[0-9]{2}-main\.webp")(?= alt=)',
            rb'\1 width="1080" height="1920"',
            updates.get(oda_page, base).read(oda_page),
        )
        # Reserve each board's original aspect ratio while the image loads.
        oda_board_sizes = (
            (850, 1273), (900, 1200), (810, 1440), (810, 1440), (810, 1440), (850, 1275),
            (810, 1440), (900, 1439), (900, 1350), (760, 1350), (850, 1275), (810, 1440),
            (900, 1350), (810, 1440), (810, 1440), (850, 1275), (850, 1275), (900, 1439),
            (900, 1439), (850, 1133), (810, 1440), (850, 1133),
        )
        oda_boards = rb'(<img src="assets/shot-([0-9]{2})-board\.webp")(?= alt=)'
        if [int(number) for _, number in re.findall(oda_boards, references[oda_page])] != list(range(1, 23)):
            raise ValueError("Unexpected Oda eight-panel board markup")

        def oda_board_size(match):
            width, height = oda_board_sizes[int(match[2]) - 1]
            return match[1] + f' width="{width}" height="{height}"'.encode()

        references[oda_page] = re.sub(oda_boards, oda_board_size, references[oda_page])
        oda_full_copy = (
            (
                'data-copy="all">複製 22 鏡全文</button></div></section>',
                'data-copy="all">複製 22 鏡全文</button></div>\n'
                '<div id="full-copy-manual" hidden>\n'
                '<label for="full-copy-fallback">手動複製 22 鏡 Seedance 全文</label>\n'
                '<textarea id="full-copy-fallback" readonly></textarea>\n'
                '</div></section>',
            ),
            (
                "async function copyText(text) {",
                "async function copyText(text, canMoveFocus) {",
            ),
            (
                "  const field = document.createElement('textarea');\n  field.value = text;",
                "  if (!canMoveFocus()) return false;\n"
                "  const previousFocus = document.activeElement;\n"
                "  const field = document.createElement('textarea');\n"
                "  field.value = text;",
            ),
            (
                "    field.remove();\n  }\n}",
                "    field.remove();\n"
                "    previousFocus?.focus({ preventScroll: true });\n"
                "  }\n}",
            ),
            (
                "document.addEventListener('click', async (event) => {\n"
                "  const button = event.target.closest('[data-copy]');\n"
                "  if (!button) return;",
                "let copyAttempt = 0;\n"
                "document.addEventListener('click', async (event) => {\n"
                "  const button = event.target.closest('[data-copy]');\n"
                "  if (!button) return;\n"
                "  const attempt = ++copyAttempt;\n"
                "  const previousFocus = document.activeElement;\n"
                "  const canMoveFocus = () => attempt === copyAttempt && document.activeElement === previousFocus;",
            ),
            (
                "    copied = await copyText(text);",
                "    copied = await copyText(text, canMoveFocus);",
            ),
            (
                "  button.focus({ preventScroll: true });\n  showStatus(copied",
                "  if (attempt !== copyAttempt) return;\n"
                "  if (target === 'all') {\n"
                "    const manual = document.getElementById('full-copy-manual');\n"
                "    manual.hidden = copied;\n"
                "    if (!copied) {\n"
                "      const field = document.getElementById('full-copy-fallback');\n"
                "      field.value = text;\n"
                "      if (canMoveFocus()) {\n"
                "        field.focus();\n"
                "        field.setSelectionRange(0, text.length);\n"
                "        showStatus('已選取 22 鏡全文，可手動複製。');\n"
                "      } else {\n"
                "        showStatus('時間軸下方已提供 22 鏡全文，可手動複製。');\n"
                "      }\n"
                "      return;\n"
                "    }\n"
                "  }\n"
                "  showStatus(copied",
            ),
        )
        for old, new in oda_full_copy:
            old_bytes = old.encode()
            if references[oda_page].count(old_bytes) != 1:
                raise ValueError("Unexpected Oda full-copy markup or handler")
            references[oda_page] = references[oda_page].replace(old_bytes, new.encode(), 1)
        xu_da_page = "works/xu-da/index.html"
        xu_da, board_count = re.subn(
            rb'(<img class="board-overview" src="[^"]+/xu-da-board-[0-9]{2}\.webp")(?= alt=)',
            rb'\1 width="1774" height="887"',
            updates.get(xu_da_page, base).read(xu_da_page),
        )
        if board_count != 23:
            raise ValueError("Unexpected Xu Da eight-panel board markup")
        references[xu_da_page] = xu_da
        duan_page = "works/duan-qirui/index.html"
        duan_source = updates.get(duan_page, base).read(duan_page)
        duan_board_sizes = (
            (1086, 1448), (1086, 1448), (941, 1672), (1440, 960), (1182, 1330), (941, 1672),
            (1024, 1536), (1086, 1448), (1086, 1448), (941, 1672), (941, 1672), (941, 1672),
            (1440, 960), (1440, 960), (1440, 960), (1086, 1448), (1086, 1448), (1024, 1536),
            (992, 1586), (1024, 1536), (1024, 1536), (1086, 1448), (1086, 1448),
        )
        duan_boards = rb'(<figure class="asset-board")>(<img id="shot-([0-9]{2})-board")(?= alt=)'
        if [int(number) for _, _, number in re.findall(duan_boards, duan_source)] != list(range(1, 24)):
            raise ValueError("Unexpected Duan Qirui eight-panel board markup")

        def duan_board_markup(match):
            number = match[3].decode("ascii")
            width, height = duan_board_sizes[int(number) - 1]
            anchor = f' id="work-board-{number}" data-board-number="{number}">'.encode()
            return match[1] + anchor + match[2] + f' width="{width}" height="{height}"'.encode()

        duan_source = re.sub(duan_boards, duan_board_markup, duan_source)
        # Board images use their own size hints. Other images retain the portrait layout.
        duan_source = duan_source.replace(
            b".assets figure img{aspect-ratio:9/16;object-fit:contain}",
            b".assets figure img{object-fit:contain}.assets figure:not(.asset-board) img{aspect-ratio:9/16}",
            1,
        )
        references[duan_page] = duan_source.replace(b".assets .asset-board img{aspect-ratio:auto}", b"", 1)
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
        yelu_copy_start = b"async function copy(button,field,value){"
        yelu_copy_end = b'document.addEventListener("click",event=>{'
        yelu_copy_supported = '''let latestCopyRequest = 0;
async function copy(button, field, value) {
  const request = ++latestCopyRequest;
  function showSuccess() {
    status(button, "已複製全文");
    if (field.id === "all-text" && !field.hidden) {
      const hadFocus = document.activeElement === field;
      field.hidden = true;
      field.style.display = "none";
      if (hadFocus) button.focus({preventScroll: true});
    }
  }
  try {
    await navigator.clipboard.writeText(value);
    if (request === latestCopyRequest) showSuccess();
    return;
  } catch {}
  if (request !== latestCopyRequest) return;
  field.hidden = false;
  field.style.display = "block";
  field.value = value;
  field.focus();
  field.select();
  let copied = false;
  try { copied = document.execCommand?.("copy") === true; } catch {}
  if (copied) showSuccess();
  else status(button, "已選取全文，可手動複製");
}
'''.encode("utf-8")
        for name in (yelu_prefix + "index.html", yelu_prefix + "Yelu_Chucai_180s_Manual_R3.html"):
            page = references[name]
            if page.count(yelu_copy_start) != 1 or page.count(yelu_copy_end) != 1:
                raise ValueError(f"Unexpected Yelu clipboard markup: {name}")
            before_copy, copy_and_after = page.split(yelu_copy_start, 1)
            _, after_copy = copy_and_after.split(yelu_copy_end, 1)
            references[name] = before_copy + yelu_copy_supported + yelu_copy_end + after_copy

        yelu_filter_label = b'</label><ul id="material-links">'
        yelu_filter_caption = '只看缺件或待修'.encode("utf-8")
        yelu_visual_caption = '只看缺少圖件的分鏡'.encode("utf-8")
        yelu_filter_status = (
            b'</label><p id="material-filter-status" role="status" aria-atomic="true"></p>'
            b'<ul id="material-links">'
        )
        yelu_filter_script = '''const missingOnly = document.querySelector("#missing-only");
const materialLinks = document.querySelector("#material-links");
const materialStatus = document.querySelector("#material-filter-status");
function updateMaterialStatus() {
  const total = materialLinks.querySelectorAll(":scope > li").length;
  const complete = materialLinks.querySelectorAll(':scope > li[data-visuals-present="yes"]').length;
  const missing = total - complete;
  if (!missingOnly.checked) {
    materialStatus.textContent = `顯示全部 ${total} 鏡。`;
  } else if (missing) {
    materialStatus.textContent = `顯示 ${missing}／${total} 鏡（缺少圖件）。`;
  } else {
    materialStatus.textContent = `${total} 鏡圖件皆已齊備。取消勾選可查看全部分鏡。`;
  }
}
missingOnly.addEventListener("change", updateMaterialStatus);
updateMaterialStatus();
'''.encode("utf-8")
        yelu_script_start = b'<script>const prompts='
        for name in (yelu_prefix + "index.html", yelu_prefix + "Yelu_Chucai_180s_Manual_R3.html"):
            page = references[name]
            if any(page.count(needle) != 1 for needle in
                   (yelu_filter_label, yelu_filter_caption, yelu_script_start)):
                raise ValueError(f"Unexpected Yelu materials markup: {name}")
            page = page.replace(yelu_filter_caption, yelu_visual_caption, 1)
            references[name] = page.replace(yelu_filter_label, yelu_filter_status, 1).replace(
                yelu_script_start, b'<script>' + yelu_filter_script + b'const prompts=', 1,
            )

        # Reserve the real asset ratio before lazy WebP decoding on the work page and offline manual.
        for filename, width, height in (
            ("shot-01-main.webp", 1080, 1920),
            ("shot-03-main.webp", 1080, 1920),
            ("shot-03-board.webp", 1024, 1536),
            ("shot-09-main.webp", 1080, 1920),
            ("shot-10-main.webp", 1080, 1920),
            ("shot-16-main.webp", 1080, 1920),
            ("shot-20-main.webp", 1080, 1920),
        ):
            asset = f"assets/{filename}"
            embedded = b"data:image/webp;base64," + b64encode(references[yelu_prefix + asset])
            for page, source in (
                ("index.html", asset.encode("ascii")),
                ("Yelu_Chucai_180s_Manual_R3.html", embedded),
            ):
                name = yelu_prefix + page
                needle = b'<img src="' + source + b'"'
                if references[name].count(needle) != 1:
                    raise ValueError(f"Unexpected Yelu image markup: {page} {filename}")
                size = f'<img width="{width}" height="{height}"'.encode("ascii")
                references[name] = references[name].replace(needle, size + needle[4:], 1)

        yelu_camera = (
            "低位橫移開場。貼著席沿由左向右越過兩層衣襬，讓木籌從近景越向侍者。拖雷發話時抬到斜側雙人中景，楚材接話才將焦點從手移到眼。尾拍收在半空木籌，保留拖雷與楚材的位置。木籌停止的方向接第 02 鏡察合台收袖；以一聲短木響帶到下一鏡。",
            "從察合台袖口近景退至與楚材等高的雙人中景；察合台質疑時兩人同高，楚材答話時沿同側移出空席，讓眾人列席成為背景。句尾降到腳與席線，等右腳越線再收鏡。席線斜角接第 03 鏡地圖折線，腳步聲止於切點。",
            "斜俯貼圖起鏡，沿別迭的指尖掠過草地，停在被袖口遮住的坊田。移到與桌緣平行，改用近、中、遠三層包含帳冊、別迭側臉與楚材。帳冊滑入才推近，末句保留楚材口型與別迭抬眼。帳冊壓住圖角的鈍聲接第 04 鏡秤砣靠近冊頁。",
            "由秤砣與粗布鹽袋的近景斜升至窩闊台肩後，把帳本留在豎幅中下方，楚材的臉在上。楚材逐一指出三路時，用短距焦點遞進跟著指尖，停留在鹽與秤的實物。守在同一側，末句收完才留汗挪砣的動作。秤砣移開後露出的冊頁接第 05 鏡草案的紙角。",
            "從書吏手心與草案之間的空隙以窄景深起鏡，沿別迭袖口外緣低推；他問完，改讓紙沿畫面縱深滑向窩闊台。窩闊台掌覆草案後鎖鏡，楚材說完仍可見。以壓紙的悶聲對接第 06 鏡官署扣住冊角；帳內和官署保留不同光色。",
            "以官署窗格的斜影開場，橫越一根立柱，拍出武官把冊角扣在近景。武官講完，向側前滑半個身位，讓文吏從欄柱後顯露；楚材說話保持正側臉。末段焦點落在兩手交冊的中近景。冊脊沿右上方向抬起，接第 07 鏡木箱抬進帳內。",
            "從木箱角的齊膝低視點伴隨吏員進帳，繞箱短弧抬升，依序顯露廩籍、絲帛和銀錠。楚材退出前景時，攝影機留在箱側，眼線轉到汗的手。留一段安靜畫面讓汗親自揭頁。揭頁的紙聲延到第 08 鏡，同一方向接一排待填欄位。",
            "以文吏背後的深景構圖起鏡，冊欄近、武僚來勢在中、汗在遠。武僚前跨時攝影機微退保留距離；楚材指出欄位時，焦點靠近紙面再回到汗的眼線。命令收住後穩在落筆的手上。用乾筆劃過紙面的聲音，預先帶入第 09 鏡帳外的布旗聲。",
            "從帳口外的汴梁遠城輪廓望進近景使者肩頭，隨他入帳以帳簾作一次自然遮幅。遮幅後接在使者身側，同方向帶出軍報、汗與楚材；使者與楚材分別發話時各保留清楚側臉。末段收在汗轉向楚材。軍報在桌上的折角接第 10 鏡汗拇指壓住城圖。",
            "從汗拇指與城圖折邊的斜側近景起鏡，汗問完才沿翻起的圖紙滑過，圖紙落下時帶出坊巷。由坊巷拉焦到楚材的側臉；3.8～6.8 秒完整保留反問，最後半拍才讀汗鬆手。末幀讓軍令留在原位，接第 11 鏡帳燈掠過軍令側緣。",
            "燈芯近景先留一息，再沿使者問話的方向轉成側逆光雙人構圖。楚材轉而談城中工匠時保持攝影機速度放慢，以窄景深把使者推回虛焦；句尾收住才切到汗抬兩指。兩指的定勢接第 12 鏡同側指向候命書吏。",
            "0.0～2.1 秒從軍使肩後低推，汗與書吏分在畫面遠近兩層；2.1～3.2 秒隨汗的眼線掠過楚材，斜移至候命書吏。3.2～6.4 秒保持汗側臉與懸筆同框，手腕固定。6.4 秒後才落墨，軍使退開才讓出縱深。以紙上墨線接第 13 鏡城門縫，先帶一聲遠門軸。",
            "孩子眼高的低位鏡頭由窄門內側帶出女工抱著工具盒。門吏示意後，從側跟轉成背跟，依同一行進方向穿過由黑到亮的門洞；亮處曝光漸開並保留臉的層次。兩人踏進光裡再停。工具盒扣件的聲音接第 14 鏡木籌落在案桌上。",
            "直接俯拍三枚木籌與戶籍紙的關係，待忽都虎提案才從俯視斜降至他的肩後。楚材聚籌時沿案桌一側做小弧移動，不跨爭辯軸。末段靜看忽都虎掌心擋住末籌。第 15 鏡從同一手、同一末籌接起，桌面方向、光和衣袖連續。",
            "從忽都虎壓住末籌的齊桌近景接入。沿兩份冊本的間隙向前，焦點由筆管拉到州縣書吏，再移回楚材說出追查方式的側臉。末拍跟冊到文吏手上，保持接冊方向。戶冊邊線接第 16 鏡分封地圖的筆線，保留紙過木桌的擦聲。",
            "從分封地圖的墨線斜滑，近景諸王手背依序入畫，先用前景手與背景汗交代承諾。楚材提出官徵方案後沿桌側轉不到四分之一圈，讓繳納冊從下面升入圖上。尾幀保留冊不動、諸王收手。由冊繫帶的亮線接第 17 鏡絲端。",
            "絲纖維微距起鏡，向後拉開見左右手、秤桿和楚材，重量變化先在秤桿上讀出。對方問話後改成斜側雙人中近景；楚材說到後人時只壓低音量，讓秤桿的晃動慢慢停。穩在秤端；用器物停下後的短靜接第 18 鏡厚冊滑動聲。",
            "以與案桌同高的側向滑軌跟深色厚冊入畫，淺色薄冊固定在楚材側。2.7 秒後沿冊脊斜抬，拉焦楚材、商人與汗三層眼線。5.9 秒前汗掌覆向厚冊，說完才把畫面重心放回兩冊和停住的手。用汗掌影的暗面接第 19 鏡空席，不令道具變形。",
            "對稱廣角鎖空汗席，留一息後隨卷束向右走。文卷過帷簾時讓布面完整遮住鏡頭，遮幅後以同方向移動接攝政新案，光色改冷。文卷落案後不追人，留楚材起身觀看。卷束陰影退去時，以新案同一紙邊接第 20 鏡空白詔紙。",
            "從紅印的貼紙微距退到詔紙全幅，讓空白先被讀到。移到乃馬真氏外側肩後，依手伸來的先後讓商人手指與楚材壓紙同框。楚材發話時過焦到其側臉，句尾回到不動的紙角。紙角、印的位置和來光方向固定，直接接第 21 鏡同一案面。",
            "從同一紙角作極短平移。乃馬真氏發話時抬到低視點中近景，楚材撤掌後才把焦點交給他側臉，拒行句讀完整。末段回到三人手與詔紙的空隙，商人縮手，無人碰紙。停一拍後用衣袖掠過的暗面區隔第 22 鏡另一次廷議。",
            "以書吏低視點看筆懸空，令官的手先進近景；書吏放筆才隨筆尖下移。起身抬鏡，與楚材同速側移一步，讓他肩線自然切進令官與書吏之間。楚材發話保留眼線，末尾留下令官重新指向與書吏兩手。以筆在木案放平的短響接第 23 鏡琴身露出。",
            "從稽查室門外固定窄幅起鏡，待案官掀布才緩慢前移，不作回憶插入。琴弦的近景拉焦到書卷與書吏扶卷的手，再回到案官懸停、收回的手；最後留琴與書同框。室內氣音先退，保留琴木與紙的輪廓後淡出至黑。",
        )
        for name in (yelu_prefix + "index.html", yelu_prefix + "Yelu_Chucai_180s_Manual_R3.html"):
            markup = references[name].decode("utf-8")
            count = 0

            def revise_yelu_shot(match):
                shot = int(match[2])
                original = match[0]
                revised, changed = re.subn(
                    r'運鏡調度為「[^\n]*',
                    lambda _: '分段運鏡與接鏡｜' + yelu_camera[shot - 1] +
                              ' 本鏡依起幅、變位、落幅完成一個連續事件。下一鏡銜接在剪接端完成，各鏡生成保留起落點，聲音先入只在後製處理。',
                    original,
                )
                if changed != 1:
                    raise ValueError(f"Unexpected camera paragraph in Yelu shot {shot}")
                if shot == 12:
                    for old, new in (
                        ("0.0–1.6 秒　軍使問執行界線。", "0.0–2.1 秒　軍使問執行界線。"),
                        ("1.6–3.3 秒　汗望楚材再轉向書吏。", "2.1–3.2 秒　汗望楚材再轉向書吏。"),
                        ("3.3–5.1 秒　下達界線。", "3.2–6.4 秒　汗說明問罪界線，書吏懸筆。"),
                        ("5.1–8.0 秒　書吏落筆，軍使讓位。", "6.4–8.0 秒　汗閉口後書吏才落筆，軍使讓位。"),
                        (">書吏落筆，軍使讓位<", ">6.4 秒後書吏落筆，軍使讓位<"),
                    ):
                        if revised.count(old) != 1:
                            raise ValueError("Unexpected shot 12 timing marker")
                        revised = revised.replace(old, new, 1)
                if shot in (7, 13, 19, 23):
                    revised = re.sub(
                        r'(演出節拍為「[^\n]*?」)[。 ]*。[^\n]*',
                        lambda m: m[1] + '。全鏡無台詞。讓視線、移重心及指尖接觸交代因果，人物平穩呼吸。把現場聲留給該鏡的物件與行進。',
                        revised,
                        count=1,
                    )
                return revised

            markup, count = re.subn(
                r'(<article class="shot" id="shot-(\d{2})"[^>]*>.*?</article>)',
                revise_yelu_shot, markup, flags=re.S,
            )
            if count != len(yelu_camera):
                raise ValueError(f"Expected all 23 Yelu shot camera directions in {name}")
            references[name] = markup.encode("utf-8")

        # Let readers inspect the published storyboard at its original size.
        yelu_page = yelu_prefix + "index.html"

        def add_yelu_original_link(match):
            caption, filename, shot, label = match.groups()
            path = f"assets/{filename}"
            if yelu_prefix + path not in references:
                raise ValueError(f"Missing Yelu image for original-size view: {filename}")
            return (
                f'<figcaption><a href="{path}" aria-label="查看原圖：第 {shot} 鏡{label}">'
                f'查看原圖</a>{caption}'
            )

        markup, count = re.subn(
            r'<figcaption>(<button type="button" data-image-name="(shot-(\d{2})-(?:main|board)\.webp)">'
            r'下載(含字卡主分鏡|專屬八宮格)</button></figcaption>)',
            add_yelu_original_link, references[yelu_page].decode("utf-8"),
        )
        if count != 2 * len(yelu_camera):
            raise ValueError("Expected one original-size link per Yelu main image and storyboard")
        # Register the published prompts with the shared per-shot copy toolbar.
        markup, prompt_count = re.subn(
            r'(<textarea class="prompt")(?= readonly\b)', r'\1 data-seed', markup,
        )
        if prompt_count != len(yelu_camera):
            raise ValueError("Expected one Seedance prompt per Yelu shot")
        markup, board_count = re.subn(
            r'<figure>(<img\b[^>]*\bsrc="assets/shot-(\d{2})-board\.webp")',
            r'<figure id="work-board-\2">\1', markup,
        )
        if board_count != len(yelu_camera):
            raise ValueError("Expected one shareable storyboard anchor per Yelu shot")
        references[yelu_page] = markup.encode("utf-8")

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
            "works/chiang-ching-kuo/index.html",
            "works/chiang-kai-shek/index.html",
            "works/ito-hirobumi/index.html",
            "works/xu-da/index.html",
            "works/yonai-mitsumasa/index.html",
            "works/macarthur/index.html",
            "works/lee-teng-hui/index.html",
            "works/yamamoto/battle/index.html",
        }
        for name in set(CARD_PAGES) | work_pages:
            source = references[name] if name in references else updates.get(name, base).read(name)
            source = re.sub(
                rb'src="/shot-titles/cards\.js(?:\?v=[^"]*)?"',
                b'src="/shot-titles/cards.js?v=reconnect-preview"',
                source,
            )
            if name == "works/guan-yu/index.html":
                smooth_scroll = b"html {scroll-behavior:smooth}"
                if source.count(smooth_scroll) != 1:
                    raise ValueError("Unexpected Guan Yu scroll style")
                source = source.replace(
                    smooth_scroll, b"@media (prefers-reduced-motion: no-preference) {" + smooth_scroll + b"}", 1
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
            if name in ("works/lee-teng-hui/index.html", "works/chiang-kai-shek/index.html"):
                preview_marker = b"  let stopCurrentPreview;\n"
                if source.count(preview_marker) != 1:
                    raise ValueError(f"Unexpected preview controller: {name}")
                stop_in_background = (
                    "  document.addEventListener('visibilitychange', () => {\n"
                    "    if (document.hidden) stopCurrentPreview?.('切到背景，已停止預演');\n"
                    "  });\n"
                ).encode()
                source = source.replace(preview_marker, preview_marker + stop_in_background, 1)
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
                    r'放大第 [0-9]{2} 鏡(?:完整)?八宮格(?:原圖)?'.encode() +
                    rb')(">)(<img [^>]*>)(</a>)',
                    rb'\1\2' + '（另開分頁）'.encode() + rb'\3\4<small>\2' +
                    '（另開分頁）'.encode() + rb'</small>\5',
                    source,
                )
            style = b'<link rel="stylesheet" href="/biography-tools.css?v=8" data-web-only>\n'
            tools_revision = "wen-prompt-status" if name == wen_page else "19"
            script = f'<script defer src="/biography-tools.js?v={tools_revision}" data-web-only></script>\n'.encode()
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
        eisenhower_page = "works/dwight-eisenhower/index.html"
        eisenhower_source = references.get(eisenhower_page) or updates.get(eisenhower_page, base).read(eisenhower_page)
        eisenhower_images = (
            rb'<img (?![^>]* (?:width|height)=")'
            rb'(?=[^>]* src="/works/(openings/dwight-eisenhower\.png|'
            rb'dwight-eisenhower/assets/[0-9]{2}-(?:main\.webp|base\.webp|overlay\.png|board\.webp))")'
        )

        def eisenhower_image_size(match):
            filename = match[1].rsplit(b"/", 1)[-1]
            if filename.endswith(b"-board.webp"):
                width = 940 if filename in (b"02-board.webp", b"09-board.webp") else 941
                height = 1672
            else:
                width, height = 1080, 1920
            return f'<img width="{width}" height="{height}" '.encode("ascii")

        eisenhower_source, sized_images = re.subn(eisenhower_images, eisenhower_image_size, eisenhower_source)
        if sized_images != 89:
            raise ValueError("Unexpected Eisenhower image markup")
        references[eisenhower_page] = eisenhower_source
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
        copy_focus_changes = (
            ("""      let copied = false;
      try {
        await navigator.clipboard.writeText(text);""",
             """      let copied = false;
      let selectForUser = false;
      const previousFocus = document.activeElement;
      try {
        await navigator.clipboard.writeText(text);"""),
            ("""        const selection = document.createElement('textarea');
        selection.value = text;
        selection.style.cssText = 'position:fixed;left:0;top:0;opacity:0;';
        document.body.append(selection);
        selection.select();
        try { copied = document.execCommand('copy'); } catch {}
        selection.remove();
        button.focus();""",
            """        selectForUser = document.activeElement === previousFocus;
        if (selectForUser) {
          const selection = document.createElement('textarea');
          selection.value = text;
          selection.style.cssText = 'position:fixed;left:0;top:0;opacity:0;';
          document.body.append(selection);
          selection.select();
          try { copied = document.execCommand('copy'); } catch {}
          selection.remove();
          button.focus();
        }"""),
            ("""      if (fields.length === 1) {
        fields[0].focus();
        fields[0].select();
      } else {""",
            """      let field = fields[0];
      if (fields.length !== 1) {"""),
            ("""        manualCopy.focus();
        manualCopy.select();
      }
      status.textContent = '已選取全文，請使用裝置的複製功能';""",
            """        field = manualCopy;
      }
      if (selectForUser) {
        field.focus();
        field.select();
      }
      status.textContent = selectForUser
        ? '已選取全文，請使用裝置的複製功能'
        : '請選取指令全文手動複製';"""),
        )
        # Preserve the viewer's current focus when a delayed clipboard rejection arrives.
        for old, new in copy_focus_changes:
            old_bytes = old.encode()
            if grid.count(old_bytes) != 1:
                raise ValueError("Unexpected clipboard fallback")
            grid = grid.replace(old_bytes, new.encode(), 1)
        grid_previews = (
            ("  let stopPreview = () => {};\n",
             "  let stopPreview = () => {};\n"
             "  document.addEventListener('biography-stop-board-preview', () => stopPreview('已停止預演'));\n"
             "  document.addEventListener('visibilitychange', () => {\n"
             "    if (document.hidden) document.dispatchEvent(new Event('biography-stop-board-preview'));\n"
             "  });\n"),
            ("      stopPreview(wasPlaying ? '已停止預演' : undefined);\n      if (wasPlaying) return;",
             "      if (wasPlaying) {\n"
             "        stopPreview('已停止預演');\n"
             "        return;\n"
             "      }\n"
             "      document.dispatchEvent(new Event('biography-stop-board-preview'));"),
        )
        for old, new in grid_previews:
            old_bytes = old.encode()
            if grid.count(old_bytes) != 1:
                raise ValueError("Unexpected shared board preview")
            grid = grid.replace(old_bytes, new.encode(), 1)
        for name in (inoue_page, "works/macarthur/index.html", "works/yamamoto/battle/index.html"):
            tag = b'src="/works/eight-grid.js"'
            if references[name].count(tag) != 1:
                raise ValueError(f"Unexpected board script link: {name}")
            references[name] = references[name].replace(tag, b'src="/works/eight-grid.js?v=clipboard-focus"', 1)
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
