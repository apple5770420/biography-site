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
        for slug in ("inoue", "macarthur", "yonai-mitsumasa"):
            for suffix in ("20261204.mp4", "voice.m4a"):
                name = f"covers/{slug}-intro-{suffix}"
                references[name] = (root / name).read_bytes()
        for name in CARD_PAGES + ("people/catalog.json",):
            source = references[name] if name in references else updates.get(name, base).read(name)
            transform = update_catalog if name == "people/catalog.json" else update_cards
            references[name] = transform(source)
        for name in ("biography-tools.js", "biography-tools.css", "shot-assets.js", "shot-assets.css"):
            references[name] = (root / name).read_bytes()
        public_paths = set(base.namelist()) | updates.keys() | references.keys()
        work_pages = {name for name in public_paths
                      if re.fullmatch(r"works/[a-z-]+/(?:battle/|storyboard/)?index\.html", name)}
        for name in set(CARD_PAGES) | work_pages:
            source = references[name] if name in references else updates.get(name, base).read(name)
            style = b'<link rel="stylesheet" href="/biography-tools.css?v=5" data-web-only>\n'
            script = b'<script defer src="/biography-tools.js?v=14" data-web-only></script>\n'
            if name in work_pages:
                style += b'<link rel="stylesheet" href="/shot-assets.css?v=1" data-web-only>\n'
                script += b'<script defer src="/shot-assets.js?v=1" data-web-only></script>\n'
            if b"</head>" in source:
                source = source.replace(b"</head>", style + b"</head>", 1)
            else:
                script = style + script
            references[name] = (source.replace(b"</body>", script + b"</body>", 1)
                                if b"</body>" in source else source + b"\n" + script)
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
