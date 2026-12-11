"""ER 장인 루트 검색기 (명령어 버전). 창 버전은 gui.pyw.

사용법:
    python main.py 재키            # 1~5순위 루트 출력 + 1순위 클립보드 복사
    python main.py 재키 나딘       # 여러 실험체 (첫 번째 실험체의 1순위만 복사)
    python main.py                 # config.json의 favorites, 없으면 입력 받기
    python main.py 재키 --refresh  # 오늘 캐시 무시하고 새로 조회
    python main.py 재키 -v         # 제외된 장인과 이유까지 보기
"""

import argparse
import sys

from src.characters import CharacterNotFound
from src.fetcher import DakggError
from src.selector import Selection, time_ago
from src.service import RouteService, copy_to_clipboard


def print_result(character: dict, season: dict, sel: Selection, from_cache: bool, verbose: bool):
    name = character["name"]
    if not sel.found:
        print(f"[{name}] 조건을 만족하는 랭커가 없습니다.")
    else:
        print(f"[{name}] 추천 루트 ({season['name']} 랭크)")
        for i, p in enumerate(sel.picks, 1):
            w = p.ranker
            also = f" · 같은 루트 {len(p.also_used_by)}명 더" if p.also_used_by else ""
            print(f"  {i}순위  #{p.route_id}")
            print(f"         {w.nickname} / {w.tier_name} {w.mmr} RP / 사용률 {w.pick_rate:.0%}"
                  f" ({w.total_games}판 중 {w.pick_count}판){also}")
            print(f"         루트 사용 {time_ago(p.last_played)[0]} ({p.last_played[:16].replace('T', ' ')})")
    if from_cache:
        print("  (오늘 조회한 결과입니다. 새로 조회하려면 --refresh)")

    shown = sel.rejections if verbose else ([] if sel.found else sel.rejections[:5])
    if shown:
        print("  제외된 장인:")
        for r in shown:
            print(f"    · {r.nickname} ({r.tier_name} {r.mmr} RP): {r.reason}")


def main() -> int:
    parser = argparse.ArgumentParser(description="ER 장인 루트 검색기 (dak.gg)")
    parser.add_argument("characters", nargs="*", help="실험체 이름 (예: 재키)")
    parser.add_argument("--refresh", action="store_true", help="오늘 캐시를 무시하고 새로 조회")
    parser.add_argument("--no-copy", action="store_true", help="클립보드에 복사하지 않음")
    parser.add_argument("-v", "--verbose", action="store_true", help="제외된 장인과 이유를 모두 표시")
    args = parser.parse_args()

    service = RouteService()
    queries = args.characters or service.cfg.get("favorites") or []
    if not queries:
        q = input("실험체 이름: ").strip()
        if not q:
            return 1
        queries = [q]

    first_route = None
    exit_code = 0
    for i, q in enumerate(queries):
        if i:
            print()
        try:
            character, season, sel, from_cache = service.lookup(q, args.refresh)
        except (CharacterNotFound, DakggError) as e:
            print(f"[{q}] {e}")
            exit_code = 1
            continue
        print_result(character, season, sel, from_cache, args.verbose)
        if sel.found and first_route is None:
            first_route = sel.picks[0].route_id

    if first_route is not None and not args.no_copy:
        if copy_to_clipboard(str(first_route)):
            print(f"\n루트 #{first_route} 클립보드에 복사됨")
        else:
            print("\n클립보드 복사에 실패했습니다.")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
