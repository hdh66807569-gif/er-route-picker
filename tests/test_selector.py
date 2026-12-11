import datetime as dt
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.characters import (  # noqa: E402
    CharacterNotFound, chosung, eng_to_kor, find_character, matches_query)
from src.selector import Selection, select_routes, time_ago  # noqa: E402

JACKIE = 1
OTHER = 33
ETERNITY, DEMIGOD, MITHRIL, METEORITE = 8, 7, 66, 63
ALLOWED = {MITHRIL, DEMIGOD, ETERNITY}
NOW = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))


def ranker(num, nick, mmr, tier_id, tier_name, jackie_rate, jackie_count=50):
    return {
        "rank": {
            "userNum": num, "nickname": nick, "mmr": mmr, "characterId": JACKIE,
            "pickCount": jackie_count,
            "characterStats": [
                {"characterId": JACKIE, "pickCount": jackie_count, "pickRate": jackie_rate},
                {"characterId": OTHER, "pickCount": 10, "pickRate": 1 - jackie_rate},
            ],
        },
        "tier": {"mmr": mmr, "tierType": tier_id, "name": tier_name},
    }


def leaderboard(*rankers):
    return {
        "rankings": [r["rank"] for r in rankers],
        "playerTierByUserNum": {str(r["rank"]["userNum"]): r["tier"] for r in rankers},
    }


def eternity(num, nick, mmr, rate=0.8):
    return ranker(num, nick, mmr, ETERNITY, "이터니티", rate)


def match(days_ago, route, character=JACKIE, mode=3):
    t = NOW - dt.timedelta(days=days_ago)
    return {
        "characterNum": character, "matchingMode": mode, "routeIdOfStart": route,
        "startDtm": t.strftime("%Y-%m-%dT%H:%M:%S.000%z"),
    }


class SelectorTest(unittest.TestCase):
    def run_select(self, lb, matches_by_nick, **kw):
        """matches_by_nick 값: 1페이지 전적 리스트, 또는 페이지별 리스트의 튜플."""
        calls = []
        lock = threading.Lock()

        def fetch(nick, page):
            with lock:
                calls.append((nick, page))
            pages = matches_by_nick.get(nick, [])
            if not isinstance(pages, tuple):
                pages = (pages,)
            return {"matches": pages[page - 1] if page <= len(pages) else []}

        kw.setdefault("top_n", 1)
        sel = select_routes(lb, JACKIE, fetch, allowed_tier_ids=ALLOWED, now=NOW, **kw)
        return sel, [n for n, _ in calls]

    def routes(self, sel):
        return [p.route_id for p in sel.picks]

    # ---- 기본 규칙 (1순위) ----
    def test_highest_rp_wins_not_leaderboard_order(self):
        lb = leaderboard(
            ranker(1, "많이한사람", 7800, MITHRIL, "미스릴", 0.9),
            ranker(2, "RP높은사람", 9300, ETERNITY, "이터니티", 0.5),
        )
        sel, _ = self.run_select(lb, {"많이한사람": [match(0, 111)], "RP높은사람": [match(1, 222)]})
        self.assertEqual(self.routes(sel), [222])
        self.assertEqual(sel.picks[0].ranker.nickname, "RP높은사람")

    def test_tier_below_mithril_excluded(self):
        lb = leaderboard(
            ranker(1, "메테오", 9999, METEORITE, "메테오라이트", 0.9),
            ranker(2, "미스릴", 7000, MITHRIL, "미스릴", 0.9),
        )
        sel, calls = self.run_select(lb, {"메테오": [match(0, 1)], "미스릴": [match(0, 2)]})
        self.assertEqual(self.routes(sel), [2])
        self.assertNotIn("메테오", calls)

    def test_pick_rate_threshold_skips_without_request(self):
        lb = leaderboard(eternity(1, "부캐", 9500, 0.19), eternity(2, "주캐", 9000, 0.20))
        sel, calls = self.run_select(lb, {"부캐": [match(0, 1)], "주캐": [match(0, 2)]})
        self.assertEqual(self.routes(sel), [2])
        self.assertEqual(calls, ["주캐"])  # 사용률 미달자는 전적 요청 안 함

    def test_inactive_for_7_days_excluded(self):
        lb = leaderboard(eternity(1, "쉬는중", 9500), ranker(2, "현역", 9000, DEMIGOD, "데미갓", 0.8))
        sel, _ = self.run_select(lb, {"쉬는중": [match(8, 1)], "현역": [match(6.9, 2)]})
        self.assertEqual(self.routes(sel), [2])
        self.assertIn("7일", sel.rejections[0].reason)

    def test_most_recent_match_route_used(self):
        lb = leaderboard(eternity(1, "A", 9000))
        sel, _ = self.run_select(lb, {"A": [match(3, 100), match(0.5, 200), match(1, 300)]})
        self.assertEqual(self.routes(sel), [200])

    def test_no_route_info_goes_to_next(self):
        lb = leaderboard(eternity(1, "루트없음", 9500), eternity(2, "루트있음", 9000))
        sel, _ = self.run_select(lb, {"루트없음": [match(0, 0)], "루트있음": [match(0, 5)]})
        self.assertEqual(self.routes(sel), [5])

    def test_latest_without_route_uses_latest_routed_match(self):
        lb = leaderboard(eternity(1, "A", 9000))
        sel, _ = self.run_select(lb, {"A": [match(0, 0), match(0.5, 0), match(2, 77), match(3, 88)]})
        self.assertEqual(self.routes(sel), [77])

    def test_routed_match_older_than_7_days_rejected(self):
        lb = leaderboard(eternity(1, "루트오래됨", 9500), eternity(2, "B", 9000))
        sel, _ = self.run_select(lb, {
            "루트오래됨": [match(0, 0), match(1, 0), match(8, 55)],
            "B": [match(1, 66)],
        })
        self.assertEqual(self.routes(sel), [66])
        self.assertIn("루트 사용한 판 없음", sel.rejections[0].reason)

    def test_looks_at_next_page_for_routed_match(self):
        lb = leaderboard(eternity(1, "A", 9000))
        page1 = [match(i * 0.1, 0) for i in range(20)]
        sel, calls = self.run_select(lb, {"A": (page1, [match(3, 99)])})
        self.assertEqual(self.routes(sel), [99])
        self.assertEqual(calls, ["A", "A"])

    def test_stops_paging_once_past_cutoff(self):
        lb = leaderboard(eternity(1, "A", 9000))
        sel, calls = self.run_select(lb, {"A": ([match(0, 0), match(9, 0)], [match(10, 99)])})
        self.assertFalse(sel.found)
        self.assertEqual(calls, ["A"])

    def test_ignores_other_character_and_non_rank(self):
        lb = leaderboard(eternity(1, "A", 9000))
        sel, _ = self.run_select(lb, {"A": [
            match(0, 999, character=OTHER), match(0.1, 888, mode=2), match(2, 7),
        ]})
        self.assertEqual(self.routes(sel), [7])

    def test_nobody_qualifies(self):
        lb = leaderboard(eternity(1, "A", 9000, 0.1))
        sel, _ = self.run_select(lb, {})
        self.assertFalse(sel.found)
        self.assertEqual(len(sel.rejections), 1)

    # ---- 1~3순위 ----
    def test_top3_in_rp_order(self):
        lb = leaderboard(*(eternity(i, f"R{i}", 9000 - i * 10) for i in range(1, 7)))
        data = {f"R{i}": [match(0, 100 + i)] for i in range(1, 7)}
        sel, _ = self.run_select(lb, data, top_n=3)
        self.assertEqual(self.routes(sel), [101, 102, 103])

    def test_same_route_merged_not_ranked_twice(self):
        lb = leaderboard(eternity(1, "A", 9300), eternity(2, "B", 9200), eternity(3, "C", 9100),
                         eternity(4, "D", 9000))
        sel, _ = self.run_select(lb, {
            "A": [match(0, 10)], "B": [match(0, 10)], "C": [match(0, 20)], "D": [match(0, 30)],
        }, top_n=3)
        self.assertEqual(self.routes(sel), [10, 20, 30])
        self.assertEqual(sel.picks[0].also_used_by, ["B"])

    def test_fewer_than_3_when_not_enough(self):
        lb = leaderboard(eternity(1, "A", 9300), eternity(2, "B", 9200, 0.1))
        sel, _ = self.run_select(lb, {"A": [match(0, 10)]}, top_n=3)
        self.assertEqual(self.routes(sel), [10])

    def test_prefetch_window_is_bounded(self):
        lb = leaderboard(*(eternity(i, f"R{i}", 9000 - i) for i in range(1, 21)))
        data = {f"R{i}": [match(0, i)] for i in range(1, 21)}
        sel, calls = self.run_select(lb, data, top_n=1, parallel=4)
        self.assertEqual(self.routes(sel), [1])
        self.assertLessEqual(len(calls), 4)

    def test_serialize_roundtrip(self):
        lb = leaderboard(eternity(1, "A", 9300), eternity(2, "B", 9200))
        sel, _ = self.run_select(lb, {"A": [match(0, 10)], "B": [match(0, 10)]}, top_n=3)
        again = Selection.from_dict(sel.to_dict())
        self.assertEqual(again, sel)


class CharacterTest(unittest.TestCase):
    CHARS = [
        {"id": 1, "key": "Jackie", "name": "재키"},
        {"id": 2, "key": "Aya", "name": "아야"},
        {"id": 3, "key": "Li Dailin", "name": "리 다이린"},
        {"id": 4, "key": "Debi&Marlene", "name": "데비&마를렌"},
        {"id": 5, "key": "Sua", "name": "수아"},
    ]

    def test_korean_english_alias(self):
        self.assertEqual(find_character("재키", self.CHARS)["id"], 1)
        self.assertEqual(find_character("jackie", self.CHARS)["id"], 1)
        self.assertEqual(find_character("리다이린", self.CHARS)["id"], 3)
        self.assertEqual(find_character("데비", self.CHARS)["id"], 4)
        self.assertEqual(find_character("쟈키", self.CHARS, {"쟈키": "재키"})["id"], 1)

    def test_chosung(self):
        self.assertEqual(chosung("수아"), "ㅅㅇ")
        self.assertTrue(matches_query(self.CHARS[4], "ㅅㅇ"))
        self.assertEqual(find_character("ㅅㅇ", self.CHARS)["id"], 5)

    def test_time_ago(self):
        now = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))
        cases = {
            "2026-12-12T11:59:40.000+0900": "방금 전",
            "2026-12-12T11:15:00.000+0900": "45분 전",
            "2026-12-12T02:00:00.000+0900": "10시간 전",
            "2026-12-10T11:00:00.000+0900": "2일 전",
            "2026-12-05T13:00:00.000+0900": "6일 전",
        }
        for s, want in cases.items():
            self.assertEqual(time_ago(s, now)[0], want, s)
        self.assertAlmostEqual(time_ago("2026-12-10T12:00:00.000+0900", now)[1], 2.0)

    def test_eng_to_kor(self):
        cases = {
            "wozl": "재키", "td": "ㅅㅇ", "flekdlfls": "리다이린", "qmffpdj": "블레어",
            "dpdlems": "에이든", "rhkdtks": "광산", "dkfwl": "알지",
            "ekfr": "닭", "Rk": "까", "dhk": "와", "dkdi": "아야",
        }
        for eng, kor in cases.items():
            self.assertEqual(eng_to_kor(eng), kor, eng)

    def test_search_with_wrong_input_language(self):
        self.assertEqual(find_character("wozl", self.CHARS)["id"], 1)   # 재키
        self.assertEqual(find_character("dkdi", self.CHARS)["id"], 2)   # 아야
        self.assertTrue(matches_query(self.CHARS[4], "td"))             # ㅅㅇ → 수아
        self.assertTrue(matches_query(self.CHARS[2], "ekdl"))           # 다이 → 리 다이린
        self.assertTrue(matches_query(self.CHARS[0], "jack"))           # 영문 이름은 그대로
        self.assertFalse(matches_query(self.CHARS[1], "wozl"))

    def test_not_found(self):
        with self.assertRaises(CharacterNotFound):
            find_character("없는캐릭", self.CHARS)


if __name__ == "__main__":
    unittest.main()
