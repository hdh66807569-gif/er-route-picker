"""CLI와 GUI가 함께 쓰는 조회 기능."""

import json
import os
import subprocess
import sys
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .cache import DailyCache
from .characters import find_character
from .fetcher import DakggClient
from .selector import Selection, select_routes

APP_NAME = "ER 장인 루트 검색기"
APP_VERSION = "1.1.0"


def _data_dir() -> Path:
    """설정·캐시 저장 위치.
    - exe로 실행: %LOCALAPPDATA%\\ER-Route-Picker (exe를 어디에 두든 설정이 유지되고, 쓰기 권한 문제도 없음)
    - 소스로 실행: 프로젝트 폴더
    """
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "ER-Route-Picker"
    return Path(__file__).resolve().parent.parent


ROOT = _data_dir()
CONFIG_PATH = ROOT / "config.json"
CACHE_DIR = ROOT / "cache"
RULE_VERSION = "v3"  # v3: 1~3순위 추천. 규칙을 바꾸면 올려서 예전 결과 캐시를 쓰지 않게 한다.

DEFAULT_CONFIG = {
    "min_pick_rate": 0.20,
    "recent_days": 7,
    "allowed_tiers": ["Mithril", "Demigod", "Eternity"],
    "max_candidates": 50,
    "top_n": 5,
    "parallel_requests": 6,
    "favorites": [],
    "aliases": {"쟈키": "재키"},
}


def _read_config_file() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}  # 없거나 깨졌으면 기본값으로


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(_read_config_file())
    return cfg


def save_config_value(key: str, value) -> None:
    data = _read_config_file()
    data[key] = value
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass  # 저장 못 해도 프로그램은 계속 동작


def copy_to_clipboard(text: str) -> bool:
    try:
        subprocess.run(["clip"], input=text.encode("utf-8"), check=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except (OSError, subprocess.CalledProcessError):
        return False


class RouteService:
    def __init__(self, cfg: dict | None = None, cache: DailyCache | None = None,
                 client: DakggClient | None = None):
        self.cfg = cfg or load_config()
        self.cache = cache or DailyCache(CACHE_DIR)
        self.client = client or DakggClient()
        self._meta_lock = threading.Lock()
        self._cache_lock = threading.Lock()

    def _cached(self, key: str, fn):
        with self._cache_lock:
            value = self.cache.get(key)
        if value is None:
            value = fn()
            with self._cache_lock:
                self.cache.set(key, value)
        return value

    def meta(self) -> tuple[dict, list[dict], list[dict]]:
        """(시즌, 실험체 목록, 티어 목록). 하루 캐시, 처음엔 세 요청을 동시에 보낸다."""
        with self._meta_lock:
            with ThreadPoolExecutor(max_workers=3) as pool:
                fs = [pool.submit(self._cached, "season", self.client.current_season),
                      pool.submit(self._cached, "characters", self.client.characters),
                      pool.submit(self._cached, "tiers", self.client.tiers)]
                season, characters, tiers = (f.result() for f in fs)
        # 이전 버전 캐시(아이콘 주소 없음)면 지우고 다시 받는다
        stale = [k for k, v in (("characters", characters), ("tiers", tiers)) if v and "icon" not in v[0]]
        if stale:
            with self._cache_lock:
                for k in stale:
                    self.cache.delete(k)
            return self.meta()
        return season, characters, tiers

    @staticmethod
    def player_url(nickname: str, season_key: str, character_key: str) -> str:
        """dak.gg 전적 페이지. 장인 랭킹에서 랭커를 눌렀을 때와 같은 주소라
        그 실험체로 한 랭크 게임만 보인다."""
        return (f"https://dak.gg/er/players/{urllib.parse.quote(nickname, safe='')}"
                f"?season={season_key}&gameMode=RANK&character={urllib.parse.quote(character_key)}")

    @staticmethod
    def leaderboard_url(character_key: str) -> str:
        """dak.gg 순위표 → 장인 랭킹 → 그 실험체 페이지."""
        return f"https://dak.gg/er/leaderboard/characters/{urllib.parse.quote(character_key)}"

    def _result_key(self, character_key: str, season_key: str) -> str:
        c = self.cfg
        return "result:{}:{}:{}:{}:{}:{}:{}".format(
            RULE_VERSION, character_key, season_key, c["min_pick_rate"], c["recent_days"],
            ",".join(sorted(c["allowed_tiers"])), c["top_n"])

    def cached_result(self, character: dict, season: dict) -> Selection | None:
        """오늘 이미 조회한 결과 (네트워크 요청 없음)."""
        with self._cache_lock:
            hit = self.cache.get(self._result_key(character["key"], season["type"]))
        return Selection.from_dict(hit) if hit else None

    def lookup(self, query: str, refresh: bool = False):
        """→ (실험체, 시즌, Selection, 캐시 사용 여부)"""
        season, characters, tiers = self.meta()
        character = find_character(query, characters, self.cfg.get("aliases"))
        return (character, season) + self.lookup_character(character, season, tiers, refresh)

    def lookup_character(self, character: dict, season: dict, tiers: list[dict], refresh: bool = False):
        key = self._result_key(character["key"], season["type"])
        if not refresh:
            with self._cache_lock:
                hit = self.cache.get(key)
            if hit:
                return Selection.from_dict(hit), True

        tier_by_key = {t["key"].lower(): t["id"] for t in tiers}
        allowed = {tier_by_key[k.lower()] for k in self.cfg["allowed_tiers"] if k.lower() in tier_by_key}

        leaderboard = self.client.character_leaderboard(character["key"], season["type"])
        selection = select_routes(
            leaderboard,
            character["id"],
            lambda nick, page: self.client.player_matches(nick, season["type"], character["key"], page),
            allowed_tier_ids=allowed,
            min_pick_rate=self.cfg["min_pick_rate"],
            recent_days=self.cfg["recent_days"],
            max_candidates=self.cfg["max_candidates"],
            top_n=self.cfg["top_n"],
            parallel=self.cfg["parallel_requests"],
        )
        with self._cache_lock:
            self.cache.set(key, selection.to_dict())
        return selection, False
