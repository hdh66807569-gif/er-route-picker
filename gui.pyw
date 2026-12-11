"""ER 장인 루트 검색기 - 창(GUI) 버전.

더블클릭하거나 `pythonw gui.pyw`로 실행한다. (Python 기본 내장 tkinter만 사용)
"""

import base64
import ctypes
import queue
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from concurrent.futures import Future, ThreadPoolExecutor

from src.appicon import render as render_app_icon
from src.characters import matches_query
from src.fetcher import DakggError
from src.icons import IconStore
from src.pngutil import hex_rgba, round_rect
from src.selector import Selection, time_ago
from src.service import (APP_NAME, APP_VERSION, CACHE_DIR, RouteService, copy_to_clipboard,
                         save_config_value)

# ---------------- 디자인 토큰 ----------------
BG = "#0f1115"
SURFACE = "#15181e"
CARD = "#1c2027"
CARD_HOVER = "#232832"
BORDER = "#262b34"
TEXT = "#eceef2"
TEXT2 = "#a4a9b4"
MUTED = "#6b7180"
ACCENT = "#f0b232"
ON_ACCENT = "#17130a"
SUCCESS = "#5ecf8e"
DANGER = "#ef6b63"


def blend(c1: str, c2: str, t: float) -> str:
    a, b = hex_rgba(c1), hex_rgba(c2)
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


ACCENT_SOFT = blend(CARD, ACCENT, 0.10)
ACCENT_LINE = blend(CARD, ACCENT, 0.55)

TILE_W, TILE_H, ICON = 82, 100, 56
GRID_PAD = 20
SIDE_W = 392
CARD_W, CARD_H = SIDE_W - 40, 106
CARD_GAP = 8
TIER_ICON = 22
STALE = "#5a5f6a"  # 오래된 루트 사용일 색 (최근일수록 SUCCESS 초록에 가깝다)


def age_color(days: float, max_days: float = 7) -> str:
    """루트를 쓴 지 오래될수록 초록 → 회색."""
    return blend(SUCCESS, STALE, min(max(days / max_days, 0.0), 1.0))


def pick_font(*candidates: str) -> str:
    fams = set(tkfont.families())
    return next((c for c in candidates if c in fams), "TkDefaultFont")


def enable_dark_titlebar(root: tk.Tk) -> None:
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        on = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))
        r, g, b, _ = hex_rgba(BG)
        color = ctypes.c_int(r | (g << 8) | (b << 16))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), ctypes.sizeof(color))
    except Exception:  # noqa: BLE001 - 윈도우 버전에 따라 지원 안 될 수 있음
        pass


class Images:
    """PNG 바이트 → tk.PhotoImage. 같은 모양은 한 번만 만든다."""

    def __init__(self):
        self._cache: dict = {}

    def png(self, key, data: bytes) -> tk.PhotoImage:
        if key not in self._cache:
            self._cache[key] = tk.PhotoImage(data=base64.b64encode(data))
        return self._cache[key]

    def rect(self, w, h, r, fill, border=None, bw=1.0, alpha=255) -> tk.PhotoImage:
        key = ("rect", w, h, r, fill, border, bw, alpha)
        if key not in self._cache:
            data = round_rect(w, h, r, hex_rgba(fill, alpha) if fill else None,
                              hex_rgba(border) if border else None, bw)
            self._cache[key] = tk.PhotoImage(data=base64.b64encode(data))
        return self._cache[key]


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.service = RouteService()
        self.cfg = self.service.cfg
        self.icons = IconStore(self.service.client, CACHE_DIR)
        self.img = Images()
        self.events: queue.Queue = queue.Queue()
        self.lookup_pool = ThreadPoolExecutor(max_workers=3)
        self.icon_pool = ThreadPoolExecutor(max_workers=8)
        self.inflight: dict[str, Future] = {}

        self.season: dict | None = None
        self.tiers: list[dict] = []
        self.characters: list[dict] = []
        self.visible: list[dict] = []
        self.icon56: dict[str, tk.PhotoImage] = {}
        self.icon72: dict[str, tk.PhotoImage] = {}
        self.tier_icons: dict[int, tk.PhotoImage] = {}
        self.menu: tk.Toplevel | None = None
        self.tile_items: dict[str, dict] = {}
        self.hover_key: str | None = None
        self.selected: dict | None = None
        self.only_favs = False

        # 오른쪽 패널 상태
        self.state = "empty"  # empty | loading | result | error
        self.result: Selection | None = None
        self.result_cached = False
        self.error_msg = ""
        self.show_rejects = False
        self.copied_idx: int | None = None
        self.pulse = 0

        self.F_KR = pick_font("Noto Sans KR", "맑은 고딕", "Malgun Gothic")
        self.F_KR_MED = pick_font("Noto Sans KR Medium", self.F_KR)
        self.F_NUM = pick_font("Segoe UI Semibold", "Segoe UI", self.F_KR)
        self.F_SYM = pick_font("Segoe UI Symbol", "Segoe UI", self.F_KR)

        # 창 제목 = 작업표시줄 이름. 버전은 넣지 않고 프로그램 안(왼쪽 아래)에만 작게 표시한다.
        root.title(APP_NAME)
        root.configure(bg=BG)
        # 창·작업표시줄 아이콘
        self._app_icons = [self.img.png(("app", s), render_app_icon(s)) for s in (64, 32)]
        root.iconphoto(True, *self._app_icons)
        # 추천 5개가 들어가도록 세로를 넉넉히 (작은 화면에서는 화면에 맞춤)
        height = max(600, min(800, root.winfo_screenheight() - 90))
        root.geometry(f"1060x{height}")
        root.minsize(900, 600)
        root.update_idletasks()  # 창 핸들이 생긴 뒤에 제목줄을 어둡게 바꿔야 적용된다
        enable_dark_titlebar(root)
        self._build()
        self._poll_events()
        self._run(self.service.meta, self._on_meta)

    # =====================================================================
    # 화면 구성
    # =====================================================================
    def _build(self):
        self.left = tk.Frame(self.root, bg=BG)
        self.left.pack(side="left", fill="both", expand=True)
        self.side = tk.Canvas(self.root, width=SIDE_W, bg=SURFACE, highlightthickness=0,
                              yscrollincrement=20)
        self.side.pack(side="right", fill="y")
        self.side.configure(yscrollcommand=self._draw_side_thumb)

        # --- 왼쪽 상단: 제목 + 검색 ---
        head = tk.Frame(self.left, bg=BG)
        head.pack(fill="x", padx=GRID_PAD + 4, pady=(22, 0))
        title = tk.Frame(head, bg=BG)
        title.pack(side="left")
        tk.Label(title, text="실험체", bg=BG, fg=TEXT, font=(self.F_KR_MED, 18)).pack(side="left")
        self.count_lbl = tk.Label(title, text="", bg=BG, fg=MUTED, font=(self.F_KR, 11))
        self.count_lbl.pack(side="left", padx=(8, 0), pady=(6, 0))

        self.search = tk.Canvas(head, width=280, height=40, bg=BG, highlightthickness=0)
        self.search.pack(side="right")
        self.search_bg = self.search.create_image(0, 0, anchor="nw",
                                                  image=self.img.rect(280, 40, 10, CARD, BORDER))
        # 돋보기 아이콘
        self.search.create_oval(13, 13, 24, 24, outline=MUTED, width=1.6)
        self.search.create_line(22.5, 22.5, 27, 27, fill=MUTED, width=1.8, capstyle="round")
        self.query = tk.StringVar()
        self.entry = tk.Entry(self.search, textvariable=self.query, bg=CARD, fg=TEXT, bd=0,
                              insertbackground=TEXT, relief="flat", font=(self.F_KR, 11),
                              highlightthickness=0)
        self.search.create_window(36, 20, anchor="w", window=self.entry, width=228, height=26)
        # 안내 문구: 입력칸 위에 겹쳐 두고, 글자를 치면 숨긴다
        self.placeholder = tk.Label(self.entry, text="실험체 검색 (수아, ㅅㅇ)", bg=CARD, fg=MUTED,
                                    font=(self.F_KR, 10), anchor="w", cursor="xterm")
        self.placeholder.place(x=1, rely=0.5, anchor="w")
        self.placeholder.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.query.trace_add("write", lambda *_: self._on_query())
        self.entry.bind("<FocusIn>", lambda e: self._search_focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._search_focus(False))
        self.entry.bind("<Return>", self._on_enter)
        self.entry.bind("<Escape>", lambda e: self.query.set(""))

        # --- 필터 탭 ---
        tabs = tk.Canvas(self.left, height=34, bg=BG, highlightthickness=0)
        tabs.pack(fill="x", padx=GRID_PAD + 4, pady=(14, 6))
        self.tabs = tabs
        self._draw_tabs()

        # --- 실험체 그리드 ---
        wrap = tk.Frame(self.left, bg=BG)
        wrap.pack(fill="both", expand=True, padx=(GRID_PAD - 6, 6), pady=(0, 12))
        self.grid = tk.Canvas(wrap, bg=BG, highlightthickness=0, yscrollincrement=20)
        self.grid.pack(side="left", fill="both", expand=True)
        self.thumb = tk.Canvas(wrap, width=6, bg=BG, highlightthickness=0)
        self.thumb.pack(side="right", fill="y", pady=4)
        self.grid.configure(yscrollcommand=self._draw_thumb)
        self.grid.bind("<Configure>", lambda e: self._layout())
        self.grid.bind("<Motion>", self._on_grid_motion)
        self.grid.bind("<Leave>", lambda e: self._set_hover(None))
        self.grid.bind("<Button-1>", self._on_grid_click)
        self.grid.bind("<Button-3>", self._on_grid_right_click)
        self.grid.create_text(20, 30, anchor="nw", text="실험체 목록 불러오는 중…", fill=MUTED,
                              font=(self.F_KR, 10), tags="loading")

        self.root.bind_all("<MouseWheel>", self._on_wheel)
        self.side.bind("<Configure>", lambda e: self._render_side())

        # --- 알림(토스트) ---
        self.toast = tk.Canvas(self.root, height=40, bg=BG, highlightthickness=0)
        self._toast_job = None

    def _search_focus(self, focused: bool):
        self.search.itemconfigure(
            self.search_bg, image=self.img.rect(280, 40, 10, CARD, ACCENT_LINE if focused else BORDER,
                                                1.5 if focused else 1.0))

    def _draw_tabs(self):
        c = self.tabs
        c.delete("all")
        x = 0
        n_fav = len(self.favorites())
        for label, value in (("전체", False), (f"즐겨찾기  {n_fav}", True)):
            active = self.only_favs == value
            w = tkfont.Font(family=self.F_KR_MED, size=10).measure(label) + 28
            bg = self.img.rect(w, 32, 16, TEXT if active else CARD, None if active else BORDER)
            tag = f"tab{int(value)}"
            c.create_image(x, 1, anchor="nw", image=bg, tags=tag)
            c.create_text(x + w / 2, 17, text=label, fill=BG if active else TEXT2,
                          font=(self.F_KR_MED, 10), tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda e, v=value: self._set_filter(v))
            c.tag_bind(tag, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(tag, "<Leave>", lambda e: c.configure(cursor=""))
            x += w + 8

    def _set_filter(self, only_favs: bool):
        self.only_favs = only_favs
        self._draw_tabs()
        self._apply_filter()

    # =====================================================================
    # 실험체 그리드
    # =====================================================================
    def favorites(self) -> list[str]:
        return list(self.cfg.get("favorites") or [])

    def _on_meta(self, meta, error):
        if error:
            self.grid.itemconfigure("loading", text=f"불러오지 못했어요: {error}", fill=DANGER)
            return
        self.season, characters, self.tiers = meta
        self.characters = sorted(characters, key=lambda c: c["name"])
        self.grid.delete("loading")
        self._create_tiles()
        self._apply_filter()
        self._load_icons()
        self._load_tier_icons()
        # 즐겨찾기 실험체는 미리 조회해 둔다 → 누르면 바로 뜸
        by_name = {c["name"]: c for c in self.characters}
        for name in self.favorites():
            if name in by_name:
                self._start_lookup(by_name[name], refresh=False)
        last = self.cfg.get("last_selected")
        if last in by_name:
            self.select(by_name[last], announce=False)
            self.root.after(50, lambda: self._scroll_to(by_name[last]["key"]))

    def _create_tiles(self):
        g = self.grid
        placeholder = self.img.rect(ICON, ICON, ICON * 0.26, CARD)
        for c in self.characters:
            k = c["key"]
            self.tile_items[k] = {
                "bg": g.create_image(0, 0, anchor="nw", state="hidden"),
                "icon": g.create_image(0, 0, anchor="nw", image=placeholder),
                "name": g.create_text(0, 0, anchor="n", text=c["name"], fill=TEXT2,
                                      font=(self.F_KR, 9)),
                "star": g.create_text(0, 0, text="★", fill=ACCENT, font=(self.F_SYM, 9),
                                      state="hidden"),
            }

    def _apply_filter(self):
        q = self.query.get()
        favs = set(self.favorites())
        self.visible = [c for c in self.characters
                        if matches_query(c, q) and (not self.only_favs or c["name"] in favs)]
        vis = {c["key"] for c in self.visible}
        for k, items in self.tile_items.items():
            st = "normal" if k in vis else "hidden"
            for name in ("icon", "name"):
                self.grid.itemconfigure(items[name], state=st)
            if k not in vis:
                self.grid.itemconfigure(items["bg"], state="hidden")
                self.grid.itemconfigure(items["star"], state="hidden")
        self.count_lbl.configure(text=f"{len(self.visible)}")
        self.grid.delete("empty")
        if not self.visible and self.characters:
            msg = "즐겨찾기한 실험체가 없어요" if self.only_favs and not q else "검색 결과가 없어요"
            self.grid.create_text(8, 24, anchor="nw", text=msg, fill=MUTED,
                                  font=(self.F_KR, 10), tags="empty")
        self._layout()
        self.grid.yview_moveto(0)

    def _columns(self) -> int:
        return max(1, (self.grid.winfo_width() - 4) // TILE_W)

    def _tile_w(self) -> int:
        """열 수에 맞춰 타일 폭을 늘려 그리드가 가로를 꽉 채우게 한다."""
        return max(TILE_W, (self.grid.winfo_width() - 4) // self._columns())

    def _layout(self):
        if not self.tile_items:
            return
        cols, tw = self._columns(), self._tile_w()
        favs = set(self.favorites())
        for i, c in enumerate(self.visible):
            x, y = (i % cols) * tw + 2, (i // cols) * TILE_H + 4
            it = self.tile_items[c["key"]]
            self.grid.coords(it["bg"], x + 2, y + 2)
            self.grid.coords(it["icon"], x + (tw - ICON) / 2, y + 10)
            self.grid.coords(it["name"], x + tw / 2, y + ICON + 18)
            self.grid.coords(it["star"], x + tw / 2 + ICON / 2 - 2, y + 13)
            self.grid.itemconfigure(it["star"], state="normal" if c["name"] in favs else "hidden")
            self._paint_tile(c["key"])
        rows = (len(self.visible) + cols - 1) // cols
        self.grid.configure(scrollregion=(0, 0, cols * tw, rows * TILE_H + 12))

    def _scroll_to(self, key: str):
        idx = next((i for i, c in enumerate(self.visible) if c["key"] == key), None)
        if idx is None:
            return
        self.grid.update_idletasks()
        cols = self._columns()
        rows = max(1, (len(self.visible) + cols - 1) // cols)
        top = (idx // cols) * TILE_H
        view_h = self.grid.winfo_height()
        total = rows * TILE_H + 12
        y0, y1 = self.grid.canvasy(0), self.grid.canvasy(view_h)
        if top < y0 or top + TILE_H > y1:
            self.grid.yview_moveto(max(0, top - view_h / 3) / total)

    def _paint_tile(self, key: str):
        it = self.tile_items.get(key)
        if not it:
            return
        sel = self.selected is not None and self.selected["key"] == key
        hov = self.hover_key == key
        tw = self._tile_w()
        if sel:
            img = self.img.rect(tw - 4, TILE_H - 4, 14, ACCENT_SOFT, ACCENT_LINE, 1.5)
        elif hov:
            img = self.img.rect(tw - 4, TILE_H - 4, 14, CARD)
        else:
            img = None
        if img is not None:
            self.grid.itemconfigure(it["bg"], image=img, state="normal")
        else:
            self.grid.itemconfigure(it["bg"], state="hidden")
        self.grid.itemconfigure(it["name"], fill=ACCENT if sel else (TEXT if hov else TEXT2),
                                font=(self.F_KR_MED if sel else self.F_KR, 9))

    def _tile_at(self, event) -> dict | None:
        x, y = self.grid.canvasx(event.x) - 2, self.grid.canvasy(event.y) - 4
        if x < 0 or y < 0:
            return None
        cols = self._columns()
        col, row = int(x // self._tile_w()), int(y // TILE_H)
        if col >= cols:
            return None
        i = row * cols + col
        return self.visible[i] if 0 <= i < len(self.visible) else None

    def _set_hover(self, key):
        if key == self.hover_key:
            return
        old, self.hover_key = self.hover_key, key
        if old:
            self._paint_tile(old)
        if key:
            self._paint_tile(key)
        self.grid.configure(cursor="hand2" if key else "")

    def _on_grid_motion(self, event):
        c = self._tile_at(event)
        self._set_hover(c["key"] if c else None)

    def _on_grid_click(self, event):
        c = self._tile_at(event)
        if c:
            self.select(c)

    def _on_query(self):
        if self.query.get():
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=1, rely=0.5, anchor="w")
        if self.characters:
            self._apply_filter()

    def _on_enter(self, _e):
        if self.visible:
            self.select(self.visible[0])

    def _draw_thumb(self, first, last):
        first, last = float(first), float(last)
        t = self.thumb
        t.delete("all")
        if first <= 0 and last >= 1:
            return
        h = t.winfo_height()
        t.create_rectangle(1, first * h, 5, max(last * h, first * h + 24), fill=BORDER, outline="")

    def _on_wheel(self, event):
        w = self.root.winfo_containing(event.x_root, event.y_root)
        steps = -int(event.delta / 120) * 3
        if w is self.grid or w is self.thumb:
            self.grid.yview_scroll(steps, "units")
        elif w is self.side:
            self.side.yview_scroll(steps, "units")

    # ---------- 아이콘 ----------
    def _load_icons(self):
        for c in self.characters:
            cached = (self.icons.cached(c, 56), self.icons.cached(c, 72))
            if all(cached):
                self._on_icon(c, {56: cached[0], 72: cached[1]})
            else:
                fut = self.icon_pool.submit(self.icons.get, c, (56, 72))
                fut.add_done_callback(lambda f, c=c: self.events.put(
                    (lambda: self._on_icon(c, f.result()) if not f.exception() else None)))

    def _load_tier_icons(self):
        wanted = {k.lower() for k in self.cfg["allowed_tiers"]}
        for t in self.tiers:
            if t["key"].lower() not in wanted:
                continue
            fut = self.icon_pool.submit(self.icons.tier, t, TIER_ICON)
            fut.add_done_callback(lambda f, t=t: self.events.put(
                (lambda: self._on_tier_icon(t, f.result())) if not f.exception() else (lambda: None)))

    def _on_tier_icon(self, t: dict, png: bytes | None):
        if not png:
            return
        self.tier_icons[t["id"]] = self.img.png(("tier", t["id"]), png)
        if self.state == "result":
            self._render_side()

    # ---------- 우클릭 메뉴 (즐겨찾기 등록) ----------
    def _on_grid_right_click(self, event):
        c = self._tile_at(event)
        if not c:
            return
        self._close_menu()
        is_fav = c["name"] in self.favorites()
        label = "즐겨찾기 해제" if is_fav else "즐겨찾기 등록"
        glyph = "☆" if is_fav else "★"
        f_item = tkfont.Font(family=self.F_KR_MED, size=10)
        w = max(180, f_item.measure(label) + 76)
        h = 92
        key_color = "#010203"  # 이 색은 투명하게 처리돼 둥근 모서리 바깥이 비친다

        m = tk.Toplevel(self.root)
        m.overrideredirect(True)
        m.attributes("-topmost", True)
        try:
            m.attributes("-transparentcolor", key_color)
        except tk.TclError:
            key_color = SURFACE
        m.configure(bg=key_color)
        cv = tk.Canvas(m, width=w, height=h, bg=key_color, highlightthickness=0)
        cv.pack()
        cv.create_image(0, 0, anchor="nw", image=self.img.rect(w, h, 12, CARD, "#353b46", 1.2))
        cv.create_text(16, 22, anchor="w", text=c["name"], fill=TEXT2, font=(self.F_KR, 9))
        cv.create_line(12, 40, w - 12, 40, fill=BORDER)
        item_n = self.img.rect(w - 12, 36, 8, CARD)
        item_h = self.img.rect(w - 12, 36, 8, CARD_HOVER)
        bg = cv.create_image(6, 48, anchor="nw", image=item_n, tags="item")
        cv.create_text(24, 66, text=glyph, fill=ACCENT, font=(self.F_SYM, 11), tags="item")
        cv.create_text(40, 66, anchor="w", text=label, fill=TEXT, font=(self.F_KR_MED, 10), tags="item")
        cv.tag_bind("item", "<Enter>", lambda e: (cv.itemconfigure(bg, image=item_h), cv.configure(cursor="hand2")))
        cv.tag_bind("item", "<Leave>", lambda e: (cv.itemconfigure(bg, image=item_n), cv.configure(cursor="")))

        def choose(_e=None):
            self._close_menu()
            self.toggle_favorite(c)

        cv.tag_bind("item", "<Button-1>", choose)
        m.bind("<Escape>", lambda e: self._close_menu())
        m.bind("<FocusOut>", lambda e: self._close_menu())
        m.bind("<Return>", choose)

        # 화면 밖으로 나가지 않게 위치를 잡는다
        x = min(event.x_root + 2, self.root.winfo_screenwidth() - w - 8)
        y = min(event.y_root + 2, self.root.winfo_screenheight() - h - 8)
        m.geometry(f"{w}x{h}+{x}+{y}")
        self.menu = m
        m.focus_force()

    def _close_menu(self):
        if self.menu is not None:
            m, self.menu = self.menu, None
            m.destroy()

    def _on_icon(self, c: dict, pngs: dict):
        if 56 in pngs:
            self.icon56[c["key"]] = self.img.png(("i56", c["key"]), pngs[56])
            self.grid.itemconfigure(self.tile_items[c["key"]]["icon"], image=self.icon56[c["key"]])
        if 72 in pngs:
            self.icon72[c["key"]] = self.img.png(("i72", c["key"]), pngs[72])
            if self.selected and self.selected["key"] == c["key"]:
                self._render_side()

    # =====================================================================
    # 조회
    # =====================================================================
    def select(self, c: dict, refresh: bool = False, announce: bool = True):
        prev = self.selected
        self.selected = c
        if prev:
            self._paint_tile(prev["key"])
        self._paint_tile(c["key"])
        if self.cfg.get("last_selected") != c["name"]:
            self.cfg["last_selected"] = c["name"]
            save_config_value("last_selected", c["name"])
        self.show_rejects = False
        self.copied_idx = None
        if c is not prev:
            self.side.yview_moveto(0)  # 다른 실험체를 고르면 오른쪽 패널을 맨 위부터

        hit = None if refresh else self.service.cached_result(c, self.season)
        if hit is not None:
            self._show_result(c, hit, True, announce)
            return
        self.state = "loading"
        self._render_side()
        self._animate_loading()
        self._start_lookup(c, refresh, announce)

    def _start_lookup(self, c: dict, refresh: bool, announce: bool = True):
        key = c["key"]
        fut = self.inflight.get(key)
        if fut is None or (refresh and fut.done()):
            fut = self.lookup_pool.submit(
                self.service.lookup_character, c, self.season, self.tiers, refresh)
            self.inflight[key] = fut
            fut.add_done_callback(lambda f: self.events.put(lambda: self.inflight.pop(key, None)))
        fut.add_done_callback(lambda f: self.events.put(lambda: self._on_lookup_done(c, f, announce)))

    def _on_lookup_done(self, c: dict, fut: Future, announce: bool):
        if not self.selected or self.selected["key"] != c["key"] or self.state != "loading":
            return  # 그 사이 다른 실험체를 골랐거나 이미 표시함
        err = fut.exception()
        if err:
            self.state = "error"
            self.error_msg = str(err) if isinstance(err, DakggError) else f"오류: {err}"
            self._render_side()
            return
        sel, from_cache = fut.result()
        self._show_result(c, sel, from_cache, announce)

    def _show_result(self, c: dict, sel: Selection, from_cache: bool, announce: bool):
        self.state = "result"
        self.result = sel
        self.result_cached = from_cache
        if sel.found and announce:
            self.copy(0, quiet=False)
        self._render_side()

    def copy(self, idx: int, quiet: bool = False):
        if not self.result or idx >= len(self.result.picks):
            return
        route = self.result.picks[idx].route_id
        ok = copy_to_clipboard(str(route))
        self.copied_idx = idx if ok else None
        if not quiet:
            self.show_toast(f"{idx + 1}순위 루트 #{route} 복사됨" if ok else "클립보드 복사 실패")
        self._render_side()

    def toggle_favorite(self, c: dict | None = None):
        c = c or self.selected
        if not c:
            return
        name = c["name"]
        favs = self.favorites()
        if name in favs:
            favs.remove(name)
            self.show_toast(f"{name} 즐겨찾기 해제")
        else:
            favs.append(name)
            self.show_toast(f"{name} 즐겨찾기 추가")
        self.cfg["favorites"] = favs
        save_config_value("favorites", favs)
        self._draw_tabs()
        if self.only_favs:
            self._apply_filter()
        else:
            self._layout()
        self._render_side()

    # =====================================================================
    # 오른쪽 패널
    # =====================================================================
    def _render_side(self):
        s = self.side
        s.delete("all")
        x0 = 20

        if not self.selected:
            h = max(s.winfo_height(), 400)
            s.create_image(SIDE_W / 2, h / 2 - 40, image=self.img.rect(64, 64, 32, CARD))
            s.create_text(SIDE_W / 2, h / 2 - 40, text="⌖", fill=ACCENT, font=(self.F_SYM, 22))
            s.create_text(SIDE_W / 2, h / 2 + 12, text="실험체를 선택하세요", fill=TEXT,
                          font=(self.F_KR_MED, 13))
            s.create_text(SIDE_W / 2, h / 2 + 32, anchor="n", width=280, justify="center", fill=MUTED,
                          font=(self.F_KR, 10),
                          text="장인 랭킹 상위 랭커들이 최근 쓴 루트를\n1~5순위로 추천해 드려요")
            s.create_text(SIDE_W / 2, h - 18, text=f"{APP_NAME} v{APP_VERSION}", fill=STALE,
                          font=(self.F_KR, 8))
            s.configure(scrollregion=(0, 0, SIDE_W, h))
            return

        c = self.selected
        # --- 헤더 ---
        y = 24
        icon = self.icon72.get(c["key"])
        if icon:
            s.create_image(x0, y, anchor="nw", image=icon)
        else:
            s.create_image(x0, y, anchor="nw", image=self.img.rect(72, 72, 18, CARD))
        s.create_text(x0 + 88, y + 18, anchor="w", text=c["name"], fill=TEXT, font=(self.F_KR_MED, 18))
        sub = f"{self.season['name']} · 랭크" if self.season else ""
        s.create_text(x0 + 88, y + 50, anchor="w", text=sub, fill=MUTED, font=(self.F_KR, 10))

        is_fav = c["name"] in self.favorites()
        self._icon_button(SIDE_W - 20 - 36 - 8 - 36, y + 18, "★" if is_fav else "☆",
                          ACCENT if is_fav else TEXT2, "fav", self.toggle_favorite)
        self._icon_button(SIDE_W - 20 - 36, y + 18, "↻", TEXT2, "refresh",
                          lambda: self.select(c, refresh=True))

        # --- dak.gg 장인 랭킹 바로가기 (추천 루트 위) ---
        self._leaderboard_link(x0, 110, c)

        # --- 섹션 제목 ---
        y = 172
        s.create_text(x0, y, anchor="w", text="추천 루트", fill=TEXT, font=(self.F_KR_MED, 12))
        if self.state == "result":
            note = "오늘 저장된 결과" if self.result_cached else "방금 조회함"
            s.create_text(SIDE_W - 20, y, anchor="e", text=note, fill=MUTED, font=(self.F_KR, 9))
        elif self.state == "loading":
            s.create_text(SIDE_W - 20, y, anchor="e", text="불러오는 중…", fill=MUTED, font=(self.F_KR, 9))
        y += 20

        if self.state == "loading":
            n = self.cfg.get("top_n", 5)
            for i in range(n):
                self._skeleton_card(x0, y + i * (CARD_H + CARD_GAP), i)
            y += n * (CARD_H + CARD_GAP)
        elif self.state == "error":
            s.create_image(x0, y, anchor="nw", image=self.img.rect(CARD_W, 80, 14, CARD, BORDER))
            s.create_text(x0 + 18, y + 40, anchor="w", width=CARD_W - 36, text=self.error_msg,
                          fill=DANGER, font=(self.F_KR, 10))
            y += 90
        elif self.state == "result" and self.result:
            if not self.result.picks:
                s.create_image(x0, y, anchor="nw", image=self.img.rect(CARD_W, 96, 14, CARD, BORDER))
                s.create_text(x0 + CARD_W / 2, y + 36, text="조건을 만족하는 랭커가 없어요",
                              fill=TEXT, font=(self.F_KR_MED, 11))
                s.create_text(x0 + CARD_W / 2, y + 62, fill=MUTED, font=(self.F_KR, 9),
                              text="미스릴 이상 · 사용률 20% 이상 · 최근 7일 루트 사용")
                y += 106
            for i, p in enumerate(self.result.picks):
                self._route_card(x0, y, i, p)
                y += CARD_H + CARD_GAP

            # --- 제외된 장인 ---
            rej = sorted(self.result.rejections, key=lambda r: -r.mmr)
            if rej:
                y += 8
                arrow = "▾" if self.show_rejects else "▸"
                s.create_text(x0, y + 8, anchor="w", fill=TEXT2, font=(self.F_KR, 10),
                              text=f"{arrow}  제외된 장인 {len(rej)}명", tags="rejtoggle")
                s.tag_bind("rejtoggle", "<Button-1>", lambda e: self._toggle_rejects())
                s.tag_bind("rejtoggle", "<Enter>", lambda e: s.configure(cursor="hand2"))
                s.tag_bind("rejtoggle", "<Leave>", lambda e: s.configure(cursor=""))
                y += 26
                if self.show_rejects:
                    for r in rej:
                        s.create_text(x0 + 14, y, anchor="nw", fill=TEXT2, font=(self.F_KR_MED, 9),
                                      text=r.nickname)
                        s.create_text(x0 + 14, y + 18, anchor="nw", fill=MUTED, font=(self.F_KR, 9),
                                      text=f"{r.tier_name} {r.mmr} RP · {r.reason}")
                        y += 42
        # 맨 아래: 프로그램 이름·버전 (작업표시줄에는 버전을 넣지 않으므로 여기서 확인)
        y += 16
        s.create_text(SIDE_W / 2, y + 8, text=f"{APP_NAME} v{APP_VERSION}  ·  데이터 dak.gg",
                      fill=STALE, font=(self.F_KR, 8))
        y += 16
        s.configure(scrollregion=(0, 0, SIDE_W, max(y + 12, s.winfo_height())))

    def _leaderboard_link(self, x, y, c):
        """추천 루트 위에 놓는 'dak.gg 장인 랭킹' 바로가기 줄."""
        s = self.side
        tag = "lblink"
        h = 40
        normal = self.img.rect(CARD_W, h, 12, CARD, BORDER)
        hover = self.img.rect(CARD_W, h, 12, CARD_HOVER, "#353b46")
        bg = s.create_image(x, y, anchor="nw", image=normal, tags=tag)
        s.create_text(x + 16, y + h / 2, anchor="w", text="🏆", fill=ACCENT,
                      font=("Segoe UI Emoji", 11), tags=tag)
        label = s.create_text(x + 42, y + h / 2, anchor="w", text=f"{c['name']} 장인 랭킹 보기",
                              fill=TEXT, font=(self.F_KR_MED, 10), tags=tag)
        go = s.create_text(x + CARD_W - 16, y + h / 2, anchor="e", text="dak.gg  ↗", fill=MUTED,
                           font=(self.F_KR, 9), tags=tag)
        url = self.service.leaderboard_url(c["key"])

        def enter(_e):
            s.itemconfigure(bg, image=hover)
            s.itemconfigure(label, fill=ACCENT)
            s.itemconfigure(go, fill=ACCENT)
            s.configure(cursor="hand2")

        def leave(_e):
            s.itemconfigure(bg, image=normal)
            s.itemconfigure(label, fill=TEXT)
            s.itemconfigure(go, fill=MUTED)
            s.configure(cursor="")

        def click(_e):
            webbrowser.open(url)
            self.show_toast(f"{c['name']} 장인 랭킹 페이지를 열었어요")

        s.tag_bind(tag, "<Enter>", enter)
        s.tag_bind(tag, "<Leave>", leave)
        s.tag_bind(tag, "<Button-1>", click)

    def _draw_side_thumb(self, first, last):
        """오른쪽 패널이 넘칠 때만 얇은 스크롤 표시를 그린다 (마우스 휠로 스크롤)."""
        s = self.side
        s.delete("sthumb")
        f, l = float(first), float(last)
        if l - f >= 0.999:
            return
        h = s.winfo_height()
        top = s.canvasy(0)
        y1, y2 = top + f * h + 6, top + l * h - 6
        s.create_line(SIDE_W - 6, y1, SIDE_W - 6, y2, width=4, capstyle="round",
                      fill="#3a404b", tags="sthumb")

    def _toggle_rejects(self):
        self.show_rejects = not self.show_rejects
        self._render_side()

    def _icon_button(self, x, cy, glyph, color, tag, command):
        s = self.side
        normal = self.img.rect(36, 36, 18, CARD, BORDER)
        hover = self.img.rect(36, 36, 18, CARD_HOVER, BORDER)
        bg = s.create_image(x, cy - 18, anchor="nw", image=normal, tags=tag)
        s.create_text(x + 18, cy, text=glyph, fill=color, font=(self.F_SYM, 13), tags=tag)
        s.tag_bind(tag, "<Enter>", lambda e: (s.itemconfigure(bg, image=hover), s.configure(cursor="hand2")))
        s.tag_bind(tag, "<Leave>", lambda e: (s.itemconfigure(bg, image=normal), s.configure(cursor="")))
        s.tag_bind(tag, "<Button-1>", lambda e: command())

    def _route_card(self, x, y, i, p):
        s = self.side
        top = i == 0
        tag = f"card{i}"
        fill, border = (ACCENT_SOFT, ACCENT_LINE) if top else (CARD, BORDER)
        normal = self.img.rect(CARD_W, CARD_H, 14, fill, border, 1.2)
        hover = self.img.rect(CARD_W, CARD_H, 14, blend(fill, "#ffffff", 0.03), ACCENT if top else "#353b46", 1.2)
        bg = s.create_image(x, y, anchor="nw", image=normal, tags=tag)

        # 순위 배지
        s.create_image(x + 18, y + 15, anchor="nw",
                       image=self.img.rect(26, 26, 13, ACCENT if top else BORDER), tags=tag)
        s.create_text(x + 31, y + 28, text=str(i + 1), fill=ON_ACCENT if top else TEXT2,
                      font=(self.F_NUM, 10), tags=tag)
        # 루트 번호
        s.create_text(x + 56, y + 28, anchor="w", text=f"#{p.route_id}", fill=ACCENT if top else TEXT,
                      font=(self.F_NUM, 21), tags=tag)
        # 같은 루트를 쓰는 랭커가 더 있으면 작은 칩으로 표시
        if p.also_used_by:
            num_w = tkfont.Font(family=self.F_NUM, size=21).measure(f"#{p.route_id}")
            chip = f"+{len(p.also_used_by)}명 사용"
            cw = tkfont.Font(family=self.F_KR_MED, size=8).measure(chip) + 16
            cx = x + 56 + num_w + 10
            s.create_image(cx, y + 18, anchor="nw", tags=tag,
                           image=self.img.rect(cw, 20, 10, blend(fill, ACCENT, 0.18) if top else CARD_HOVER))
            s.create_text(cx + cw / 2, y + 28, text=chip, fill=ACCENT if top else TEXT2,
                          font=(self.F_KR_MED, 8), tags=tag)

        # 복사 버튼
        copied = self.copied_idx == i
        bw, bh = 74, 30
        bx, by = x + CARD_W - bw - 16, y + 13
        btn_n = self.img.rect(bw, bh, 15, ACCENT if top else CARD_HOVER, None if top else "#353b46")
        btn_h = self.img.rect(bw, bh, 15, "#ffc94d" if top else "#2b313b", None if top else "#414856")
        btag = f"copy{i}"
        bimg = s.create_image(bx, by, anchor="nw", image=btn_n, tags=(tag, btag))
        s.create_text(bx + bw / 2, by + bh / 2, text="✓ 복사됨" if copied else "복사",
                      fill=(ON_ACCENT if top else (SUCCESS if copied else TEXT)),
                      font=(self.F_KR_MED, 9), tags=(tag, btag))

        # 랭커 정보: [티어 아이콘] 닉네임 ↗ (dak.gg 전적 링크)  티어 · RP
        w = p.ranker
        lx = x + 18
        tier_img = self.tier_icons.get(w.tier_id)
        ry = y + 60
        if tier_img:
            s.create_image(lx + 11, ry, image=tier_img, tags=tag)
            lx += 28
        ltag = f"link{i}"
        f_nick = tkfont.Font(family=self.F_KR_MED, size=10)
        nick = s.create_text(lx, ry, anchor="w", text=w.nickname, fill=TEXT,
                             font=(self.F_KR_MED, 10), tags=(tag, ltag))
        lx += f_nick.measure(w.nickname) + 4
        arrow = s.create_text(lx, ry - 1, anchor="w", text="↗", fill=MUTED, font=(self.F_SYM, 9),
                              tags=(tag, ltag))
        lx += 18
        s.create_text(lx, ry, anchor="w", text=f"{w.tier_name} · {w.mmr:,} RP",
                      fill=TEXT2, font=(self.F_KR, 9), tags=tag)

        # 사용률은 조금 더 눈에 띄게, 판 수는 흐리게, 루트 사용일은 오래될수록 회색으로
        f9 = tkfont.Font(family=self.F_KR, size=9)
        iy = y + 85
        ix = x + 18
        s.create_text(ix, iy, anchor="w", text="사용률", fill=MUTED, font=(self.F_KR, 9), tags=tag)
        ix += f9.measure("사용률") + 5
        rate = f"{w.pick_rate:.0%}"
        s.create_text(ix, iy - 1, anchor="w", text=rate, fill=TEXT, font=(self.F_NUM, 11), tags=tag)
        ix += tkfont.Font(family=self.F_NUM, size=11).measure(rate) + 5
        games = f"({w.pick_count}/{w.total_games}판)  ·  루트 사용"
        s.create_text(ix, iy, anchor="w", text=games, fill=MUTED, font=(self.F_KR, 9), tags=tag)
        ix += f9.measure(games) + 5
        ago, days = time_ago(p.last_played)
        s.create_text(ix, iy, anchor="w", text=ago, tags=tag,
                      fill=age_color(days, self.cfg.get("recent_days", 7)), font=(self.F_KR_MED, 9))

        url = self.service.player_url(w.nickname, self.season["type"], self.selected["key"])

        def enter(_e):
            s.itemconfigure(bg, image=hover)
            s.configure(cursor="hand2")

        def leave(_e):
            s.itemconfigure(bg, image=normal)
            s.configure(cursor="")

        def link_on(_e):
            s.itemconfigure(nick, fill=ACCENT, font=(self.F_KR_MED, 10, "underline"))
            s.itemconfigure(arrow, fill=ACCENT)

        def link_off(_e):
            s.itemconfigure(nick, fill=TEXT, font=(self.F_KR_MED, 10))
            s.itemconfigure(arrow, fill=MUTED)

        def click(_e):
            # 닉네임을 누르면 전적 페이지, 나머지는 루트 복사
            if ltag in s.gettags("current"):
                webbrowser.open(url)
                self.show_toast(f"{w.nickname} 전적 페이지를 열었어요")
            else:
                self.copy(i)

        s.tag_bind(tag, "<Enter>", enter)
        s.tag_bind(tag, "<Leave>", leave)
        s.tag_bind(btag, "<Enter>", lambda e: s.itemconfigure(bimg, image=btn_h))
        s.tag_bind(btag, "<Leave>", lambda e: s.itemconfigure(bimg, image=btn_n))
        s.tag_bind(ltag, "<Enter>", link_on)
        s.tag_bind(ltag, "<Leave>", link_off)
        s.tag_bind(tag, "<Button-1>", click)

    def _skeleton_card(self, x, y, i):
        s = self.side
        on = (self.pulse + i) % 2 == 0
        bar = blend(CARD, "#ffffff", 0.07 if on else 0.04)
        s.create_image(x, y, anchor="nw", image=self.img.rect(CARD_W, CARD_H, 14, CARD, BORDER, 1.2))
        s.create_image(x + 18, y + 15, anchor="nw", image=self.img.rect(26, 26, 13, bar))
        s.create_image(x + 56, y + 17, anchor="nw", image=self.img.rect(110, 22, 6, bar))
        s.create_image(x + 18, y + 53, anchor="nw", image=self.img.rect(170, 14, 5, bar))
        s.create_image(x + 18, y + 79, anchor="nw", image=self.img.rect(240, 12, 5, bar))

    def _animate_loading(self):
        if self.state != "loading":
            return
        self.pulse += 1
        self._render_side()
        self.root.after(450, self._animate_loading)

    # =====================================================================
    # 공통
    # =====================================================================
    def show_toast(self, text: str):
        t = self.toast
        t.delete("all")
        w = tkfont.Font(family=self.F_KR_MED, size=10).measure(text) + 40
        t.configure(width=w)
        t.create_image(0, 0, anchor="nw", image=self.img.rect(w, 40, 20, TEXT))
        t.create_text(w / 2, 20, text=text, fill=BG, font=(self.F_KR_MED, 10))
        # 실험체 목록 영역 가운데 아래에 띄운다
        left_w = self.left.winfo_width() or 600
        t.place(x=left_w / 2, rely=1.0, y=-24, anchor="s")
        tk.Misc.lift(t)  # Canvas.lift는 도형 순서용이라 위젯 자체를 올리려면 이렇게 부른다
        if self._toast_job:
            self.root.after_cancel(self._toast_job)
        self._toast_job = self.root.after(1800, self.toast.place_forget)

    def _run(self, work, done):
        fut = self.lookup_pool.submit(work)
        fut.add_done_callback(lambda f: self.events.put(
            lambda: done(None if f.exception() else f.result(), f.exception())))

    def _poll_events(self):
        try:
            while True:
                self.events.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(30, self._poll_events)


def main():
    try:  # 작업표시줄에 Python 아이콘 대신 이 앱 아이콘이 뜨게
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ERRoutePicker.App")
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
