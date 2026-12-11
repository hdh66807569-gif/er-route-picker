"""입력한 실험체 이름(한글/영문/초성/별칭/한영키 실수)을 dak.gg 실험체 정보로 바꾼다."""

CHOSUNG = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNGSUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONGSUNG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ", "ㄿ",
            "ㅀ", "ㅁ", "ㅂ", "ㅄ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]

# 두벌식 자판: 영문 키 → 자모 (대문자는 Shift)
KEYMAP = {
    "q": "ㅂ", "w": "ㅈ", "e": "ㄷ", "r": "ㄱ", "t": "ㅅ", "y": "ㅛ", "u": "ㅕ", "i": "ㅑ", "o": "ㅐ",
    "p": "ㅔ", "a": "ㅁ", "s": "ㄴ", "d": "ㅇ", "f": "ㄹ", "g": "ㅎ", "h": "ㅗ", "j": "ㅓ", "k": "ㅏ",
    "l": "ㅣ", "z": "ㅋ", "x": "ㅌ", "c": "ㅊ", "v": "ㅍ", "b": "ㅠ", "n": "ㅜ", "m": "ㅡ",
    "Q": "ㅃ", "W": "ㅉ", "E": "ㄸ", "R": "ㄲ", "T": "ㅆ", "O": "ㅒ", "P": "ㅖ",
}
COMPOUND_VOWEL = {("ㅗ", "ㅏ"): "ㅘ", ("ㅗ", "ㅐ"): "ㅙ", ("ㅗ", "ㅣ"): "ㅚ", ("ㅜ", "ㅓ"): "ㅝ",
                  ("ㅜ", "ㅔ"): "ㅞ", ("ㅜ", "ㅣ"): "ㅟ", ("ㅡ", "ㅣ"): "ㅢ"}
COMPOUND_FINAL = {("ㄱ", "ㅅ"): "ㄳ", ("ㄴ", "ㅈ"): "ㄵ", ("ㄴ", "ㅎ"): "ㄶ", ("ㄹ", "ㄱ"): "ㄺ",
                  ("ㄹ", "ㅁ"): "ㄻ", ("ㄹ", "ㅂ"): "ㄼ", ("ㄹ", "ㅅ"): "ㄽ", ("ㄹ", "ㅌ"): "ㄾ",
                  ("ㄹ", "ㅍ"): "ㄿ", ("ㄹ", "ㅎ"): "ㅀ", ("ㅂ", "ㅅ"): "ㅄ"}


def eng_to_kor(text: str) -> str:
    """한/영 키를 안 바꾸고 친 글자를 한글로 바꾼다. 'wozl' → '재키', 'td' → 'ㅅㅇ'."""
    seq = [KEYMAP.get(ch, KEYMAP.get(ch.lower(), ch)) for ch in text]
    is_v = lambda j: j in JUNGSUNG  # noqa: E731
    is_c = lambda j: j in CHOSUNG  # noqa: E731
    out, i, n = [], 0, len(seq)
    while i < n:
        j = seq[i]
        if is_c(j) and i + 1 < n and is_v(seq[i + 1]):
            cho, v = j, seq[i + 1]
            i += 2
            if i < n and (v, seq[i]) in COMPOUND_VOWEL:
                v = COMPOUND_VOWEL[(v, seq[i])]
                i += 1
            jong = ""
            # 다음 자음은 그 뒤에 모음이 오지 않을 때만 받침이 된다
            if i < n and seq[i] in JONGSUNG and not (i + 1 < n and is_v(seq[i + 1])):
                jong = seq[i]
                i += 1
                if (i < n and (jong, seq[i]) in COMPOUND_FINAL
                        and not (i + 1 < n and is_v(seq[i + 1]))):
                    jong = COMPOUND_FINAL[(jong, seq[i])]
                    i += 1
            code = 0xAC00 + (CHOSUNG.index(cho) * 21 + JUNGSUNG.index(v)) * 28 + JONGSUNG.index(jong)
            out.append(chr(code))
        elif is_v(j) and i + 1 < n and (j, seq[i + 1]) in COMPOUND_VOWEL:
            out.append(COMPOUND_VOWEL[(j, seq[i + 1])])
            i += 2
        else:
            out.append(j)
            i += 1
    return "".join(out)


class CharacterNotFound(Exception):
    pass


def _norm(s: str) -> str:
    return "".join(s.split()).lower()


def chosung(s: str) -> str:
    """'수아' → 'ㅅㅇ'. 한글이 아닌 글자는 그대로 둔다."""
    out = []
    for ch in s:
        code = ord(ch) - 0xAC00
        out.append(CHOSUNG[code // 588] if 0 <= code < 11172 else ch)
    return "".join(out)


def _matches_one(character: dict, q: str) -> bool:
    name = _norm(character["name"])
    return q in name or q in _norm(character["key"]) or q in chosung(name)


def matches_query(character: dict, query: str) -> bool:
    """검색어가 이름/영문 key/초성에 포함되는지. 영문으로 친 한글(한영키 실수)도 찾는다."""
    q = _norm(query)
    if not q:
        return True
    if _matches_one(character, q):
        return True
    if any("a" <= ch.lower() <= "z" for ch in query):
        k = _norm(eng_to_kor("".join(query.split())))
        return k != q and _matches_one(character, k)
    return False


def find_character(query: str, characters: list[dict], aliases: dict[str, str] | None = None) -> dict:
    """characters: [{"id", "key", "name"}]. 못 찾거나 여러 개면 CharacterNotFound."""
    q = _norm(query)
    if aliases:
        for alias, target in aliases.items():
            if _norm(alias) == q:
                q = _norm(target)
                break

    # 1) 한글 이름 또는 영문 key 정확히 일치 (한영키 실수로 친 것도)
    k = _norm(eng_to_kor("".join(query.split())))
    for c in characters:
        if q in (_norm(c["name"]), _norm(c["key"])):
            return c
    for c in characters:
        if k == _norm(c["name"]):
            return c

    # 2) 부분 일치(초성 포함)가 딱 하나면 그걸로
    partial = [c for c in characters if q and matches_query(c, q)]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = ", ".join(c["name"] for c in partial)
        raise CharacterNotFound(f"'{query}'에 해당하는 실험체가 여러 명입니다: {names}")
    raise CharacterNotFound(f"'{query}' 실험체를 찾을 수 없습니다.")
