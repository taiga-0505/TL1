# ========================================================
# 波均し (GUIコンポーネント)
# ファイルの役割: アプリケーションのUI構成、ユーザー操作の受付、設定の管理を行う
# ========================================================
import customtkinter as ctk
import tkinter.filedialog as filedialog
import tkinter as tk
import os
import threading
from tkinterdnd2 import TkinterDnD, DND_FILES
from core_processor import generate_comparison_image
from settings import load_settings, save_settings
from PIL import Image
from audio_player import AudioPlayer
import theme as T

# ============================
# UIサポートクラス: ToolTip
# ============================
class ToolTip:
    """
    ウィジェットにマウスホバーで表示されるツールチップ
    ユーザーが特定のボタンや項目にカーソルを合わせた際に補足説明を表示する
    """
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_window = None
        # マウスイベントのバインディング
        widget.bind('<Enter>', self._show)
        widget.bind('<Leave>', self._hide)

    def _show(self, event=None):
        # 既にツールチップが表示されている場合は何もしない
        if self.tip_window:
            return
        # 表示位置をウィジェットの右側に計算
        x = self.widget.winfo_rootx() + self.widget.winfo_width() + 5
        y = self.widget.winfo_rooty()
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True) # ウィンドウの枠を非表示にする
        tw.wm_geometry(f"+{x}+{y}")
        # ツールチップのラベル構成 (浮動パネルと同じ面・枠線を使う)
        mode = 1 if ctk.get_appearance_mode() == "Dark" else 0
        label = tk.Label(tw, text=self.text, justify='left',
                         background=T.SURFACE_FIELD[mode],
                         foreground=T.TEXT[mode],
                         highlightbackground=T.BORDER_STRONG[mode],
                         highlightthickness=T.BORDER_W,
                         relief='flat', borderwidth=0,
                         font=T.FONT_HINT, padx=T.S8, pady=T.S4)
        label.pack()

    def _hide(self, event=None):
        # ツールチップのウィンドウを破棄して非表示にする
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None

    def update_text(self, text):
        self.text = text


# ============================
# UIサポートクラス: DropdownWithTooltips
# ============================
class DropdownWithTooltips:
    """
    各項目に個別のツールチップを表示できるカスタムドロップダウン
    標準のComboBoxでは項目ごとのツールチップ表示が難しいため自作コンポーネントとして実装
    """
    def __init__(self, parent, options, tooltips=None, font=T.FONT_BODY, initial_value="", command=None, width=140):
        self.parent = parent
        self.options = options
        self.tooltips = tooltips or {}
        self.command = command
        self.current_value = initial_value
        self.dropdown_window = None
        self.font = font
        self.width = width
        self.enabled = True

        # 見た目は入力欄と同じ「面」にし、右端に開閉を示す ▼ を置く。
        # CTkButton 単体では文字を左・記号を右に置けないため、
        # 枠となる Frame の中にボタンと記号ラベルを並べる。
        self.frame = ctk.CTkFrame(parent, width=width, height=T.H_FIELD,
                                  corner_radius=T.R_CONTROL,
                                  fg_color=T.SURFACE_FIELD,
                                  border_width=T.BORDER_W,
                                  border_color=T.BORDER)
        self.frame.grid_propagate(False)
        self.frame.pack_propagate(False)
        self.frame.grid_columnconfigure(0, weight=1)
        self.frame.grid_rowconfigure(0, weight=1)

        self.button = ctk.CTkButton(self.frame, text=initial_value, font=font,
                                    command=self._toggle_dropdown,
                                    fg_color="transparent", hover=False,
                                    text_color=T.TEXT, anchor="w",
                                    corner_radius=T.R_CONTROL, height=T.H_FIELD - 2)
        self.button.grid(row=0, column=0, sticky="nsew", padx=(T.S4, 0))

        self.chevron = ctk.CTkLabel(self.frame, text="▼", font=(T.FONT_BODY[0], 9),
                                    text_color=T.TEXT_MUTED, width=18)
        self.chevron.grid(row=0, column=1, sticky="ns", padx=(0, T.S4))

        # 記号や余白をクリックしても開くようにする
        for w in (self.frame, self.chevron):
            w.bind("<Button-1>", lambda e: self._toggle_dropdown())

    def grid(self, **kwargs):
        self.frame.grid(**kwargs)

    def pack(self, **kwargs):
        self.frame.pack(**kwargs)

    def pack_forget(self):
        self.frame.pack_forget()

    def get(self):
        return self.current_value

    def set(self, value):
        self.current_value = value
        self.button.configure(text=value)

    def _set_open_look(self, is_open):
        """開いている間だけ枠線と記号をアクセント色にする"""
        if not self.enabled:
            return
        self.frame.configure(border_color=T.ACCENT if is_open else T.BORDER)
        self.chevron.configure(text="▲" if is_open else "▼",
                               text_color=T.ACCENT if is_open else T.TEXT_MUTED)

    def set_enabled(self, enabled):
        """
        有効 / 無効を切り替える。

        無効時は面と枠線を落とし、開けないようにする。
        """
        self.enabled = enabled
        if enabled:
            self.frame.configure(fg_color=T.SURFACE_FIELD, border_color=T.BORDER)
            self.button.configure(state="normal", text_color=T.TEXT)
            self.chevron.configure(text="▼", text_color=T.TEXT_MUTED)
        else:
            self._close_dropdown()
            self.frame.configure(fg_color=T.SURFACE_OFF, border_color=T.BORDER_OFF)
            self.button.configure(state="disabled", text_color=T.TEXT_DISABLED)
            self.chevron.configure(text="▼", text_color=T.TEXT_DISABLED)

    def _toggle_dropdown(self):
        # ドロップダウンウィンドウの開閉をトグルする
        if not self.enabled:
            return
        if self.dropdown_window and self.dropdown_window.winfo_exists():
            self._close_dropdown()
            return
        self._open_dropdown()

    def _open_dropdown(self):
        # フィールドの直下 4px にパネルを展開する
        x = self.frame.winfo_rootx()
        y = self.frame.winfo_rooty() + self.frame.winfo_height() + T.S4

        self.dropdown_window = dw = tk.Toplevel(self.parent)
        # 中身を組む前に位置を確定させる (後から動かすと画面左上に残る)
        T.prepare_popup(dw, x, y)
        dw.configure(bg=T.SURFACE_FIELD[1 if ctk.get_appearance_mode() == "Dark" else 0])

        # ドロップダウン全体の外枠パネル
        frame = T.panel(dw)
        frame.pack(fill="both", expand=True)

        self._item_tooltips = []
        for i, option in enumerate(self.options):
            # 項目間に 1px の区切り線を挿入
            if i > 0:
                T.divider(frame).pack(fill="x")

            # 選択中の項目は塗りつぶさず、アクセント文字色 + チェックで示す
            selected = (option == self.current_value)
            btn = T.panel_item(frame, option, selected=selected,
                               width=max(self.width, 160),
                               command=lambda opt=option: self._select(opt))
            btn.pack(fill="x")

            if selected:
                check = ctk.CTkLabel(btn, text="✓", font=T.FONT_CARD,
                                     text_color=T.ACCENT, fg_color="transparent")
                check.place(relx=1.0, rely=0.5, anchor="e", x=-T.S12)
                # 重ねたラベルがクリックを吸わないようにする
                check.bind("<Button-1>", lambda e, opt=option: self._select(opt))

            # 項目にツールチップが設定されている場合、ToolTipクラスを紐付け
            if option in self.tooltips:
                tt = ToolTip(btn, self.tooltips[option])
                self._item_tooltips.append(tt)

        # 中身を組んでから実寸に合わせて配置する
        # (位置だけ指定するとクリックが背後のウィンドウへ抜ける)
        T.place_popup(dw, frame, x, y)

        self._set_open_look(True)

        # パネルの外側がクリックされたら閉じる (フォーカスでは判定しない)
        T.grab_popup(dw, self._close_dropdown)

    def _select(self, value):
        # 項目が選択された際の処理
        self.current_value = value
        self.button.configure(text=value)
        self._close_dropdown()
        if self.command:
            self.command(value)

    def _close_dropdown(self):
        # ドロップダウンウィンドウを閉じる
        if self.dropdown_window and self.dropdown_window.winfo_exists():
            T.release_popup(self.dropdown_window)
            self.dropdown_window.destroy()
        self.dropdown_window = None
        self._set_open_look(False)


# ============================
# メインアプリケーションクラス (AppGUI)
# ============================
class AppGUI(ctk.CTk, TkinterDnD.DnDWrapper):
    def __init__(self, process_callback, generate_callback=None):
        super().__init__()
        # ドラッグ＆ドロップ機能の有効化
        self.TkdndVersion = TkinterDnD._require(self)
        self.process_callback = process_callback
        # 音源生成のコールバック (未指定の場合は生成ボタンを無効化する)
        self.generate_callback = generate_callback

        self.title("波均し - Audio Normalizer")
        self.configure(fg_color=T.BG_WINDOW)

        # 日本語フォントの設定 (Windows向け / theme.py のタイポスケール)
        self.jp_font = T.FONT_BODY
        self.jp_font_small = T.FONT_HINT

        # 起動時に前回の設定を読み込む
        self.settings = load_settings()

        # オーディオプレイヤーの初期化
        # 再生失敗はログ欄に出す (print だと GUI からは見えない)
        self.audio_player = AudioPlayer(on_error=lambda msg: self.after(0, lambda: self.log(msg)))

        # 詳細設定タブの値 (実行時はこの変数を参照する)
        self.silence_thresh = self.settings.get("silence_thresh", -40)
        self.min_silence_len = self.settings.get("min_silence_len", 100)
        self.high_pass_freq = self.settings.get("high_pass_freq", 0)
        self.noise_gate_thresh = self.settings.get("noise_gate_thresh", 0)

        # 音源生成タブの入力内容 (設定として保存・復元する)
        self.gen_prompt = self.settings.get("gen_prompt", "深夜の配信待機画面、静かでやさしいアンビエント")
        self.gen_kind = self.settings.get("gen_kind", "BGM(ループ)")
        self.gen_bars = self.settings.get("gen_bars", 8)
        self.gen_use_llm = self.settings.get("gen_use_llm", True)
        self.gen_apply_normalize = self.settings.get("gen_apply_normalize", True)
        self.gen_match_label = self.settings.get("gen_match_label", "コード進行まで合わせる")

        # UI要素の構築
        self._build_ui()

        # 中身に合わせてウィンドウサイズを決める
        # (固定値だと拡大率125%/150%の環境で右端や下端が見切れる)
        # 画面の高さの7割で頭打ちにし、溢れたぶんはスクロールで見せる
        self._fit_window(self, min_width=720, min_height=640, center_on=None,
                         req_size=self._max_tab_req_size(),
                         max_height=max(640, int(self.winfo_screenheight() * 0.7)))

        # ウィンドウが実際に表示されて実サイズが確定してから合わせ直す
        # (初回表示で中身が見えないことがあるため、念のため2回)
        self.after(0, self._reset_tab_scroll)
        self.after(200, self._reset_tab_scroll)

        # D&D設定 (ウィンドウ全体でファイルのドロップを受け付ける)
        self.drop_target_register(DND_FILES)
        self.dnd_bind('<<Drop>>', self.drop_handler)

        # ウィンドウを閉じるイベントで設定を保存するフックを登録
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        """
        タブ付きのメイン画面を組み立てる。

        一括処理・音源生成・詳細設定はすべてこのウィンドウ内のタブとして表示する
        (別ウィンドウにすると行き来が面倒なため)。
        """
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.tabview = ctk.CTkTabview(self, anchor="nw", command=self._on_tab_changed)
        self.tabview.grid(row=0, column=0, sticky="nsew",
                          padx=T.S16, pady=(0, T.S16))

        self.tab_batch = self.tabview.add("一括処理")
        self.tab_generate = self.tabview.add("音源生成")
        self.tab_advanced = self.tabview.add("詳細設定")

        # 選択中タブだけがアクセントの塗りになるよう色を差し替える
        T.style_tabview(self.tabview)

        # 中身はスクロール枠に載せる。
        # 縦に長いタブでもウィンドウを画面いっぱいに広げずに済む。
        self._tab_bodies = {
            "一括処理": self._scroll_body(self.tab_batch),
            "音源生成": self._scroll_body(self.tab_generate),
            "詳細設定": self._scroll_body(self.tab_advanced),
        }

        self._build_batch_tab(self._tab_bodies["一括処理"])
        self._build_advanced_tab(self._tab_bodies["詳細設定"])
        self._build_generator_tab(self._tab_bodies["音源生成"])
        self._switch_tab("一括処理")

    def _scroll_body(self, tab):
        """タブの中身を載せるスクロール枠を作って返す"""
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        body = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        return body

    # ノーマライズモードの右列に出す一言説明
    NORM_DESCRIPTIONS = {
        "ピーク": "波形の最大値を基準に音量を揃える",
        "LUFS": "配信・ゲーム向けの体感音量で揃えます",
    }

    def _build_batch_tab(self, p):
        """
        「一括処理」タブ: 音声一括ノーマライズのUI一式を
        「入出力 / 処理 / 実行」の3カードに分けて配置する
        """
        p.grid_columnconfigure(0, weight=1)
        card_row = 0

        # ══════════════════════════════════════
        # カード: 入出力
        # ══════════════════════════════════════
        card_io = T.Card(p, "入出力")
        card_io.grid(row=card_row, column=0, sticky="ew", pady=(0, T.S12))
        card_row += 1
        b = card_io.body
        T.form_grid(b)
        r = 0

        # --- 入力フォルダ/ファイル ---
        self.lbl_input = T.label(b, "入力元")
        self.lbl_input.grid(row=r, column=0, sticky="w", pady=(0, T.S12))
        self.entry_input = T.entry(b)
        self.entry_input.grid(row=r, column=1, sticky="ew", padx=T.S12, pady=(0, T.S12))
        self.btn_input = T.outline_button(b, "▣ 参照", command=self.select_input_folder, width=88)
        self.btn_input.grid(row=r, column=2, sticky="w", pady=(0, T.S12))
        r += 1

        # --- チェックボックス行（入力と同じフォルダに出力 ＋ サブフォルダも含める） ---
        chk_frame = ctk.CTkFrame(b, fg_color="transparent")
        chk_frame.grid(row=r, column=1, columnspan=2, sticky="w",
                       padx=T.S12, pady=(0, T.S12))

        self.var_same_dir = ctk.BooleanVar(value=self.settings.get("same_dir_output", False))
        self.chk_same_dir = T.checkbox(chk_frame, "入力と同じフォルダに出力する",
                                       variable=self.var_same_dir,
                                       command=self.toggle_output_state)
        self.chk_same_dir.pack(side="left")

        self.var_subfolders = ctk.BooleanVar(value=self.settings.get("include_subfolders", False))
        self.chk_subfolders = T.checkbox(chk_frame, "サブフォルダも含める",
                                         variable=self.var_subfolders)
        self.chk_subfolders.pack(side="left", padx=(T.S24, 0))
        r += 1

        # --- 出力フォルダ ---
        self.lbl_output = T.label(b, "出力フォルダ")
        self.lbl_output.grid(row=r, column=0, sticky="w")
        self.entry_output = T.entry(b)
        self.entry_output.grid(row=r, column=1, sticky="ew", padx=T.S12)
        self.btn_output = T.outline_button(b, "▣ 参照", command=self.select_output_folder, width=88)
        self.btn_output.grid(row=r, column=2, sticky="w")

        # 初期状態で「入力と同じフォルダに出力する」がオンなら出力先入力欄を無効化
        self.toggle_output_state()

        # ══════════════════════════════════════
        # カード: 処理
        # ══════════════════════════════════════
        card_proc = T.Card(p, "処理")
        card_proc.grid(row=card_row, column=0, sticky="ew", pady=(0, T.S12))
        card_row += 1
        b = card_proc.body
        T.form_grid(b)
        r = 0
        rowpad = (0, T.S12)

        # --- ノーマライズモード選択 ---
        self.lbl_norm_mode = T.label(b, "ノーマライズ")
        self.lbl_norm_mode.grid(row=r, column=0, sticky="w", pady=rowpad)

        # ツールチップの文言設定
        norm_tooltips = {
            "ピーク": "波形の最大値(dB)を基準に\n音量を調整します",
            "LUFS": "人間の聴覚に基づくラウドネスで\n音量を調整 (YouTube/Spotify等の業界標準)",
        }
        self.combo_norm_mode = DropdownWithTooltips(
            b, options=["ピーク", "LUFS"], tooltips=norm_tooltips,
            initial_value=self.settings.get("normalize_mode", "ピーク"),
            command=self._on_norm_mode_change, width=260
        )
        self.combo_norm_mode.grid(row=r, column=1, sticky="w", padx=T.S12, pady=rowpad)

        # ノーマライズモードの簡単な説明ラベル
        current_mode = self.settings.get("normalize_mode", "ピーク")
        self.lbl_norm_desc = T.hint(b, self.NORM_DESCRIPTIONS.get(current_mode, ""))
        self.lbl_norm_desc.grid(row=r, column=2, sticky="w", pady=rowpad)
        r += 1

        # --- 音量調整スライダー ---
        self.target_lufs = self.settings.get("target_lufs", -14.0)
        target_vol = self.settings.get("target_dbfs", -3.0)

        # ノーマライズモードに合わせてスライダーの設定値を分岐
        if current_mode == "LUFS":
            label_text, value_text = "目標LUFS", f"{self.target_lufs:5.1f} LUFS"
            slider_from, slider_to, slider_steps = -24, -9, 30
            slider_val = self.target_lufs
        else:
            label_text, value_text = "目標音量", f"{target_vol:5.1f} dB"
            slider_from, slider_to, slider_steps = -20, 0, 40
            slider_val = target_vol

        self.lbl_volume = T.label(b, label_text)
        self.lbl_volume.grid(row=r, column=0, sticky="w", pady=rowpad)
        self.slider_volume = T.slider(b, from_=slider_from, to=slider_to,
                                      number_of_steps=slider_steps,
                                      command=self.update_volume_label)
        self.slider_volume.set(slider_val)
        self.slider_volume.grid(row=r, column=1, sticky="w", padx=T.S12, pady=rowpad)

        # 数値は右列に固定幅で置き、動いても行の幅が変わらないようにする
        self.lbl_volume_value = ctk.CTkLabel(b, text=value_text, font=T.FONT_CARD,
                                             text_color=T.TEXT, width=88, anchor="e")
        self.lbl_volume_value.grid(row=r, column=2, sticky="e", pady=rowpad)
        r += 1

        # --- 無音カット設定 ---
        self.lbl_trim = T.label(b, "無音カット")
        self.lbl_trim.grid(row=r, column=0, sticky="w", pady=rowpad)
        self.combo_trim = DropdownWithTooltips(
            b, options=["無し", "前だけカット", "後ろだけカット", "前後カット"],
            initial_value=self.settings.get("trim_mode", "前後カット"), width=260
        )
        self.combo_trim.grid(row=r, column=1, sticky="w", padx=T.S12, pady=rowpad)

        # 「詳細設定」タブへ移動するショートカット
        self.btn_advanced = T.outline_button(b, "詳細設定 ▶", command=self._show_advanced_tab,
                                             width=104, height=T.H_SMALL)
        self.btn_advanced.grid(row=r, column=2, sticky="w", pady=rowpad)
        r += 1

        # --- ループ化処理 ---
        self.lbl_loop = T.label(b, "ループ化処理")
        self.lbl_loop.grid(row=r, column=0, sticky="w", pady=rowpad)
        loop_tooltips = {
            "無し": "ループ化処理を行いません",
            "SE向け(クロスフェード)": "前半と後半を入れ替えて強制的に繋げ、環境音やSEをループ可能にします",
            "BGM向け(AI解析)": "AIが自然なループポイントを解析して切り出します（処理に時間がかかります）"
        }
        self.combo_loop = DropdownWithTooltips(
            b, options=["無し", "SE向け(クロスフェード)", "BGM向け(AI解析)"], tooltips=loop_tooltips,
            initial_value=self.settings.get("loop_mode", "無し"), width=260
        )
        self.combo_loop.grid(row=r, column=1, sticky="w", padx=T.S12, pady=rowpad)
        r += 1

        # --- 出力フォーマット ---
        self.lbl_format = T.label(b, "出力フォーマット")
        self.lbl_format.grid(row=r, column=0, sticky="w", pady=rowpad)

        format_frame = ctk.CTkFrame(b, fg_color="transparent")
        format_frame.grid(row=r, column=1, sticky="w", padx=T.S12, pady=rowpad)

        self.combo_format = DropdownWithTooltips(
            format_frame, options=["wav", "mp3", "flac"],
            initial_value=self.settings.get("output_format", "wav"),
            command=self._on_format_change, width=T.W_INPUT_SM
        )
        self.combo_format.pack(side="left")

        # MP3ビットレート選択（出力フォーマットがMP3の時のみ表示される）
        self.combo_bitrate = DropdownWithTooltips(
            format_frame, options=["128", "192", "256", "320"],
            initial_value=self.settings.get("mp3_bitrate", "192"), width=150
        )

        self.lbl_format_hint = T.hint(b, "mp3 選択時のみビットレートが出ます")
        self.lbl_format_hint.grid(row=r, column=2, sticky="w", pady=rowpad)

        # 初期表示時のフォーマット変更反映
        self._on_format_change(self.combo_format.get())
        r += 1

        # --- フェードイン・フェードアウト ---
        self.lbl_fade = T.label(b, "フェード (ms)")
        self.lbl_fade.grid(row=r, column=0, sticky="w")
        self.entry_fade = T.entry(b, width=T.W_INPUT_SM)
        self.entry_fade.insert(0, str(self.settings.get("fade_duration_ms", 50)))
        self.entry_fade.grid(row=r, column=1, sticky="w", padx=T.S12)
        self.lbl_fade_hint = T.hint(b, "0で無効")
        self.lbl_fade_hint.grid(row=r, column=2, sticky="w")

        # ══════════════════════════════════════
        # カード: 実行
        # (見出しの右に状態、その下にプログレスバー・ボタン・ログ)
        # ══════════════════════════════════════
        card_run = T.Card(p)
        card_run.grid(row=card_row, column=0, sticky="nsew")
        p.grid_rowconfigure(card_row, weight=1)
        b = card_run.body
        b.grid_columnconfigure(0, weight=1)
        r = 0

        head = ctk.CTkFrame(b, fg_color="transparent")
        head.grid(row=r, column=0, sticky="ew", pady=(0, T.S8))
        ctk.CTkLabel(head, text="実行", font=T.FONT_CARD,
                     text_color=T.TEXT_MUTED, anchor="w").pack(side="left")
        # プログレスバーが「どこまで来たか」、この行が「いま何をしているか」を担う
        self.lbl_status = ctk.CTkLabel(head, text="待機中", font=T.FONT_HINT,
                                       text_color=T.TEXT_DISABLED, anchor="e")
        self.lbl_status.pack(side="right")
        r += 1

        # --- プログレスバー ---
        self.progressbar = T.progressbar(b)
        self.progressbar.grid(row=r, column=0, sticky="ew", pady=(0, T.S12))
        self.progressbar.set(0)
        r += 1

        # --- 実行ボタン・プレビューボタン・波形比較ボタン ---
        btn_frame = ctk.CTkFrame(b, fg_color="transparent")
        btn_frame.grid(row=r, column=0, sticky="w", pady=(0, T.S12))

        # 塗りのアクセントはこの1つだけ。他は無彩色の副ボタンに落とす
        self.btn_run = T.primary_button(btn_frame, "実行", command=self.run_process, width=120)
        self.btn_run.pack(side="left")

        self.btn_play = T.secondary_button(btn_frame, "▶ ループ再生 (最後の一つ)",
                                           command=self.toggle_playback)
        self.btn_play.pack(side="left", padx=(T.S8, 0))
        T.set_button_state(self.btn_play, False)

        self.btn_compare = T.secondary_button(btn_frame, "◧ 波形比較 (最後の一つ)",
                                              command=self.show_comparison)
        self.btn_compare.pack(side="left", padx=(T.S8, 0))
        T.set_button_state(self.btn_compare, False)
        r += 1

        # --- ログ表示 ---
        self.log_box = T.log_box(b, height=112)
        self.log_box.grid(row=r, column=0, sticky="nsew")
        b.grid_rowconfigure(r, weight=1)
        self.log_box.insert("end", "入力元を選択してください。"
                                   "フォルダをこのウィンドウにドラッグ＆ドロップしても指定できます。\n")


# ============================
# GUIイベントハンドラー群
# ============================

    def _on_format_change(self, value):
        """出力フォーマット変更時にMP3ビットレート選択の表示/非表示を切り替える"""
        if value == "mp3":
            self.combo_bitrate.pack(side="left", padx=(T.S8, 0))
        else:
            self.combo_bitrate.pack_forget()

    def toggle_output_state(self):
        """
        「入力と同じフォルダに出力」チェック時の入力欄の有効化/無効化。

        無効時はラベル・入力欄・参照ボタンをまとめて無効色に落とし、
        「いま触れない場所」が一目で分かるようにする。
        """
        enabled = not self.var_same_dir.get()
        T.set_entry_state(self.entry_output, enabled)
        T.set_button_state(self.btn_output, enabled)
        self.lbl_output.configure(text_color=T.TEXT if enabled else T.TEXT_DISABLED)

        # 無効時は入力欄に、どこへ出力されるかを代わりに示す
        if not enabled:
            self.entry_output.configure(state="normal")
            self.entry_output.delete(0, "end")
            self.entry_output.insert(0, "入力と同じフォルダに出力します")
            self.entry_output.configure(state="disabled")
        elif self.entry_output.get() == "入力と同じフォルダに出力します":
            self.entry_output.delete(0, "end")

    def _on_norm_mode_change(self, value):
        """ノーマライズモード(ピーク/LUFS)変更時にスライダーのラベルと範囲を動的に切り替える"""
        self.lbl_norm_desc.configure(text=self.NORM_DESCRIPTIONS.get(value, ""))

        if value == "LUFS":
            self.slider_volume.configure(from_=-24, to=-9, number_of_steps=30)
            self.slider_volume.set(self.target_lufs)
            self.lbl_volume.configure(text="目標LUFS")
            self.lbl_volume_value.configure(text=f"{self.target_lufs:5.1f} LUFS")
        else:
            self.slider_volume.configure(from_=-20, to=0, number_of_steps=40)
            self.slider_volume.set(-3.0)
            self.lbl_volume.configure(text="目標音量")
            self.lbl_volume_value.configure(text=f"{-3.0:5.1f} dB")

    def update_volume_label(self, value):
        """スライダー移動時の数値表示更新"""
        if self.combo_norm_mode.get() == "LUFS":
            self.target_lufs = value
            self.lbl_volume_value.configure(text=f"{value:5.1f} LUFS")
        else:
            self.lbl_volume_value.configure(text=f"{value:5.1f} dB")

    def drop_handler(self, event):
        """ドラッグ＆ドロップでファイル/フォルダが投入された際の処理"""
        paths = self.tk.splitlist(event.data)
        if not paths:
            return
        
        path = paths[0]
        if os.path.isdir(path) or os.path.isfile(path):
            self.entry_input.delete(0, 'end')
            self.entry_input.insert(0, path)
            self.log(f"入力元をドロップで設定しました:\n{path}")
        else:
            self.log(f"エラー: 有効なファイルまたはフォルダをドロップしてください。")


# ============================
# 入出力先の選択ダイアログ処理
# ============================

    def select_input_folder(self):
        """フォルダまたは音声ファイルを選択するダイアログを表示（カスタムダークテーマUI）"""
        if hasattr(self, '_browse_popup') and self._browse_popup and self._browse_popup.winfo_exists():
            self._close_browse_popup()
            return

        # 参照ボタンの直下 4px に、ドロップダウンと同じパネルを出す
        x = self.btn_input.winfo_rootx()
        y = self.btn_input.winfo_rooty() + self.btn_input.winfo_height() + T.S4

        self._browse_popup = pw = tk.Toplevel(self)
        # 中身を組む前に位置を確定させる (後から動かすと画面左上に残る)
        T.prepare_popup(pw, x, y)
        pw.configure(bg=T.SURFACE_FIELD[1 if ctk.get_appearance_mode() == "Dark" else 0])

        frame = T.panel(pw)
        frame.pack(fill="both", expand=True)

        # フォルダ選択用ボタン
        btn_folder = T.panel_item(frame, "▣  フォルダを選択", width=200, height=36,
                                  command=lambda: self._browse_and_close("folder"))
        btn_folder.pack(fill="x")

        T.divider(frame).pack(fill="x")

        # ファイル選択用ボタン
        btn_files = T.panel_item(frame, "♪  ファイルを選択", width=200, height=36,
                                 command=lambda: self._browse_and_close("files"))
        btn_files.pack(fill="x")

        # 中身を組んでから実寸に合わせて配置する
        # (位置だけ指定するとクリックが背後のウィンドウへ抜ける)
        T.place_popup(pw, frame, x, y)

        # 開いている間は参照ボタンの枠をアクセント色にする
        self.btn_input.configure(border_color=T.ACCENT, text_color=T.ACCENT)

        # パネルの外側がクリックされたら閉じる (フォーカスでは判定しない)
        T.grab_popup(pw, self._close_browse_popup)

    def _close_browse_popup(self):
        """選択ポップアップを閉じる"""
        if hasattr(self, '_browse_popup') and self._browse_popup and self._browse_popup.winfo_exists():
            T.release_popup(self._browse_popup)
            self._browse_popup.destroy()
        self._browse_popup = None
        self.btn_input.configure(border_color=T.BORDER_STRONG, text_color=T.TEXT_SUBTLE)

    def _browse_and_close(self, mode):
        """ボタン選択後、ポップアップを閉じてから実際のダイアログを開く"""
        self._close_browse_popup()
        if mode == "folder":
            self._browse_folder()
        else:
            self._browse_files()

    def _browse_folder(self):
        """入力フォルダのシステムダイアログ"""
        folder = filedialog.askdirectory()
        if folder:
            self.entry_input.delete(0, 'end')
            self.entry_input.insert(0, folder)

    def _browse_files(self):
        """入力ファイルのシステムダイアログ"""
        files = filedialog.askopenfilenames(
            title="音声ファイルを選択",
            filetypes=[
                ("音声ファイル", "*.wav *.mp3 *.flac *.ogg *.wma"),
                ("WAV", "*.wav"),
                ("MP3", "*.mp3"),
                ("FLAC", "*.flac"),
                ("すべてのファイル", "*.*"),
            ]
        )
        if files:
            # 1ファイルならそのパス、複数ならセミコロン区切りで入力欄に設定
            self.entry_input.delete(0, 'end')
            if len(files) == 1:
                self.entry_input.insert(0, files[0])
            else:
                self.entry_input.insert(0, ";".join(files))

    def select_output_folder(self):
        """出力フォルダのシステムダイアログ"""
        folder = filedialog.askdirectory()
        if folder:
            self.entry_output.delete(0, 'end')
            self.entry_output.insert(0, folder)


# ============================
# プロセス実行と状態更新
# ============================

    def log(self, message):
        """
        ログテキストボックスにメッセージを追加し、末尾にスクロールさせる。

        1行1ファイルで淡々と流し、警告・エラーの行だけ状態色を付けて拾えるようにする。
        """
        text = str(message)
        mode = 1 if ctk.get_appearance_mode() == "Dark" else 0

        tag = None
        if text.lstrip().startswith("エラー"):
            tag = "error"
            self.log_box.tag_config("error", foreground=T.ERROR[mode])
        elif text.lstrip().startswith("警告"):
            tag = "warning"
            self.log_box.tag_config("warning", foreground=T.WARNING[mode])

        start = self.log_box.index("end-1c")
        self.log_box.insert('end', text + "\n")
        if tag:
            self.log_box.tag_add(tag, start, f"{start} lineend")

        self.log_box.see('end')
        self.update()

    def update_progress(self, value):
        """プログレスバーの進捗(0.0〜1.0)を更新する"""
        self.progressbar.set(value)
        self.update()

    def set_status(self, text, active=False):
        """実行カードの右上に、いま何をしているかを短く出す"""
        if hasattr(self, "lbl_status"):
            self.lbl_status.configure(
                text=text, text_color=T.TEXT if active else T.TEXT_DISABLED)

    def _get_fade_duration(self):
        """フェード入力欄から値を取得。不正な値の場合は0を返す。"""
        try:
            val = int(self.entry_fade.get())
            return max(0, val)
        except ValueError:
            return 0

    def _collect_current_settings(self):
        """現在のGUI上の設定値を辞書として収集する (設定保存用)"""
        self._sync_advanced()   # 詳細設定タブの入力欄を内部変数へ取り込む
        norm_mode = self.combo_norm_mode.get()
        settings = {
            "trim_mode": self.combo_trim.get(),
            "output_format": self.combo_format.get(),
            "mp3_bitrate": self.combo_bitrate.get(),
            "fade_duration_ms": self._get_fade_duration(),
            "include_subfolders": self.var_subfolders.get(),
            "same_dir_output": self.var_same_dir.get(),
            "silence_thresh": self.silence_thresh,
            "min_silence_len": self.min_silence_len,
            "high_pass_freq": self.high_pass_freq,
            "normalize_mode": norm_mode,
            "noise_gate_thresh": self.noise_gate_thresh,
            "loop_mode": self.combo_loop.get(),
            # 音源生成ウィンドウの入力内容
            "gen_prompt": self.gen_prompt,
            "gen_kind": self.gen_kind,
            "gen_bars": self.gen_bars,
            "gen_use_llm": self.gen_use_llm,
            "gen_apply_normalize": self.gen_apply_normalize,
            "gen_match_label": self.gen_match_label,
        }
        if norm_mode == "LUFS":
            settings["target_lufs"] = self.slider_volume.get()
            settings["target_dbfs"] = -3.0
        else:
            settings["target_dbfs"] = self.slider_volume.get()
            settings["target_lufs"] = self.target_lufs
        return settings

    def run_process(self):
        """実行ボタン押下時のメイン処理 (入力バリデーション後、コールバック実行)"""
        self._sync_advanced()   # 詳細設定タブの入力欄を内部変数へ取り込む
        input_path = self.entry_input.get()
        
        # 出力先ディレクトリの決定
        if self.var_same_dir.get():
            if os.path.isfile(input_path):
                output_dir = os.path.dirname(input_path)
            else:
                output_dir = input_path
        else:
            output_dir = self.entry_output.get()
            
        if not input_path or not output_dir:
            self.log("エラー: 入力・出力先を指定してください。")
            return

        # 実行中は主ボタンを無効色に落とし、文言は変えない
        T.set_button_state(self.btn_run, False)
        self.set_status("処理中", active=True)
        
        # 画面入力値の取得
        trim_mode = self.combo_trim.get()
        output_format = self.combo_format.get()
        mp3_bitrate = self.combo_bitrate.get()
        fade_duration_ms = self._get_fade_duration()
        include_subfolders = self.var_subfolders.get()
        silence_thresh = self.silence_thresh
        min_silence_len = self.min_silence_len
        high_pass_freq = self.high_pass_freq
        normalize_mode = self.combo_norm_mode.get()
        noise_gate_thresh = self.noise_gate_thresh

        # ノーマライズモードに応じた目標値の割り当て
        if normalize_mode == "LUFS":
            target_dbfs = -3.0
            target_lufs = self.slider_volume.get()
        else:
            target_dbfs = self.slider_volume.get()
            target_lufs = self.target_lufs
        
        self.log("処理開始...")
        self.progressbar.set(0)
        
        # main.py から渡されたバッチ処理コールバックを実行
        # 途中で例外が出ても実行ボタンが無効のまま取り残されないようにする
        try:
            self.process_callback(
                input_path, output_dir, target_dbfs, trim_mode,
                output_format, mp3_bitrate, fade_duration_ms, include_subfolders,
                silence_thresh, min_silence_len, high_pass_freq,
                normalize_mode, target_lufs, noise_gate_thresh, self.combo_loop.get(),
                self.log, self.update_progress, self.on_process_finish
            )
            self.log("処理完了")
            self.progressbar.set(1)
            self.set_status("完了")
        except Exception as e:
            self.log(f"エラー: 処理中に問題が発生しました - {e}")
            self.set_status("中断")
            raise
        finally:
            T.set_button_state(self.btn_run, True)

    def on_process_finish(self, last_input, last_output, output_dir):
        """バッチ処理完了時のコールバック処理"""
        # テキストエリアの内容をログファイルとして出力先に保存
        if output_dir and os.path.exists(output_dir):
            log_path = os.path.join(output_dir, "log.txt")
            try:
                with open(log_path, "w", encoding="utf-8") as f:
                    f.write(self.log_box.get("1.0", "end"))
                self.log(f"ログを保存しました: log.txt")
            except Exception as e:
                self.log(f"ログ保存エラー: {e}")

        # 波形比較・再生ボタンを有効化し、最後に処理したファイルパスを保持
        if last_input and last_output:
            self.last_input = last_input
            self.last_output = last_output
            T.set_button_state(self.btn_compare, True)
            T.set_button_state(self.btn_play, True)
            self.audio_player.stop()
            self._preview_playing = False
            self._set_play_button_idle()

    def toggle_playback(self):
        """
        プレビュー再生のトグル処理。

        再生中だけアクセントの枠線にする。塗りは主ボタンに残し、序列を崩さない。
        """
        if not hasattr(self, 'last_output') or not self.last_output: return

        # 再生スレッドの状態ではなく、ボタンの状態で判断する。
        # スレッド側は再生終了や失敗で勝手に False になるため、
        # それを見ていると「停止を押したのに再生し直される」ことがある。
        if getattr(self, "_preview_playing", False):
            self.audio_player.stop()
            self._preview_playing = False
            self._set_play_button_idle()
            self.log("プレビュー再生を停止しました。")
        else:
            self.audio_player.play_loop(self.last_output)
            self._preview_playing = True
            self.btn_play.configure(text="■ 停止",
                                    fg_color=T.SURFACE_FIELD,
                                    border_width=T.BORDER_W, border_color=T.ACCENT,
                                    text_color=T.ACCENT, font=T.FONT_CARD)
            self.log(f"プレビュー再生を開始しました: {os.path.basename(self.last_output)}")

    def _set_play_button_idle(self):
        """プレビューボタンを「再生できる」見た目に戻す"""
        self.btn_play.configure(text="▶ ループ再生 (最後の一つ)",
                                fg_color=T.SURFACE_MUTED, border_width=0,
                                text_color=T.TEXT, font=T.FONT_BODY)
            
    def show_comparison(self):
        """波形比較ボタン押下時の処理。比較画像を生成して表示する。"""
        if not hasattr(self, 'last_input') or not self.last_input: return
        
        output_image = os.path.join(os.path.dirname(self.last_output), "comparison.png")
        self.log("波形画像を生成中...")
        self.update()
        
        # core_processorの画像生成関数を呼び出し
        success = generate_comparison_image(self.last_input, self.last_output, output_image)
        if success:
            # 画像生成成功時、新しいトップレベルウィンドウに画像を表示
            top = ctk.CTkToplevel(self)
            top.title("波形比較")
            top.geometry("1050x650")
            
            img = Image.open(output_image)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(1000, 600))
            lbl_img = ctk.CTkLabel(top, text="", image=ctk_img)
            lbl_img.pack(padx=20, pady=20)
            self.log("波形画像を表示しました。")
        else:
            self.log("波形画像の生成に失敗しました。")


# ============================
# 詳細設定タブ
# ============================

    def _switch_tab(self, name):
        """
        タブを切り替える。

        CTkTabview.set() はプログラムから呼んだ場合 command を発火しないため、
        タブの文字色を塗り直す処理を自分で呼ぶ。
        これを忘れると、選択が外れたタブにアクセント上の文字色
        (濃色) が残ったままになり、暗い面に沈んで読めなくなる。
        """
        self.tabview.set(name)
        self._on_tab_changed()

    def _show_advanced_tab(self):
        """「一括処理」タブの詳細設定ボタンから、詳細設定タブへ移動する"""
        self._switch_tab("詳細設定")

    def _on_tab_changed(self):
        """
        タブが切り替わったときの処理。

        音源生成タブを開いたら Ollama の接続状態を取り直す
        (アプリ起動後に Ollama を立ち上げた場合に表示が古いままにならないように)。
        """
        # 選択中タブの文字色を塗り替える (CTk はタブごとに文字色を持てない)
        T.sync_tab_text_colors(self.tabview)
        # 表示されたタブのスクロール枠を実サイズに合わせる
        self.after(0, self._reset_tab_scroll)
        try:
            if self.tabview.get() == "音源生成" and hasattr(self, "_check_llm_status"):
                self._check_llm_status()
        except Exception:
            pass

    def _build_advanced_tab(self, p):
        """
        「詳細設定」タブ: 無音判定やノイズゲートの閾値を設定する。

        以前はモーダルの別ウィンドウで OK ボタンを押して確定していたが、
        タブになったため入力欄をそのまま置き、実行時に _sync_advanced() で取り込む。
        """
        p.grid_columnconfigure(0, weight=1)

        card = T.Card(p, "無音・フィルター")
        card.grid(row=0, column=0, sticky="ew")

        b = card.body
        # 4項目しかないので画面いっぱいには広げず、左寄せで固定する。
        # 空いた右側は埋めない。
        b.grid_columnconfigure(0, weight=0, minsize=T.W_LABEL_ADV)
        b.grid_columnconfigure(1, weight=0, minsize=T.W_INPUT_SM)
        b.grid_columnconfigure(2, weight=1)

        # (ラベル, 属性名, ヒント, ツールチップ) の並び
        rows = [
            ("無音判定の閾値 (dBFS)", "silence_thresh", "例: -40",
             "これより小さい音を「無音」とみなします"),
            ("無音の最小長さ (ms)", "min_silence_len", "例: 100",
             "この長さ以上続いた無音だけをカット対象にします"),
            ("ローカットフィルター (Hz)", "high_pass_freq", "0で無効",
             "指定した周波数より下の低音を削ります"),
            ("ノイズゲート (dBFS)", "noise_gate_thresh", "0で無効",
             "この音量以下の区間を無音に置き換えます (負の数で指定)"),
        ]

        self.adv_entries = {}
        for i, (label_text, attr, hint_text, tip) in enumerate(rows):
            lbl = T.label(b, label_text)
            lbl.grid(row=i, column=0, sticky="w", pady=(0, T.S12))

            entry = T.entry(b, width=T.W_INPUT_SM)
            entry.insert(0, str(getattr(self, attr)))
            entry.grid(row=i, column=1, sticky="w", padx=T.S12, pady=(0, T.S12))

            T.hint(b, hint_text).grid(row=i, column=2, sticky="w", pady=(0, T.S12))

            ToolTip(lbl, tip)
            ToolTip(entry, tip)
            self.adv_entries[attr] = entry

        T.divider(b).grid(row=len(rows), column=0, columnspan=3,
                          sticky="ew", pady=(T.S4, T.S12))

        T.note(b, "※ 入力した値は「一括処理」の実行時に反映されます。"
                  "空欄や不正な値は既定値に戻します。"
               ).grid(row=len(rows) + 1, column=0, columnspan=3, sticky="w")

    def _sync_advanced(self):
        """
        詳細設定タブの入力欄を内部変数へ取り込む。
        不正な値は既定値に戻し、入力欄の表示も直して食い違いを残さない。
        """
        if not hasattr(self, "adv_entries"):
            return

        # (属性名, 既定値, 値を整える関数)
        rules = [
            ("silence_thresh", -40, lambda v: v),
            ("min_silence_len", 100, lambda v: max(1, v)),
            ("high_pass_freq", 0, lambda v: max(0, v)),
            ("noise_gate_thresh", 0, lambda v: min(0, v)),   # 0以下の負数に制限
        ]
        for attr, default, clamp in rules:
            entry = self.adv_entries.get(attr)
            if entry is None:
                continue
            try:
                value = clamp(int(entry.get()))
            except (ValueError, TypeError):
                value = default
            setattr(self, attr, value)
            if entry.get() != str(value):
                entry.delete(0, "end")
                entry.insert(0, str(value))


# ============================
# 音源生成タブ
# ============================

    # 参照音源にどこまで合わせるかの選択肢 (表示名 -> 内部値)
    MATCH_LEVELS = {
        "コード進行まで合わせる": "full",
        "キーまで合わせる": "key",
        "BPMだけ合わせる": "tempo",
    }

    def _build_generator_tab(self, p):
        """
        「音源生成」タブ: ローカルLLM(または内蔵プリセット)でオリジナル音源を作る。
        """
        p.grid_columnconfigure(0, weight=1)

        if self.generate_callback is None:
            T.note(p, "音源生成機能が利用できません。").grid(
                row=0, column=0, sticky="w", padx=T.S16, pady=T.S16)
            return

        card_row = 0

        # ══════════════════════════════════════
        # カード: つくるもの
        # ══════════════════════════════════════
        card_make = T.Card(p, "つくるもの")
        card_make.grid(row=card_row, column=0, sticky="ew", pady=(0, T.S12))
        card_row += 1
        b = card_make.body
        T.form_grid(b)
        r = 0
        rowpad = (0, T.S12)

        # --- 種別 ---
        T.label(b, "種別").grid(row=r, column=0, sticky="w", pady=rowpad)
        combo_kind = DropdownWithTooltips(
            b, options=["BGM(ループ)", "効果音"],
            tooltips={"BGM(ループ)": "指定した小節数で、継ぎ目なく無限ループするBGMを生成します",
                      "効果音": "通知音や衝撃音などのワンショット素材を生成します (ループしません)"},
            initial_value=self.gen_kind, width=260)
        combo_kind.grid(row=r, column=1, sticky="w", padx=T.S12, pady=rowpad)
        r += 1

        # --- どんな音源か (プロンプト) ---
        T.label(b, "どんな音源か").grid(row=r, column=0, sticky="nw", pady=(T.S8, T.S12))
        txt_prompt = T.textbox(b, height=74)
        txt_prompt.insert("1.0", self.gen_prompt)
        txt_prompt.grid(row=r, column=1, columnspan=2, sticky="ew",
                        padx=T.S12, pady=rowpad)
        r += 1

        # --- 小節数 ---
        T.label(b, "小節数").grid(row=r, column=0, sticky="w", pady=rowpad)
        entry_bars = T.entry(b, width=T.W_INPUT_SM)
        entry_bars.insert(0, str(self.gen_bars))
        entry_bars.grid(row=r, column=1, sticky="w", padx=T.S12, pady=rowpad)
        T.hint(b, "2 / 4 / 8 / 16 推奨").grid(row=r, column=2, sticky="w", pady=rowpad)
        r += 1

        # --- シード ---
        T.label(b, "シード").grid(row=r, column=0, sticky="w")
        entry_seed = T.entry(b, width=T.W_INPUT_SM, placeholder_text="空欄で自動")
        entry_seed.grid(row=r, column=1, sticky="w", padx=T.S12)
        ToolTip(entry_seed, "同じ値を入れると、何度生成しても完全に同じ曲になります。\n"
                            "気に入った曲を再現したいときに控えておいてください。")

        # ══════════════════════════════════════
        # カード: 既存曲に合わせる（任意）
        # ══════════════════════════════════════
        card_ref = T.Card(p, "既存曲に合わせる（任意）")
        card_ref.grid(row=card_row, column=0, sticky="ew", pady=(0, T.S12))
        card_row += 1
        b = card_ref.body
        T.form_grid(b)
        r = 0

        # --- 参照音源 ---
        T.label(b, "参照音源").grid(row=r, column=0, sticky="w", pady=rowpad)
        entry_ref = T.entry(b, placeholder_text="指定なし")
        entry_ref.grid(row=r, column=1, sticky="ew", padx=T.S12, pady=rowpad)
        r += 1

        # --- 合わせる範囲 (参照音源を指定するまで無効) ---
        lbl_match = T.label(b, "合わせる範囲")
        lbl_match.grid(row=r, column=0, sticky="w")
        combo_match = DropdownWithTooltips(
            b, options=list(self.MATCH_LEVELS.keys()),
            tooltips={
                "コード進行まで合わせる": "BPM・キー・コード進行をすべて参照音源に揃えます (もっとも馴染みます)",
                "キーまで合わせる": "BPMとキーを揃え、コード進行は自由に作ります",
                "BPMだけ合わせる": "テンポだけ揃えます。コード推定を外していると感じたときはこれが安全です",
            },
            initial_value=self.gen_match_label, width=260)
        combo_match.grid(row=r, column=1, sticky="w", padx=T.S12)
        lbl_match_hint = T.hint(b, "参照音源を指定すると有効になります")
        lbl_match_hint.grid(row=r, column=2, sticky="w")

        def _sync_match_state(_event=None):
            """参照音源が入っているときだけ「合わせる範囲」を触れるようにする"""
            on = bool(entry_ref.get().strip())
            combo_match.set_enabled(on)
            lbl_match.configure(text_color=T.TEXT if on else T.TEXT_DISABLED)
            lbl_match_hint.configure(text="" if on else "参照音源を指定すると有効になります")

        def _browse_ref():
            path = filedialog.askopenfilename(
                title="参照音源を選択",
                filetypes=[("音声ファイル", "*.wav *.mp3 *.flac *.ogg *.m4a *.aac"), ("すべて", "*.*")])
            if path:
                entry_ref.delete(0, "end")
                entry_ref.insert(0, path)
                _sync_match_state()

        T.outline_button(b, "▣ 参照", command=_browse_ref, width=88).grid(
            row=0, column=2, sticky="w", pady=rowpad)
        entry_ref.bind("<KeyRelease>", _sync_match_state)
        _sync_match_state()

        # ══════════════════════════════════════
        # カード: 生成エンジン
        # ══════════════════════════════════════
        card_engine = T.Card(p, "生成エンジン")
        card_engine.grid(row=card_row, column=0, sticky="ew", pady=(0, T.S12))
        card_row += 1
        b = card_engine.body
        b.grid_columnconfigure(0, weight=1)
        r = 0

        # --- ローカルLLM (Ollama) ---
        llm_row = ctk.CTkFrame(b, fg_color="transparent")
        llm_row.grid(row=r, column=0, sticky="ew", pady=(0, T.S8))
        var_llm = ctk.BooleanVar(value=self.gen_use_llm)
        T.checkbox(llm_row, "ローカルLLM(Ollama)を使う", variable=var_llm).pack(side="left")
        btn_recheck = T.outline_button(llm_row, "↻ 接続を再確認",
                                       width=124, height=T.H_SMALL)
        btn_recheck.pack(side="left", padx=(T.S16, 0))
        r += 1

        # --- 接続ランプ + 状態文言 ---
        # 未検出は失敗ではないので、成功時だけ緑にしてエラー色は使わない
        status_row = ctk.CTkFrame(b, fg_color="transparent")
        status_row.grid(row=r, column=0, sticky="w", pady=(0, T.S8))
        lamp_llm = T.lamp(status_row)
        lamp_llm.pack(side="left")
        lbl_llm_status = ctk.CTkLabel(status_row, text="接続を確認中...",
                                      font=T.FONT_HINT, text_color=T.TEXT_MUTED,
                                      anchor="w")
        lbl_llm_status.pack(side="left", padx=(T.S8, 0))
        r += 1

        T.note(b, "※ Ollama が無くても内蔵プリセットで生成できます (音の傾向は控えめになります)"
               ).grid(row=r, column=0, sticky="w", pady=(0, T.S12))
        r += 1

        T.divider(b).grid(row=r, column=0, sticky="ew", pady=(0, T.S12))
        r += 1

        # --- 生成後の後処理 ---
        var_norm = ctk.BooleanVar(value=self.gen_apply_normalize)
        T.checkbox(b, "生成後にメイン画面のノーマライズ設定を適用する",
                   variable=var_norm).grid(row=r, column=0, sticky="w", pady=(0, T.S4))
        r += 1

        T.note(b, "※ ループを壊すため、無音カット・フェード・ループ化処理は自動で無効になります"
               ).grid(row=r, column=0, sticky="w", padx=(26, 0))

        # ══════════════════════════════════════
        # カード: 生成
        # ══════════════════════════════════════
        card_gen = T.Card(p)
        card_gen.grid(row=card_row, column=0, sticky="nsew")
        p.grid_rowconfigure(card_row, weight=1)
        b = card_gen.body
        b.grid_columnconfigure(0, weight=1)
        r = 0

        head = ctk.CTkFrame(b, fg_color="transparent")
        head.grid(row=r, column=0, sticky="ew", pady=(0, T.S8))
        ctk.CTkLabel(head, text="生成", font=T.FONT_CARD,
                     text_color=T.TEXT_MUTED, anchor="w").pack(side="left")
        lbl_gen_status = ctk.CTkLabel(head, text="待機中", font=T.FONT_HINT,
                                      text_color=T.TEXT_DISABLED, anchor="e")
        lbl_gen_status.pack(side="right")
        r += 1

        # --- 進捗 ---
        prog = T.progressbar(b)
        prog.set(0)
        prog.grid(row=r, column=0, sticky="ew", pady=(0, T.S12))
        r += 1

        # --- 実行ボタン ---
        btn_gen = T.primary_button(b, "生成する", width=160)
        btn_gen.grid(row=r, column=0, sticky="w", pady=(0, T.S12))
        r += 1

        # --- ログ ---
        log_box = T.log_box(b, height=96)
        log_box.grid(row=r, column=0, sticky="nsew")
        b.grid_rowconfigure(r, weight=1)

        # ----------------------------------------------------------
        # ウィンドウ内のヘルパー
        # ----------------------------------------------------------
        def _glog(msg):
            """生成ウィンドウのログ欄へ追記する (別スレッドから呼ばれるのでUIスレッドに委譲)"""
            def _append():
                if log_box.winfo_exists():
                    log_box.insert("end", str(msg) + "\n")
                    log_box.see("end")
            self.after(0, _append)

        def _gprogress(v):
            self.after(0, lambda: prog.set(v) if prog.winfo_exists() else None)

        def _check_llm():
            """Ollama の接続状態を別スレッドで確認して表示を更新する"""
            def _task():
                try:
                    from llm_client import check_ollama
                    ok, msg, _models = check_ollama()
                except Exception as e:
                    ok, msg = False, f"確認に失敗: {e}"

                def _apply():
                    if lbl_llm_status.winfo_exists():
                        # 未検出は失敗ではないため、成功時だけ緑を灯す
                        lbl_llm_status.configure(
                            text=msg, text_color=T.SUCCESS if ok else T.TEXT_MUTED)
                        lamp_llm.configure(fg_color=T.SUCCESS if ok else T.LAMP_OFF)
                self.after(0, _apply)
            threading.Thread(target=_task, daemon=True).start()

        def _on_finish(path, meta):
            def _apply():
                if not btn_gen.winfo_exists():
                    return
                T.set_button_state(btn_gen, True)
                btn_gen.configure(text="生成する")
                lbl_gen_status.configure(text="完了" if path else "待機中",
                                         text_color=T.TEXT_DISABLED)
                prog.set(1 if path else 0)
                if path:
                    # 生成物をメイン画面のプレビュー対象にする
                    self.last_output = path
                    T.set_button_state(self.btn_play, True)
                    self.audio_player.stop()
                    self._preview_playing = False
                    self._set_play_button_idle()
                    self.log(f"音源生成: {os.path.basename(path)}")
            self.after(0, _apply)

        def _run_generate():
            """入力値を検証してから、別スレッドで生成処理を走らせる"""
            output_dir = self._resolve_output_dir()
            if not output_dir:
                _glog("出力フォルダを指定してください (メイン画面の設定を使用します)。")
                return

            try:
                bars = max(1, min(64, int(entry_bars.get())))
            except ValueError:
                bars = 8
            try:
                seed = int(entry_seed.get()) if entry_seed.get().strip() else None
            except ValueError:
                seed = None

            prompt = txt_prompt.get("1.0", "end").strip()
            kind = combo_kind.get()
            ref_path = entry_ref.get().strip()
            match_level = self.MATCH_LEVELS.get(combo_match.get(), "full")

            # 次回のために入力内容を保持する
            self.gen_prompt = prompt
            self.gen_kind = kind
            self.gen_bars = bars
            self.gen_use_llm = var_llm.get()
            self.gen_apply_normalize = var_norm.get()
            self.gen_match_label = combo_match.get()

            # 生成中も無効色にティールの系統を残し、壊れていないことを伝える
            T.set_button_state(btn_gen, False)
            btn_gen.configure(text="生成中...")
            lbl_gen_status.configure(text="設計中", text_color=T.TEXT)
            prog.set(0)
            log_box.delete("1.0", "end")

            norm_params = self._collect_normalize_params()

            def _task():
                self.generate_callback(
                    prompt=prompt, output_dir=output_dir, kind=kind, bars=bars, seed=seed,
                    ref_path=ref_path, match_level=match_level,
                    use_llm=var_llm.get(), apply_normalize=var_norm.get(),
                    norm_params=norm_params,
                    log_callback=_glog, progress_callback=_gprogress,
                    finish_callback=_on_finish)

            threading.Thread(target=_task, daemon=True).start()

        btn_gen.configure(command=_run_generate)
        btn_recheck.configure(command=_check_llm)
        self.btn_generate = btn_gen
        # タブを開いたときに接続状態を取り直せるよう、外から呼べるようにしておく
        self._check_llm_status = _check_llm
        _check_llm()

    def _max_tab_req_size(self):
        """
        すべてのタブの中身が収まるウィンドウ要求サイズを (幅, 高さ) で返す。

        中身はスクロール枠の中にあるため、そのままではウィンドウの要求サイズに
        中身の大きさが現れない。そこでタブごとに、
        スクロール枠を中身の実寸まで広げた状態でウィンドウを測る。
        外枠・タブバー・スクロールバーの分は自然に含まれるので、
        足し算で見積もらない (幅を二重に数えてしまうため)。

        CTkTabview は表示中のタブしか grid しないので、一度ずつ表示して測る。
        このとき CTkTabview.set() は使わない。
        set() は「選択中以外を grid_forget する」処理を after(100) で予約するため、
        続けて呼ぶと古い予約があとから届き、最後に選んだタブまで消えて
        初回表示が空になる。タブ枠を直接 grid して測る。
        """
        tv = self.tabview
        current = tv.get()
        info = tv.tab(current).grid_info()
        opts = {k: info[k] for k in ("row", "column", "sticky", "padx", "pady") if k in info}
        if not opts:
            opts = {"row": 3, "column": 0, "sticky": "nsew"}

        w = h = 0
        for name, body in self._tab_bodies.items():
            frame = tv.tab(name)
            frame.grid(**opts)
            self.update_idletasks()

            canvas = getattr(body, "_parent_canvas", None)
            if canvas is None:
                w = max(w, self.winfo_reqwidth())
                h = max(h, self.winfo_reqheight())
            else:
                # 測るあいだだけ広げ、必ず元の値に戻す
                keep = (canvas.cget("width"), canvas.cget("height"))
                canvas.configure(width=body.winfo_reqwidth(),
                                 height=body.winfo_reqheight())
                self.update_idletasks()
                w = max(w, self.winfo_reqwidth())
                h = max(h, self.winfo_reqheight())
                canvas.configure(width=keep[0], height=keep[1])

            frame.grid_forget()

        # 表示中のタブを戻す
        tv.tab(current).grid(**opts)
        self.update_idletasks()
        self._reset_tab_scroll()
        return w, h

    def _reset_tab_scroll(self):
        """
        各タブのスクロール枠を実サイズに合わせ直し、先頭へ戻す。

        CTkScrollableFrame は中身の横幅をキャンバスの <Configure> で追従させている。
        起動時のサイズ計測でキャンバスを一時的に伸縮させると、この追従が
        取り残されて中身が極端に細いまま残り、初回表示で何も見えなくなる。
        イベント任せにせず、ここで実寸を直接入れ直す。
        """
        self.update_idletasks()
        for body in getattr(self, "_tab_bodies", {}).values():
            canvas = getattr(body, "_parent_canvas", None)
            item = getattr(body, "_create_window_id", None)
            if canvas is None:
                continue
            try:
                width = canvas.winfo_width()
                # 非表示のタブは幅を測れないので触らない (切り替え時に追従する)
                if item is not None and width > 1:
                    canvas.itemconfigure(item, width=width)
                canvas.configure(scrollregion=canvas.bbox("all"))
                canvas.yview_moveto(0)
            except Exception:
                pass

    def _fit_window(self, win, min_width=0, min_height=0, margin=24, center_on="parent",
                    req_size=None, max_height=None):
        """
        中身に合わせてウィンドウの大きさを決める。

        geometry() に固定値を書くと、拡大率125%/150%の環境やフォントの違いで
        右端や下端が見切れる。要求サイズから計算すればどの環境でも収まる。

        req_size を渡すと、その値を要求サイズとして使う
        (タブ切り替え式の画面で、最も大きいタブに合わせたいとき用)。
        max_height で頭打ちにできる。溢れたぶんはスクロールで見る想定。

        center_on="parent" のときはメインウィンドウの中央に配置し、
        None のときは位置を変えずに大きさだけ決める(メインウィンドウ自身に使う)。
        """
        win.update_idletasks()
        req_w, req_h = req_size if req_size else (win.winfo_reqwidth(), win.winfo_reqheight())
        w = max(min_width, req_w + margin)
        h = max(min_height, req_h + margin)

        # 画面からはみ出さないように上限をかける
        w = min(w, win.winfo_screenwidth() - 40)
        h = min(h, win.winfo_screenheight() - 80)
        if max_height:
            h = min(h, max_height)

        if center_on == "parent" and win is not self:
            try:
                x = self.winfo_rootx() + (self.winfo_width() - w) // 2
                y = self.winfo_rooty() + (self.winfo_height() - h) // 2
                x = max(0, min(x, win.winfo_screenwidth() - w))
                y = max(0, min(y, win.winfo_screenheight() - h))
                win.geometry(f"{w}x{h}+{x}+{y}")
            except Exception:
                win.geometry(f"{w}x{h}")
        else:
            win.geometry(f"{w}x{h}")

        # スクロールできるので、最小高さは初期高さより小さくてよい
        win.minsize(w, min(h, min_height) if min_height else h)

    def _resolve_output_dir(self):
        """メイン画面の設定から出力先フォルダを決定する"""
        if self.var_same_dir.get():
            input_path = self.entry_input.get()
            if os.path.isfile(input_path):
                return os.path.dirname(input_path)
            return input_path
        return self.entry_output.get()

    def _collect_normalize_params(self):
        """生成した音源に適用するノーマライズ設定を集める"""
        norm_mode = self.combo_norm_mode.get()
        params = {
            "output_format": self.combo_format.get(),
            "mp3_bitrate": self.combo_bitrate.get(),
            "normalize_mode": norm_mode,
        }
        if norm_mode == "LUFS":
            params["target_lufs"] = self.slider_volume.get()
            params["target_dbfs"] = -3.0
        else:
            params["target_dbfs"] = self.slider_volume.get()
            params["target_lufs"] = self.target_lufs
        return params


# ============================
# 終了処理
# ============================

    def _on_close(self):
        """アプリケーション終了時に現在の設定をJSONファイルに保存する処理"""
        if hasattr(self, 'audio_player'):
            self.audio_player.stop()
            
        settings = self._collect_current_settings()
        save_settings(settings)
        self.destroy()
