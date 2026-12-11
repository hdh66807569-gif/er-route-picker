"""루트 선정 로직 (PRD 4장).

1. 장인 랭킹에서 허용 티어(미스릴/데미갓/이터니티)만 남기고 RP 높은 순으로 줄 세운다.
2. 위에서부터: 시즌 사용률 >= 기준 → 최근 N일 안에 그 실험체로 랭크를 했는지
   → 루트를 쓴 판 중 가장 최근 판의 루트 (그 판도 최근 N일 안이어야 함).
3. 통과한 사람을 RP 순서대로 최대 3명(서로 다른 루트 3개)까지 추천한다.
   같은 루트를 쓰는 사람이 또 나오면 새 순위로 넣지 않고 "같은 루트 사용자"로 붙인다.

속도: 후보들의 전적 1페이지를 RP 순서대로 몇 명씩 미리(동시에) 받아 둔다.
결과 순서는 항상 RP 순서 그대로다.

네트워크 호출은 fetch_matches 콜백으로 받아서, 이 파일은 순수 로직만 담는다(테스트하기 쉽게).
"""

import datetime as dt
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Callable

RANK_MATCHING_MODE = 3


@dataclass
class Candidate:
    nickname: str
    mmr: int
    tier_id: int
    tier_name: str
    pick_rate: float  # 0~1
    pick_count: int
    total_games: int


@dataclass
class Rejection:
    nickname: str
    tier_name: str
    mmr: int
    reason: str


@dataclass
class Pick:
    route_id: int
    ranker: Candidate
    last_played: str  # 루트를 가져온 판의 시작 시각
    also_used_by: list[str] = field(default_factory=list)  # 같은 루트를 쓰는 다른 통과자


@dataclass
class Selection:
    picks: list[Pick] = field(default_factory=list)
    rejections: list[Rejection] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return bool(self.picks)

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Selection":
        return Selection(
            picks=[
                Pick(route_id=p["route_id"], ranker=Candidate(**p["ranker"]),
                     last_played=p["last_played"], also_used_by=p.get("also_used_by", []))
                for p in d.get("picks", [])
            ],
            rejections=[Rejection(**r) for r in d.get("rejections", [])],
        )


def parse_dtm(s: str) -> dt.datetime:
    """dak.gg 시각 문자열 예: "2026-12-11T23:09:48.048+0900"."""
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return dt.datetime.fromisoformat(s)


def time_ago(s: str, now: dt.datetime | None = None) -> tuple[str, float]:
    """("2일 전", 지난 시간(일)) — 화면에 '며칠 전'으로 보여 주기 위해."""
    when = parse_dtm(s)
    now = now or dt.datetime.now(dt.timezone.utc)
    days = max((now - when).total_seconds(), 0) / 86400
    minutes = days * 1440
    if minutes < 60:
        text = "방금 전" if minutes < 1 else f"{int(minutes)}분 전"
    elif days < 1:
        text = f"{int(minutes // 60)}시간 전"
    else:
        text = f"{int(days)}일 전"
    return text, days


def build_candidates(
    leaderboard: dict, character_id: int, allowed_tier_ids: set[int]
) -> tuple[list[Candidate], list[Rejection]]:
    """장인 랭킹 응답 → 티어 필터 + RP 내림차순 후보 목록."""
    tiers = leaderboard.get("playerTierByUserNum", {})
    candidates: list[tuple[int, Candidate]] = []
    rejected: list[Rejection] = []

    for order, r in enumerate(leaderboard.get("rankings", [])):
        tier = tiers.get(str(r.get("userNum")), {})
        tier_id = tier.get("tierType", -1)
        tier_name = tier.get("name", "알 수 없음")
        mmr = int(r.get("mmr", tier.get("mmr", 0)) or 0)

        stat = next(
            (s for s in r.get("characterStats", []) if s.get("characterId") == character_id),
            None,
        )
        pick_count = int((stat or {}).get("pickCount", r.get("pickCount", 0)) or 0)
        pick_rate = float((stat or {}).get("pickRate", 0) or 0)
        total = round(pick_count / pick_rate) if pick_rate > 0 else 0

        cand = Candidate(
            nickname=r.get("nickname", ""), mmr=mmr, tier_id=tier_id, tier_name=tier_name,
            pick_rate=pick_rate, pick_count=pick_count, total_games=total,
        )
        if tier_id not in allowed_tier_ids:
            rejected.append(Rejection(cand.nickname, tier_name, mmr, "티어 미달"))
            continue
        candidates.append((order, cand))

    # RP 내림차순, 같으면 장인 랭킹 원래 순서
    candidates.sort(key=lambda x: (-x[1].mmr, x[0]))
    return [c for _, c in candidates], rejected


def _relevant(raw: list[dict], character_id: int) -> list[dict]:
    return sorted(
        (m for m in raw
         if m.get("characterNum") == character_id
         and m.get("matchingMode") == RANK_MATCHING_MODE
         and m.get("startDtm")),
        key=lambda m: parse_dtm(m["startDtm"]),
        reverse=True,
    )


def _latest_routed_match(
    first_page: dict,
    nickname: str,
    character_id: int,
    fetch_matches: Callable[[str, int], dict],
    cutoff: dt.datetime,
    max_pages: int,
) -> tuple[dict | None, dt.datetime | None]:
    """(루트를 쓴 가장 최근 판, 그 실험체로 한 가장 최근 판의 시각).

    전적은 최신순으로 페이지당 20판씩 온다. 루트를 쓴 판이 안 나오면 다음 페이지를 보되,
    기준일(cutoff)보다 오래된 판까지 내려가면 더 볼 필요가 없으니 멈춘다.
    """
    last_played_any: dt.datetime | None = None
    page_data = first_page
    for page in range(1, max_pages + 1):
        if page > 1:
            page_data = fetch_matches(nickname, page)
        raw = page_data.get("matches", [])
        matches = _relevant(raw, character_id)
        if matches and last_played_any is None:
            last_played_any = parse_dtm(matches[0]["startDtm"])

        for m in matches:
            if m.get("routeIdOfStart"):
                return m, last_played_any

        if not raw or (matches and parse_dtm(matches[-1]["startDtm"]) < cutoff):
            break
    return None, last_played_any


def select_routes(
    leaderboard: dict,
    character_id: int,
    fetch_matches: Callable[[str, int], dict],
    *,
    allowed_tier_ids: set[int],
    min_pick_rate: float = 0.20,
    recent_days: int = 7,
    max_candidates: int = 50,
    max_match_pages: int = 5,
    top_n: int = 3,
    parallel: int = 6,
    now: dt.datetime | None = None,
) -> Selection:
    """fetch_matches(닉네임, 페이지) → 그 실험체 랭크 전적 응답."""
    now = now or dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(days=recent_days)
    candidates, rejections = build_candidates(leaderboard, character_id, allowed_tier_ids)

    # 사용률은 요청 없이 판단할 수 있으니 먼저 거른다.
    queue: list[Candidate] = []
    for cand in candidates[:max_candidates]:
        if cand.pick_rate < min_pick_rate:
            rejections.append(Rejection(cand.nickname, cand.tier_name, cand.mmr,
                                        f"사용률 {cand.pick_rate:.0%} < {min_pick_rate:.0%}"))
        else:
            queue.append(cand)

    picks: list[Pick] = []
    by_route: dict[int, Pick] = {}
    futures: dict[int, Future] = {}

    with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
        def ensure_window(start: int):
            # 앞으로 볼 후보 parallel명의 전적 1페이지를 미리 요청해 둔다.
            for j in range(start, min(start + parallel, len(queue))):
                if j not in futures:
                    futures[j] = pool.submit(fetch_matches, queue[j].nickname, 1)

        try:
            for i, cand in enumerate(queue):
                if len(picks) >= top_n:
                    break
                ensure_window(i)
                first_page = futures[i].result()

                routed, last_any = _latest_routed_match(
                    first_page, cand.nickname, character_id, fetch_matches, cutoff, max_match_pages)
                if last_any is None:
                    rejections.append(Rejection(cand.nickname, cand.tier_name, cand.mmr, "랭크 전적 없음"))
                    continue
                if last_any < cutoff:
                    rejections.append(Rejection(
                        cand.nickname, cand.tier_name, cand.mmr,
                        f"최근 {recent_days}일 플레이 없음 (마지막 {last_any:%m-%d})"))
                    continue
                if routed is None or parse_dtm(routed["startDtm"]) < cutoff:
                    rejections.append(Rejection(cand.nickname, cand.tier_name, cand.mmr,
                                                f"최근 {recent_days}일 루트 사용한 판 없음"))
                    continue

                route_id = int(routed["routeIdOfStart"])
                if route_id in by_route:
                    by_route[route_id].also_used_by.append(cand.nickname)
                    continue
                pick = Pick(route_id=route_id, ranker=cand, last_played=routed["startDtm"])
                by_route[route_id] = pick
                picks.append(pick)
        finally:
            # 필요 없어진 미리 받기 요청은 취소한다 (아직 시작 안 한 것만 취소됨).
            for f in futures.values():
                f.cancel()

    return Selection(picks=picks, rejections=rejections)
