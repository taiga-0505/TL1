# ========================================================
# 波均し (デザイントークン / ウィジェットファクトリ)
# ファイルの役割: 画面の色・寸法・書体を一元管理し、
#                 CustomTkinter ウィジェットの生成を定型化する
#
# 出典: Claude Design ハンドオフ「波均し UI.dc.html」
#       3タブUIモックアップ設計-handoff/3-ui/project/
#
# 色はすべて CustomTkinter の [ライト, ダーク] 2値で持つ。
# appearance_mode が "System" のままでも両テーマが成立する。
# ========================================================
import customtkinter as ctk


# ============================
# カラートークン
# ============================

# --- 面 ---
BG_WINDOW      = ["#EEF2F4", "#12161B"]   # ウィンドウ地
SURFACE_CARD   = ["#FFFFFF", "#1A2027"]   # カード面
SURFACE_INPUT  = ["#F7F9FA", "#10151A"]   # 入力欄
SURFACE_FIELD  = ["#F0F3F5", "#1E262E"]   # ドロップダウン / ポップアップパネル
SURFACE_LOG    = ["#F7F9FA", "#0E1317"]   # ログ面 (入力欄よりわずかに沈める)
SURFACE_MUTED  = ["#E7ECEF", "#263038"]   # 副ボタン
TRACK          = ["#DDE4E8", "#263038"]   # スライダー溝 / プログレス溝
SURFACE_HOVER  = ["#DCE3E7", "#2A343D"]   # 副ボタンホバー / パネル行ホバー
SURFACE_OFF    = ["#F0F3F5", "#161B21"]   # 無効化された入力欄

# --- 境界線 ---
BORDER         = ["#D3DBE0", "#2A333D"]   # 通常の枠線・区切り線
BORDER_STRONG  = ["#B9C4CC", "#3A4550"]   # 控えめボタンの枠 / パネルの外周
BORDER_OFF     = ["#E1E7EB", "#232A31"]   # 無効時の枠線

# --- 文字 ---
TEXT           = ["#16202A", "#E6EDF3"]   # 本文
TEXT_MUTED     = ["#5C6A76", "#93A1AE"]   # 補足・注記・カード見出し
TEXT_DISABLED  = ["#A3AEB8", "#5A6773"]   # 無効
TEXT_SUBTLE    = ["#3B4A56", "#C3CDD6"]   # 控えめボタンの文字

# --- アクセント (ティール) ---
ACCENT          = ["#12897F", "#2FB3A6"]
ACCENT_HOVER    = ["#0E766D", "#3FC7B9"]
ACCENT_ACTIVE   = ["#0A5F58", "#229287"]
ACCENT_OFF      = ["#B7D6D2", "#21463F"]  # 無効時もティールの系統を残す
ON_ACCENT       = ["#FFFFFF", "#08211F"]  # アクセント面に載せる文字
ON_ACCENT_OFF   = ["#6E8781", "#6E8781"]  # 無効なアクセント面に載せる文字

# --- 状態色 ---
SUCCESS        = ["#2E8B62", "#4CB782"]
WARNING        = ["#A9711C", "#D9A441"]
ERROR          = ["#C0453F", "#E06C75"]
LAMP_OFF       = ["#A3AEB8", "#5A6773"]   # 接続ランプ 消灯


# ============================
# 余白スケール (この5値だけを padx / pady に使う)
# ============================
S4  = 4    # ラベルと補足の行内間隔
S8  = 8    # ボタン間、チェック横
S12 = 12   # 行と行、カードとカード
S16 = 16   # カード内側、ウィンドウ内側
S24 = 24   # セクション間


# ============================
# 角丸
# ============================
R_CARD    = 14  # カード / ポップアップパネル
R_CONTROL = 10  # ボタン / 入力欄 / ドロップダウン / タブ
R_BAR     = 4   # プログレスバー / スライダー溝 (高さ8pxなので4で完全な丸)
R_CHECK   = 6   # チェックボックス


# ============================
# 書体 (Meiryo 前提 / 4段階のみ)
# ============================
_FAMILY = "Meiryo"

FONT_HEADING = (_FAMILY, 13, "bold")   # 見出し
FONT_CARD    = (_FAMILY, 12, "bold")   # カード見出し
FONT_BODY    = (_FAMILY, 12)           # 本文・ラベル・入力
FONT_HINT    = (_FAMILY, 10)           # 補足・注記・ログ
FONT_TAB     = (_FAMILY, 13)           # タブ (非選択)
FONT_TAB_ON  = (_FAMILY, 13, "bold")   # タブ (選択中)


# ============================
# 寸法
# ============================
H_FIELD    = 32    # 入力欄 / ドロップダウン / 控えめボタン
H_BUTTON   = 36    # 主ボタン / 副ボタン
H_SMALL    = 28    # 行内の小さなボタン
H_BAR      = 8     # プログレスバー
H_ROW      = 34    # ドロップダウンの項目行
H_TAB      = 40    # タブ
W_TAB      = 132   # タブ1枚の最小幅
W_LABEL    = 168   # ラベル列 (「出力フォーマット」が折り返さない幅)
W_LABEL_ADV = 200  # 詳細設定タブのラベル列
W_INPUT_SM = 130   # 短い数値入力欄
BORDER_W   = 1
BORDER_W_FOCUS = 2


# ============================
# カード
# ============================
class Card(ctk.CTkFrame):
    """
    見出し + 1px 区切り線 + 本体を持つカード。

    関連する項目をここにまとめて視線の流れを作る。
    中身は self.body に配置する。
    """

    def __init__(self, parent, title=None, **kwargs):
        kwargs.setdefault("fg_color", SURFACE_CARD)
        kwargs.setdefault("corner_radius", R_CARD)
        super().__init__(parent, **kwargs)
        self.grid_columnconfigure(0, weight=1)

        row = 0
        if title:
            head = ctk.CTkLabel(self, text=title, font=FONT_CARD,
                                text_color=TEXT_MUTED, anchor="w")
            head.grid(row=row, column=0, sticky="ew",
                      padx=S16, pady=(S16, S4))
            row += 1

            divider(self).grid(row=row, column=0, sticky="ew",
                               padx=S16, pady=(0, S12))
            row += 1

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=row, column=0, sticky="nsew",
                       padx=S16, pady=(0 if title else S16, S16))
        self.grid_rowconfigure(row, weight=1)


def divider(parent, **kwargs):
    """高さ1pxの区切り線。片側罫線が使えないため Frame で代用する。"""
    kwargs.setdefault("height", 1)
    kwargs.setdefault("fg_color", BORDER)
    kwargs.setdefault("corner_radius", 0)
    return ctk.CTkFrame(parent, **kwargs)


def form_grid(frame, label_width=W_LABEL):
    """
    3カラム (ラベル / 入力 / 補足) のグリッドを設定する。

    ラベル列は最小幅を確保し、入力列だけが伸びる。
    125% / 150% 拡大でも比率が保たれる。
    """
    frame.grid_columnconfigure(0, weight=0, minsize=label_width)
    frame.grid_columnconfigure(1, weight=1)
    frame.grid_columnconfigure(2, weight=0)


# ============================
# ラベル
# ============================
def label(parent, text, **kwargs):
    """本文ラベル (フォーム左列)"""
    kwargs.setdefault("font", FONT_BODY)
    kwargs.setdefault("text_color", TEXT)
    kwargs.setdefault("anchor", "w")
    return ctk.CTkLabel(parent, text=text, **kwargs)


def hint(parent, text, **kwargs):
    """補足・注記 (フォーム右列)"""
    kwargs.setdefault("font", FONT_HINT)
    kwargs.setdefault("text_color", TEXT_MUTED)
    kwargs.setdefault("anchor", "w")
    kwargs.setdefault("justify", "left")
    return ctk.CTkLabel(parent, text=text, **kwargs)


def note(parent, text, **kwargs):
    """カード末尾の注意書き (補足よりさらに落とす)"""
    kwargs.setdefault("font", FONT_HINT)
    kwargs.setdefault("text_color", TEXT_DISABLED)
    kwargs.setdefault("anchor", "w")
    kwargs.setdefault("justify", "left")
    return ctk.CTkLabel(parent, text=text, **kwargs)


# ============================
# ボタン
# ============================
# 主従を「塗り / 塗り(無彩) / 枠線のみ」の3段で表す。
# 画面内でアクセントの塗りは主ボタン1つだけに絞る。

def primary_button(parent, text, **kwargs):
    """主ボタン — アクセントの塗り。1画面に1つ。"""
    kwargs.setdefault("font", FONT_CARD)
    kwargs.setdefault("height", H_BUTTON)
    kwargs.setdefault("corner_radius", R_CONTROL)
    kwargs.setdefault("fg_color", ACCENT)
    kwargs.setdefault("hover_color", ACCENT_HOVER)
    kwargs.setdefault("text_color", ON_ACCENT)
    kwargs.setdefault("text_color_disabled", ON_ACCENT_OFF)
    btn = ctk.CTkButton(parent, text=text, **kwargs)
    btn._nm_kind = "primary"
    return btn


def secondary_button(parent, text, **kwargs):
    """副ボタン — 無彩色の塗り。主ボタンの隣に置く。"""
    kwargs.setdefault("font", FONT_BODY)
    kwargs.setdefault("height", H_BUTTON)
    kwargs.setdefault("corner_radius", R_CONTROL)
    kwargs.setdefault("fg_color", SURFACE_MUTED)
    kwargs.setdefault("hover_color", SURFACE_HOVER)
    kwargs.setdefault("text_color", TEXT)
    kwargs.setdefault("text_color_disabled", TEXT_DISABLED)
    btn = ctk.CTkButton(parent, text=text, **kwargs)
    btn._nm_kind = "secondary"
    return btn


def outline_button(parent, text, **kwargs):
    """控えめボタン — 枠線のみ。「参照」「詳細設定」など。"""
    kwargs.setdefault("font", FONT_HINT)
    kwargs.setdefault("height", H_FIELD)
    kwargs.setdefault("corner_radius", R_CONTROL)
    kwargs.setdefault("fg_color", "transparent")
    kwargs.setdefault("hover_color", SURFACE_HOVER)
    kwargs.setdefault("border_width", BORDER_W)
    kwargs.setdefault("border_color", BORDER_STRONG)
    kwargs.setdefault("text_color", TEXT_SUBTLE)
    kwargs.setdefault("text_color_disabled", TEXT_DISABLED)
    btn = ctk.CTkButton(parent, text=text, **kwargs)
    btn._nm_kind = "outline"
    return btn


def set_button_state(btn, enabled):
    """
    ボタンの有効 / 無効を切り替える。

    CustomTkinter は state="disabled" でも fg_color を変えないため、
    面の色も種類に応じて手当てする。
    """
    kind = getattr(btn, "_nm_kind", "secondary")
    if enabled:
        btn.configure(state="normal")
        if kind == "primary":
            btn.configure(fg_color=ACCENT, hover_color=ACCENT_HOVER)
        elif kind == "secondary":
            btn.configure(fg_color=SURFACE_MUTED, hover_color=SURFACE_HOVER)
        else:
            btn.configure(border_color=BORDER_STRONG)
    else:
        btn.configure(state="disabled")
        if kind == "primary":
            btn.configure(fg_color=ACCENT_OFF)
        elif kind == "secondary":
            btn.configure(fg_color=SURFACE_MUTED)
        else:
            btn.configure(border_color=BORDER_OFF)


# ============================
# 入力欄
# ============================
def entry(parent, **kwargs):
    """1行入力欄。フォーカスは枠線の色と太さだけで示し、位置は動かさない。"""
    kwargs.setdefault("font", FONT_BODY)
    kwargs.setdefault("height", H_FIELD)
    kwargs.setdefault("corner_radius", R_CONTROL)
    kwargs.setdefault("fg_color", SURFACE_INPUT)
    kwargs.setdefault("border_width", BORDER_W)
    kwargs.setdefault("border_color", BORDER)
    kwargs.setdefault("text_color", TEXT)
    kwargs.setdefault("placeholder_text_color", TEXT_DISABLED)
    ent = ctk.CTkEntry(parent, **kwargs)
    _bind_focus_border(ent)
    return ent


def textbox(parent, **kwargs):
    """複数行入力欄"""
    kwargs.setdefault("font", FONT_BODY)
    kwargs.setdefault("corner_radius", R_CONTROL)
    kwargs.setdefault("fg_color", SURFACE_INPUT)
    kwargs.setdefault("border_width", BORDER_W)
    kwargs.setdefault("border_color", BORDER)
    kwargs.setdefault("text_color", TEXT)
    return ctk.CTkTextbox(parent, **kwargs)


def log_box(parent, **kwargs):
    """ログ表示欄。行間を広めに取り、面は入力欄よりわずかに沈める。"""
    kwargs.setdefault("font", FONT_HINT)
    kwargs.setdefault("corner_radius", R_CONTROL)
    kwargs.setdefault("fg_color", SURFACE_LOG)
    kwargs.setdefault("border_width", BORDER_W)
    kwargs.setdefault("border_color", BORDER)
    kwargs.setdefault("text_color", TEXT_MUTED)
    return ctk.CTkTextbox(parent, **kwargs)


def _bind_focus_border(widget):
    """フォーカス時に枠線を 1px→2px / アクセント色にする"""
    def _on_in(_event=None):
        if widget.cget("state") != "disabled":
            widget.configure(border_width=BORDER_W_FOCUS, border_color=ACCENT)

    def _on_out(_event=None):
        widget.configure(border_width=BORDER_W, border_color=BORDER)

    try:
        inner = widget._entry
        inner.bind("<FocusIn>", _on_in, add="+")
        inner.bind("<FocusOut>", _on_out, add="+")
    except Exception:
        pass


def set_entry_state(ent, enabled):
    """入力欄の有効 / 無効を切り替える (面と枠線も落とす)"""
    if enabled:
        ent.configure(state="normal", fg_color=SURFACE_INPUT,
                      border_width=BORDER_W, border_color=BORDER,
                      text_color=TEXT)
    else:
        ent.configure(state="disabled", fg_color=SURFACE_OFF,
                      border_width=BORDER_W, border_color=BORDER_OFF,
                      text_color=TEXT_DISABLED)


# ============================
# その他のコントロール
# ============================
def checkbox(parent, text, **kwargs):
    kwargs.setdefault("font", FONT_BODY)
    kwargs.setdefault("corner_radius", R_CHECK)
    kwargs.setdefault("checkbox_width", 18)
    kwargs.setdefault("checkbox_height", 18)
    kwargs.setdefault("border_width", BORDER_W)
    kwargs.setdefault("border_color", BORDER_STRONG)
    kwargs.setdefault("hover_color", ACCENT)
    kwargs.setdefault("fg_color", ACCENT)
    kwargs.setdefault("checkmark_color", ON_ACCENT)
    kwargs.setdefault("text_color", TEXT)
    kwargs.setdefault("text_color_disabled", TEXT_DISABLED)
    return ctk.CTkCheckBox(parent, text=text, **kwargs)


def slider(parent, **kwargs):
    kwargs.setdefault("height", 16)
    kwargs.setdefault("corner_radius", R_BAR)
    kwargs.setdefault("button_length", 0)
    kwargs.setdefault("fg_color", TRACK)
    kwargs.setdefault("progress_color", ACCENT)
    kwargs.setdefault("button_color", ACCENT)
    kwargs.setdefault("button_hover_color", ACCENT_HOVER)
    return ctk.CTkSlider(parent, **kwargs)


def progressbar(parent, **kwargs):
    kwargs.setdefault("height", H_BAR)
    kwargs.setdefault("corner_radius", R_BAR)
    kwargs.setdefault("fg_color", TRACK)
    kwargs.setdefault("progress_color", ACCENT)
    return ctk.CTkProgressBar(parent, **kwargs)


def lamp(parent, **kwargs):
    """接続状態を示す 8px の丸ランプ (角丸 Frame で代用)"""
    kwargs.setdefault("width", 8)
    kwargs.setdefault("height", 8)
    kwargs.setdefault("corner_radius", 4)
    kwargs.setdefault("fg_color", LAMP_OFF)
    return ctk.CTkFrame(parent, **kwargs)


def panel(parent, **kwargs):
    """ドロップダウン / ポップアップの浮動パネル"""
    kwargs.setdefault("fg_color", SURFACE_FIELD)
    kwargs.setdefault("corner_radius", R_CARD)
    kwargs.setdefault("border_width", BORDER_W)
    kwargs.setdefault("border_color", BORDER_STRONG)
    return ctk.CTkFrame(parent, **kwargs)


def _monitor_workarea(x, y, win):
    """
    座標 (x, y) を含むモニタの作業領域を (左, 上, 右, 下) で返す。

    winfo_screenwidth() はプライマリモニタしか見ないため、
    マルチモニタ環境ではサブモニタ上のポップアップが誤って画面端に寄せられる。
    Windows では実際のモニタを問い合わせ、失敗したらプライマリを使う。
    """
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                        ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                        ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]

        class POINT(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

        MONITOR_DEFAULTTONEAREST = 2
        user32 = ctypes.windll.user32
        handle = user32.MonitorFromPoint(POINT(int(x), int(y)), MONITOR_DEFAULTTONEAREST)
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if handle and user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            r = info.rcWork
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()


def prepare_popup(win, x, y):
    """
    浮動パネル用 Toplevel を、生成直後・中身を組む前に呼ぶ。

    Windows では overrideredirect のウィンドウが一度でも既定位置で実体化すると、
    後から wm_geometry で位置を変えても反映されず画面左上に残ることがある。
    最初のマップ前に位置を与えておけば、そこに出る。

    withdraw / deiconify で隠す手は使わない。
    再表示のタイミングで描画位置と当たり判定がずれ、
    「隣の項目が反応する」「クリックが効かない」不具合になるため。
    """
    win.wm_overrideredirect(True)
    win.wm_geometry(f"+{int(x)}+{int(y)}")


def _app_is_foreground():
    """このアプリが最前面かどうか。判定できない環境では True を返す。"""
    try:
        import os
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value == os.getpid()
    except Exception:
        return True


def grab_popup(win, on_dismiss):
    """
    浮動パネルの開閉を、フォーカスではなくポインタの grab で管理する。

    <FocusOut> で閉じてはいけない。
    Windows では overrideredirect のウィンドウをアクティブ化できないため、
    パネル内をクリックした瞬間に <FocusOut> が飛び、
    ボタンの command が走る前にウィンドウが destroy される。
    行き場を失ったクリックはそのまま背後の本体ウィンドウに届くので、
    「押しても何も起きない」「真下にある無関係なボタンが反応する」
    という症状になる。

    grab 中はアプリ内のクリックがすべてこのウィンドウに届く。
    パネルの外側かどうかは画面座標で判定する。
    """
    win.update_idletasks()
    try:
        win.grab_set()
    except Exception:
        pass

    def _maybe_dismiss(event):
        if not win.winfo_exists():
            return
        x0, y0 = win.winfo_rootx(), win.winfo_rooty()
        inside = (x0 <= event.x_root < x0 + win.winfo_width()
                  and y0 <= event.y_root < y0 + win.winfo_height())
        if not inside:
            on_dismiss()

    # 子ウィジェット上のクリックもトップレベルまで伝播するため、
    # 内側の判定を通してからでないと閉じない。
    win.bind('<Button-1>', _maybe_dismiss, add='+')
    win.bind('<Escape>', lambda e: on_dismiss(), add='+')
    win.focus_set()

    # パネルは -topmost なので、他アプリに切り替えても手前に居座ってしまう。
    # <FocusOut> は使えない (上記の理由) ため、
    # アプリが最前面から外れていないかを定期的に見て閉じる。
    master = win.master.winfo_toplevel()

    def _watch():
        if not win.winfo_exists():
            return
        try:
            gone = (not master.winfo_exists()
                    or not master.winfo_ismapped()
                    or not _app_is_foreground())
        except Exception:
            return
        if gone:
            on_dismiss()
            return
        win.after(120, _watch)

    win.after(120, _watch)


def release_popup(win):
    """grab を解放する。destroy の前に必ず呼ぶ。"""
    try:
        win.grab_release()
    except Exception:
        pass


def place_popup(win, content, x, y):
    """
    overrideredirect の Toplevel を、中身の実寸に合わせて配置する。
    中身を組み終えたあとに呼ぶ (prepare_popup と対で使う)。

    位置だけ (+x+y) を指定すると、ウィンドウが中身より小さいまま実体化することがある。
    その状態でも子ウィジェットは描画されるため、見えているのにクリックが
    背後のウィンドウへ抜ける (別のボタンが押される) という不具合になる。
    実寸を測って幅と高さまで指定し、最前面に出す。

    位置は prepare_popup で与えた値と同じものを渡すこと。
    画面からはみ出す場合だけ寄せ直す。
    """
    win.update_idletasks()
    w = max(content.winfo_reqwidth(), 1)
    h = max(content.winfo_reqheight(), 1)

    # 画面外にはみ出さないように寄せる (ポップアップのあるモニタの中で判断する)
    left, top, right, bottom = _monitor_workarea(x, y, win)
    x = min(max(int(x), left), max(left, right - w))
    y = min(max(int(y), top), max(top, bottom - h))

    win.wm_geometry(f"{w}x{h}+{x}+{y}")
    win.lift()
    try:
        win.attributes("-topmost", True)
    except Exception:
        pass


def panel_item(parent, text, selected=False, **kwargs):
    """
    浮動パネルの項目行。

    選択中の項目は塗りつぶさず、アクセントの文字色とチェックだけで示す。
    """
    kwargs.setdefault("font", FONT_BODY)
    kwargs.setdefault("height", H_ROW)
    kwargs.setdefault("corner_radius", R_CONTROL)
    kwargs.setdefault("anchor", "w")
    kwargs.setdefault("fg_color", "transparent")
    kwargs.setdefault("hover_color", SURFACE_HOVER)
    kwargs.setdefault("text_color", ACCENT if selected else TEXT)
    return ctk.CTkButton(parent, text=text, **kwargs)


# ============================
# タブ
# ============================
def style_tabview(tabview):
    """
    CTkTabview をデザインに合わせる。

    選択中タブだけがアクセントの塗り。文字色はタブごとに変えられないため、
    切り替えのたびに sync_tab_text_colors() で塗り直す。
    """
    tabview.configure(
        fg_color=BG_WINDOW,
        corner_radius=0,
        segmented_button_fg_color=BG_WINDOW,
        segmented_button_selected_color=ACCENT,
        segmented_button_selected_hover_color=ACCENT_HOVER,
        segmented_button_unselected_color=SURFACE_CARD,
        segmented_button_unselected_hover_color=SURFACE_HOVER,
        segmented_button_font=FONT_TAB,
    )
    # タブの高さ・幅・角丸には公開オプションが無いため内部ウィジェットに直接指定する。
    # _button_height は行の最小高さの計算にも使われるので、
    # 併せて書き換えてからグリッドを組み直さないとタブが潰れる。
    try:
        tabview._button_height = H_TAB
        seg = tabview._segmented_button
        seg.configure(corner_radius=R_CONTROL, height=H_TAB)
        for btn in seg._buttons_dict.values():
            btn.configure(width=W_TAB, height=H_TAB, corner_radius=R_CONTROL)
        tabview._configure_grid()
    except Exception:
        pass


def sync_tab_text_colors(tabview):
    """選択中タブの文字をアクセント上の色に、非選択を補足色にする"""
    try:
        seg = tabview._segmented_button
        current = tabview.get()
        for name, btn in seg._buttons_dict.items():
            if name == current:
                btn.configure(text_color=ON_ACCENT, font=FONT_TAB_ON)
            else:
                btn.configure(text_color=TEXT_MUTED, font=FONT_TAB)
    except Exception:
        pass
