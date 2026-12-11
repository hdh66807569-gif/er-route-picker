"""dak.gg 내부 JSON API 호출을 한 곳에 모은 모듈.

dak.gg가 공식 공개한 API가 아니므로 주소나 필드가 바뀌면 이 파일만 고치면 된다.

속도:
- 스레드마다 HTTPS 연결을 하나씩 열어두고 재사용한다 (매 요청마다 TLS 접속하지 않음).
- gzip 압축 응답을 받는다 (전적 응답이 수백 KB라 효과가 크다).
- 여러 스레드에서 동시에 불러도 안전하다. 동시 요청 수는 호출하는 쪽(selector)이 제한한다.
"""

import gzip
import http.client
import json
import threading
import urllib.parse
import zlib

API_HOST = "er.dakgg.io"
API_PREFIX = "/api"
USER_AGENT = "Mozilla/5.0 (compatible; er-route-picker/0.2; personal use)"


class DakggError(Exception):
    """dak.gg 응답을 받지 못했거나 예상과 다른 구조일 때."""


class DakggClient:
    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout
        self._local = threading.local()

    # ---------- 저수준 HTTP ----------
    def _conn(self, host: str) -> http.client.HTTPSConnection:
        conns = getattr(self._local, "conns", None)
        if conns is None:
            conns = self._local.conns = {}
        conn = conns.get(host)
        if conn is None:
            conn = conns[host] = http.client.HTTPSConnection(host, timeout=self.timeout)
        return conn

    def _drop_conn(self, host: str) -> None:
        conn = getattr(self._local, "conns", {}).pop(host, None)
        if conn is not None:
            conn.close()

    def get_bytes(self, host: str, path: str) -> bytes:
        """GET 요청. 연결이 끊겨 있으면 한 번 다시 연결해서 시도한다."""
        headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip", "Connection": "keep-alive"}
        last_error: Exception | None = None
        for _attempt in range(2):
            conn = self._conn(host)
            try:
                conn.request("GET", path, headers=headers)
                resp = conn.getresponse()
                body = resp.read()
            except (OSError, http.client.HTTPException) as e:
                self._drop_conn(host)
                last_error = e
                continue
            if resp.getheader("Content-Encoding", "").lower() == "gzip":
                try:
                    body = gzip.decompress(body)
                except (OSError, zlib.error) as e:
                    raise DakggError(f"dak.gg 응답 압축을 풀 수 없습니다: {path}") from e
            if resp.status != 200:
                raise DakggError(f"dak.gg 요청 실패 (HTTP {resp.status}): https://{host}{path}")
            return body
        raise DakggError(f"dak.gg에 연결할 수 없습니다: {last_error}")

    def _get(self, path: str, params: dict | None = None) -> dict:
        full = API_PREFIX + path
        if params:
            full += "?" + urllib.parse.urlencode(params)
        body = self.get_bytes(API_HOST, full)
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise DakggError(
                f"dak.gg 응답이 JSON이 아닙니다. 사이트 구조가 바뀐 것 같습니다: {full}") from e

    # ---------- API ----------
    def current_season(self) -> dict:
        """{"id": 43, "type": "SEASON_22", "name": "시즌 13"}"""
        data = self._get("/v0/current-season", {"hl": "ko"})
        _require(data, ["type", "name"], "current-season")
        return data

    def characters(self) -> list[dict]:
        """[{"id": 1, "key": "Jackie", "name": "재키", "icon": "https://..."}, ...]"""
        data = self._get("/v1/data/characters", {"hl": "ko"})
        _require(data, ["characters"], "characters")
        out = []
        for c in data["characters"]:
            icon = c.get("communityImageUrl") or ""
            if icon.startswith("//"):
                icon = "https:" + icon
            out.append({"id": c["id"], "key": c["key"], "name": c["name"], "icon": icon})
        return out

    def tiers(self) -> list[dict]:
        """[{"id": 66, "key": "Mithril", "name": "미스릴", "icon": "https://..."}, ...]"""
        data = self._get("/v1/data/tiers", {"hl": "ko"})
        _require(data, ["tiers"], "tiers")
        out = []
        for t in data["tiers"]:
            icon = t.get("iconUrl") or ""
            if icon.startswith("//"):
                icon = "https:" + icon
            out.append({"id": t["id"], "key": t["key"], "name": t["name"], "icon": icon})
        return out

    def character_leaderboard(self, character_key: str, season_key: str) -> dict:
        """장인 랭킹. sortType=TIER 이면 RP 높은 순으로 온다."""
        data = self._get(
            f"/v0/leaderboard/characters/{urllib.parse.quote(character_key)}",
            {"seasonKey": season_key, "teamMode": "ALL", "sortType": "TIER", "page": 1, "hl": "ko"},
        )
        _require(data, ["rankings", "playerTierByUserNum"], "leaderboard")
        return data

    def player_matches(self, nickname: str, season_key: str, character_key: str, page: int = 1) -> dict:
        """랭커의 해당 캐릭터 랭크 전적 (최신순, 페이지당 20판)."""
        data = self._get(
            f"/v1/players/{urllib.parse.quote(nickname, safe='')}/matches",
            {"season": season_key, "matchingMode": "RANK", "teamMode": "ALL",
             "page": page, "character": character_key},
        )
        _require(data, ["matches"], "matches")
        return data


def _require(data: dict, keys: list[str], what: str) -> None:
    missing = [k for k in keys if not isinstance(data, dict) or k not in data]
    if missing:
        raise DakggError(
            f"dak.gg {what} 응답에 {missing} 항목이 없습니다. 사이트 구조가 바뀐 것 같습니다."
        )
