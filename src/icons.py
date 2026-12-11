"""실험체·티어 아이콘: dak.gg CDN에서 받아 크기를 줄이고 (필요하면) 모서리를 둥글게 만들어 디스크에 저장한다.

한 번 만든 아이콘은 cache/icons/ 에 남아서 다음 실행부터는 바로 뜬다.
"""

import urllib.parse
from pathlib import Path

from .fetcher import DakggClient
from .pngutil import decode_png, encode_png, resize_area, round_mask

ICON_VERSION = 1


class IconStore:
    def __init__(self, client: DakggClient, cache_dir: Path):
        self.client = client
        self.dir = cache_dir / "icons"

    def _path(self, name: str, size: int) -> Path:
        return self.dir / f"{name}_{size}_v{ICON_VERSION}.png"

    def cached_image(self, name: str, size: int) -> bytes | None:
        p = self._path(name, size)
        return p.read_bytes() if p.exists() else None

    def get_image(self, name: str, url: str, sizes: tuple[int, ...], rounded: bool = True) -> dict[int, bytes]:
        """{크기: PNG 바이트}. 없는 크기만 새로 만든다. 실패하면 있는 것만 돌려준다."""
        out = {s: b for s in sizes if (b := self.cached_image(name, s))}
        missing = [s for s in sizes if s not in out]
        if not missing or not url:
            return out
        parts = urllib.parse.urlsplit(url)
        try:
            w, h, rgba = decode_png(self.client.get_bytes(parts.netloc, parts.path))
        except Exception:  # noqa: BLE001 - 아이콘이 없어도 프로그램은 동작해야 한다
            return out
        self.dir.mkdir(parents=True, exist_ok=True)
        for s in missing:
            small = resize_area(w, h, rgba, s, s)
            if rounded:
                small = round_mask(small, s, s, s * 0.26)
            png = encode_png(s, s, small)
            self._path(name, s).write_bytes(png)
            out[s] = png
        return out

    # 실험체 아이콘
    def cached(self, character: dict, size: int) -> bytes | None:
        return self.cached_image(character["key"], size)

    def get(self, character: dict, sizes: tuple[int, ...]) -> dict[int, bytes]:
        return self.get_image(character["key"], character.get("icon", ""), sizes)

    # 티어 아이콘 (원래 둥근 엠블럼이라 모서리는 깎지 않음)
    def tier(self, tier: dict, size: int) -> bytes | None:
        return self.get_image(f"tier_{tier['id']}", tier.get("icon", ""), (size,), rounded=False).get(size)
