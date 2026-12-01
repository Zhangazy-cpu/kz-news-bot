"""Картинки (необязательно, бесплатный Pexels) и рендер видео через Remotion."""
import json
import shutil
import subprocess
from pathlib import Path

import requests

from . import RUN_PUBLIC, VIDEO, env, log


def fetch_images(scenes: list[dict]) -> None:
    """Если задан PEXELS_API_KEY — подбираем нейтральные стоковые фото по imageQuery. Иначе сцены без фото."""
    key = env("PEXELS_API_KEY")
    for i, sc in enumerate(scenes):
        q = sc.pop("imageQuery", None)
        if sc.get("image") or not (key and q):
            continue
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": q, "orientation": "landscape", "per_page": 3},
                headers={"Authorization": key},
                timeout=20,
            )
            photos = r.json().get("photos", [])
            if not photos:
                continue
            img = requests.get(photos[0]["src"]["large"], timeout=30).content
            name = f"img{i}.jpg"
            (RUN_PUBLIC / name).write_bytes(img)
            sc["image"] = f"run/{name}"
        except Exception as e:  # noqa: BLE001
            log("картинка не загрузилась:", q, e)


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
        r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image") or len(r.content) < 15000:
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
