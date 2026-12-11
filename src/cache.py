"""하루 단위 캐시. cache/YYYY-MM-DD.json 하나에 그날 데이터를 모두 저장한다."""

import datetime as dt
import json
from pathlib import Path


class DailyCache:
    def __init__(self, cache_dir: Path, today: dt.date | None = None):
        self.cache_dir = cache_dir
        self.today = today or dt.date.today()
        self.path = cache_dir / f"{self.today.isoformat()}.json"
        self._data = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def get(self, key: str):
        return self._data.get(key)

    def set(self, key: str, value) -> None:
        self._data[key] = value
        self._save()

    def delete(self, key: str) -> None:
        if key in self._data:
            del self._data[key]
            self._save()

    def _save(self) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            return  # 저장 못 해도 이번 실행 동안은 메모리에 있는 값으로 동작
        self._cleanup_old()

    def _cleanup_old(self) -> None:
        # 오늘 것만 남기고 지난 캐시 파일은 지운다.
        for f in self.cache_dir.glob("*.json"):
            if f.name != self.path.name:
                try:
                    f.unlink()
                except OSError:
                    pass
