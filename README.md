<div align="center">

<img src="assets/icon.png" width="112" alt="ER 장인 루트 검색기 아이콘">

# ER 장인 루트 검색기

**이터널 리턴 장인 랭커들이 지금 쓰는 루트, 클릭 한 번으로.**

실험체를 고르면 [dak.gg](https://dak.gg/er) 장인 랭킹 상위 랭커들이 최근에 쓴 루트 번호를<br>
1~5순위로 골라 주고, 1순위는 바로 클립보드에 복사해 줍니다.

[![최신 버전 다운로드](https://img.shields.io/badge/다운로드-Windows%20exe-f0b232?style=for-the-badge&logo=windows&logoColor=white)](../../releases/latest)

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0f1115?style=flat-square&logo=windows)
![Python](https://img.shields.io/badge/Python-3.11+-0f1115?style=flat-square&logo=python)
![License](https://img.shields.io/badge/license-MIT-0f1115?style=flat-square)

<img src="docs/images/main.png" width="860" alt="실행 화면">

</div>

---

## ✨ 이런 걸 해줘요

| | |
|---|---|
| 🏆 **1~5순위 추천 루트** | 조건을 통과한 장인 중 RP가 높은 순서로 서로 다른 루트 5개를 보여줘요 |
| 📋 **자동 복사** | 실험체를 누르면 1순위 루트 번호가 바로 복사돼요. 게임에서 `Ctrl+V`만 하면 끝 |
| 🕒 **며칠 전에 쓴 루트인지** | `3시간 전`, `2일 전`처럼 보여주고, 오래될수록 글자가 초록 → 회색으로 바뀌어요 |
| 🔗 **dak.gg 바로가기** | 추천 루트 위 버튼 → 그 실험체 **장인 랭킹**, 닉네임 → 그 장인의 **그 실험체 랭크 전적만** |
| ⭐ **즐겨찾기** | 실험체를 우클릭해서 등록하면, 프로그램을 켤 때 미리 불러와서 누르자마자 떠요 |
| 🔍 **똑똑한 검색** | `수아`, 초성 `ㅅㅇ`, 한/영 키 실수 `tndk` 모두 찾아줘요 |
| ⚡ **빠름** | 한 번 조회에 1초 안팎. 같은 날 다시 보면 즉시 |

## 📥 설치 & 실행

> 설치 과정이 없어요. 파일 하나만 받으면 돼요.

1. 오른쪽 **[Releases](../../releases/latest)** 에서 `ER-Route-Picker-v1.1.0.zip` 을 받아요.
2. 압축을 풀고 **`ER 장인 루트 검색기.exe`** 를 더블클릭해요.
3. 처음 한 번 파란 창(**Windows의 PC 보호**)이 뜨면 → **추가 정보** → **실행** 을 눌러요.

<details>
<summary>❓ 왜 "Windows의 PC 보호" 창이 떠요?</summary>

<br>

개인이 만든 프로그램이라 유료 코드 서명 인증서가 없어서 뜨는 안내예요. 바이러스라는 뜻은 아니에요.
걱정되면 이 저장소의 소스 코드를 직접 확인하거나, 아래 [직접 빌드하기](#-직접-빌드하기)로 직접 exe를 만들어 쓸 수 있어요.

</details>

## 🎮 사용법

1. 왼쪽에서 **실험체 그림을 클릭**
2. 오른쪽에 **추천 루트 1~5순위** 표시 → 1순위는 자동 복사
3. 게임 루트 검색창에 **`Ctrl+V`**

| 하고 싶은 것 | 방법 |
|---|---|
| 2~5순위 루트 복사 | 그 카드의 **복사** 버튼 (또는 카드 아무 데나 클릭) |
| dak.gg 장인 랭킹 보기 | 추천 루트 위 **🏆 장인 랭킹 보기** 클릭 |
| 장인 전적 보기 | 카드의 **닉네임 ↗** 클릭 |
| 즐겨찾기 등록/해제 | 실험체 그림 **우클릭**, 또는 오른쪽 위 ☆ 버튼 |
| 최신 정보로 다시 불러오기 | 오른쪽 위 **↻** 버튼 |
| 왜 이 사람이 빠졌는지 | 아래쪽 **제외된 장인** 펼치기 |

<p align="center">
  <img src="docs/images/favorite.png" width="420" alt="우클릭 즐겨찾기">
  <img src="docs/images/excluded.png" width="420" alt="제외된 장인과 이유">
</p>

## 🧭 추천 기준

dak.gg **순위표 → 장인 랭킹**에 올라온 랭커 중에서 아래 조건을 모두 만족하는 사람을 RP가 높은 순서로 고릅니다.

| 조건 | 기준 |
|---|---|
| 티어 | 미스릴 · 데미갓 · 이터니티 |
| 사용률 | 이번 시즌 랭크 게임 중 그 실험체 비율 **20% 이상** |
| 최근 활동 | **최근 7일** 안에 그 실험체로 랭크 게임을 함 |
| 루트 | 루트를 쓴 판 중 **가장 최근 판의 루트** (그 판도 7일 안이어야 함) |

같은 루트를 쓰는 장인이 또 나오면 순위를 따로 차지하지 않고 `+N명 사용`으로 표시돼요. 그래서 1~5순위는 항상 서로 다른 루트예요.

<details>
<summary>⚙️ 기준 바꾸기 (고급)</summary>

<br>

`%LOCALAPPDATA%\ER-Route-Picker\config.json` 을 메모장으로 열어 바꿀 수 있어요. (프로그램을 한 번 실행한 뒤 생겨요)

```json
{
  "min_pick_rate": 0.2,
  "recent_days": 7,
  "allowed_tiers": ["Mithril", "Demigod", "Eternity"],
  "top_n": 5
}
```

</details>

## ❓ 자주 묻는 질문

<details>
<summary>"불러오지 못했어요" 라고 떠요</summary>

<br>

인터넷 연결을 확인해 주세요. dak.gg 사이트 구조가 바뀌면 동작하지 않을 수 있어요. 그럴 땐 [Issues](../../issues)에 알려 주세요.
</details>

<details>
<summary>백신이 파일을 막아요</summary>

<br>

PyInstaller로 만든 실행 파일은 가끔 백신이 잘못 막는 경우가 있어요. 걱정되면 [직접 빌드하기](#-직접-빌드하기)를 이용하세요.
</details>

<details>
<summary>삭제하려면?</summary>

<br>

`ER 장인 루트 검색기.exe` 와 `%LOCALAPPDATA%\ER-Route-Picker` 폴더를 지우면 끝이에요. 레지스트리 등 다른 곳에는 아무것도 남기지 않아요.
</details>

<details>
<summary>추천 결과가 dak.gg 화면과 조금 달라요</summary>

<br>

같은 날 다시 조회하면 저장해 둔 결과를 보여줘요. 오른쪽 위 **↻** 를 누르면 최신 정보로 다시 불러와요.
dak.gg 자체도 전적을 주기적으로 갱신하기 때문에, 랭커가 방금 한 판은 아직 안 보일 수 있어요.
</details>

## 🛠 직접 빌드하기

Windows + [Python 3.11 이상](https://www.python.org/downloads/)이 필요해요. 실행에 필요한 외부 라이브러리는 없어요 (tkinter 기본 내장).

```powershell
# 소스로 바로 실행
python gui.pyw

# 명령어 버전 (실험체 이름으로 조회)
python main.py 재키

# 테스트
python -m unittest discover tests

# exe + 배포용 zip 만들기 → dist/ 폴더
python -m pip install pyinstaller
python build.py
```

<details>
<summary>📁 폴더 구조</summary>

```
├─ gui.pyw            창 버전 (exe의 시작점)
├─ main.py            명령어 버전
├─ build.py           exe·zip 빌드 스크립트
├─ src/
│  ├─ fetcher.py      dak.gg 데이터 요청 (연결 재사용·압축·동시 요청)
│  ├─ selector.py     추천 루트 선정 규칙
│  ├─ service.py      조회·캐시·설정
│  ├─ characters.py   실험체 검색 (초성·한영 변환)
│  ├─ icons.py        실험체·티어 아이콘 캐시
│  ├─ pngutil.py      PNG 읽기/쓰기, 둥근 도형 (외부 라이브러리 없이)
│  └─ appicon.py      앱 아이콘 그리기
├─ tests/             선정 규칙·검색 테스트
├─ packaging/         zip에 들어가는 사용법.txt
└─ assets/            앱 아이콘
```

</details>

## ⚠️ 알려드려요

- [dak.gg](https://dak.gg/er)에 공개된 정보를 읽어 오는 **비공식 팬 프로그램**이에요. dak.gg, Nimble Neuron(이터널 리턴 개발사)과는 관련이 없어요.
- dak.gg에 부담을 주지 않도록 동시 요청 수를 제한하고, 같은 날 같은 실험체는 저장해 둔 결과를 써요.
- 이터널 리턴 및 실험체 이미지의 권리는 Nimble Neuron에 있어요.

## 📄 라이선스

[MIT](LICENSE)
