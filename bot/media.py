"""Картинки (необязательно, бесплатный Pexels) и рендер видео через Remotion."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import requests

from . import RUN_PUBLIC, VIDEO, env, log


UA = {"User-Agent": "JanalyqtarBot/1.0 (Instagram news bot; github.com/Zhangazy-cpu/kz-news-bot)"}


def _openverse(q: str, used: set) -> tuple[str, str] | None:
    """Свободные фото (CC, разрешено коммерческое использование) из Openverse — без ключа."""
    r = requests.get(
        "https://api.openverse.org/v1/images/",
        params={"q": q, "license_type": "commercial", "page_size": 20, "mature": "false"},
        headers=UA,
        timeout=25,
    )
    res = r.json().get("results", []) if r.status_code == 200 else []
    log(f"Openverse «{q}»: {r.status_code}, найдено {len(res)}")
    for it in res:
        if it.get("id") in used or not it.get("url"):
            continue
        used.add(it["id"])
        lic = f"CC {it.get('license', '').upper()} {it.get('license_version', '')}".strip()
        if it.get("license") in ("cc0", "pdm"):
            lic = "CC0"
        who = (it.get("creator") or "").strip()[:30]
        credit = f"Фото: {who} / {lic}" if who else f"Фото: {lic}"
        return (it["url"], it.get("thumbnail") or ""), credit
    return None


def fetch_images(scenes: list[dict]) -> None:
    """Фото фоном для сцен без своего фото: Pexels (если есть PEXELS_API_KEY), иначе Openverse (без ключа)."""
    key = env("PEXELS_API_KEY")
    used = set()
    for i, sc in enumerate(scenes):
        q = sc.pop("imageQuery", None)
        if not q or sc.get("imageFull") or sc.get("lockPhoto") or sc["type"] == "outro":
            continue
        if not key:
            try:
                got = _openverse(q, used)
                path = None
                if got:
                    url, thumb = got[0]
                    path = download_photo(url, f"stock{i}") or (download_photo(thumb, f"stock{i}") if thumb else None)
                if path:
                    sc.update(bgPhoto=path, bgPhotoPos="50% 50%", credit=got[1])
                    if sc["type"] == "photo":
                        sc["image"] = path
            except Exception as e:  # noqa: BLE001
                log("Openverse:", q, e)
            continue
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": q, "orientation": "portrait", "per_page": 5},
                headers={"Authorization": key},
                timeout=20,
            )
            photos = [ph for ph in r.json().get("photos", []) if ph["id"] not in used]
            if not photos:
                continue
            used.add(photos[0]["id"])
            img = requests.get(photos[0]["src"]["large2x"], timeout=30).content
            name = f"stock{i}.jpg"
            (RUN_PUBLIC / name).write_bytes(img)
            sc["bgPhoto"] = f"run/{name}"
            sc["bgPhotoPos"] = "50% 50%"
            sc["credit"] = "Фото: Pexels"
            if sc["type"] == "photo":
                sc["image"] = f"run/{name}"
        except Exception as e:  # noqa: BLE001
            log("стоковое фото не загрузилось:", q, e)


def person_photo(name: str) -> str | None:
    """Портрет известного человека из Wikidata/Wikimedia Commons (свободная лицензия).
    Берём только если в Wikidata это человек с гражданством Казахстана — чтобы не перепутать тёзок."""
    if not name:
        return None
    try:
        for lang in ("kk", "ru", "en"):
            r = requests.get("https://www.wikidata.org/w/api.php", headers=UA, timeout=20, params={
                "action": "wbsearchentities", "search": name, "language": lang, "uselang": lang, "type": "item", "limit": 3, "format": "json"})
            ids = [x["id"] for x in r.json().get("search", [])]
            if not ids:
                continue
            ents = requests.get("https://www.wikidata.org/w/api.php", headers=UA, timeout=20, params={
                "action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"}).json().get("entities", {})
            for qid in ids:
                cl = ents.get(qid, {}).get("claims", {})
                val = lambda p: [c["mainsnak"].get("datavalue", {}).get("value") for c in cl.get(p, [])]  # noqa: E731
                human = any(v and v.get("id") == "Q5" for v in val("P31"))
                kz = any(v and v.get("id") == "Q232" for v in val("P27"))
                files = [v for v in val("P18") if isinstance(v, str)]
                if human and kz and files:
                    url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + files[0].replace(" ", "_") + "?width=1080"
                    got = download_photo(url, "person")
                    if got:
                        log(f"портрет: {name} → {files[0]}")
                        return got
            break
    except Exception as e:  # noqa: BLE001
        log("портрет не найден:", name, e)
    return None


def download_photos(urls: list[str]) -> list[str]:
    out = []
    for i, u in enumerate(dict.fromkeys(x for x in urls if x)):
        got = download_photo(u, f"news{i}")
        if got:
            out.append(got)
        if len(out) >= 5:
            break
    return out


def download_photo(url: str, name: str = "news") -> str | None:
    """Скачивает фото новости в public/run/ (с проверкой, что это картинка нормального размера)."""
    if not url:
        return None
    try:
        m = re.match(r"https://upload\.wikimedia\.org/wikipedia/commons/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/?]+)", url)
        if m:  # Википедия: берём через FilePath с нужной шириной (меньше нагрузка, нет 429)
            url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + m.group(1) + "?width=1080"
        polite = any(h in url for h in ("wiki", "openverse"))
        r = requests.get(url, timeout=30, headers=UA if polite else {"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image") or len(r.content) < 8000:
            log("фото не подошло:", url, r.status_code, len(r.content))
            return None
        RUN_PUBLIC.mkdir(parents=True, exist_ok=True)
        ext = "png" if "png" in r.headers["content-type"] else "webp" if "webp" in r.headers["content-type"] else "jpg"
        (RUN_PUBLIC / f"{name}.{ext}").write_bytes(r.content)
        log("фото новости:", url)
        return f"run/{name}.{ext}"
    except requests.RequestException as e:
        log("фото не скачалось:", e)
        return None


def _npx(args: list[str]) -> None:
    cmd = ["npx", "--no-install", "remotion", *args, "--log=warn"]
    chrome = env("CHROME_PATH")
    if chrome:
        cmd.append(f"--browser-executable={chrome}")
    subprocess.run(cmd, cwd=VIDEO, check=True)


def render(props: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    props_path = out_dir / "props.json"
    props_path.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    mp4 = out_dir / "reel.mp4"
    cover = out_dir / "cover.jpg"
    _npx(["render", "src/index.ts", "NewsReel", str(mp4), f"--props={props_path}", "--audio-codec=aac", "--crf=20"])
    _npx(["still", "src/index.ts", "NewsReel", str(cover), f"--props={props_path}", "--frame=40", "--image-format=jpeg"])
    return mp4, cover


def reset_run_dir() -> None:
    shutil.rmtree(RUN_PUBLIC, ignore_errors=True)
    RUN_PUBLIC.mkdir(parents=True, exist_ok=True)
