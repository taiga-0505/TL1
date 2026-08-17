import json
import os
import sys

# デフォルト設定
DEFAULT_SETTINGS = {
    "target_dbfs": -3.0,
    "trim_mode": "前後カット",
    "output_format": "wav",
    "mp3_bitrate": "192",
    "fade_duration_ms": 50,
    "include_subfolders": False,
    "same_dir_output": False,
    "silence_thresh": -40,
    "min_silence_len": 100,
    "high_pass_freq": 0,
    "normalize_mode": "ピーク",
    "target_lufs": -14.0,
    "noise_gate_thresh": 0,
    "loop_mode": "無し",
    # --- 音源生成 (ループBGM / 効果音) ---
    "gen_prompt": "深夜の配信待機画面、静かでやさしいアンビエント",
    "gen_kind": "BGM(ループ)",
    "gen_bars": 8,
    "gen_use_llm": True,
    "gen_apply_normalize": True,
    "gen_match_label": "コード進行まで合わせる",
}

def _app_dir():
    """実行ファイル(または本スクリプト)が置かれているディレクトリを返す。"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def _is_writable(dir_path):
    """そのディレクトリに書き込めるかを実際に試して確かめる。"""
    try:
        probe = os.path.join(dir_path, ".write_test.tmp")
        with open(probe, "w") as f:
            f.write("")
        os.remove(probe)
        return True
    except Exception:
        return False

def _fallback_dir():
    """アプリ隣に書けないときの保存先 (%APPDATA%\\波均し)。"""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "波均し")
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        return _app_dir()
    return path

def _get_settings_path():
    """
    設定ファイルの保存先パスを返す。

    実行ファイルの隣に書ける場合はそこに置く (USBメモリ等でのポータブル運用を維持)。
    書けない場合 (Program Files 配下にインストールされた等) は %APPDATA%\\波均し\\ に退避する。
    インストーラー経由で導入すると書き込み不可の場所に入ることがあるため、この分岐が必要。
    """
    app_dir = _app_dir()
    if _is_writable(app_dir):
        return os.path.join(app_dir, "settings.json")
    return os.path.join(_fallback_dir(), "settings.json")

def load_settings():
    """設定ファイルを読み込む。存在しなければデフォルト設定を返す。"""
    path = _get_settings_path()
    # 保存先が %APPDATA% に切り替わっていて、まだ設定が無い場合は
    # アプリ隣に同梱された初期設定を読み込む
    if not os.path.exists(path):
        bundled = os.path.join(_app_dir(), "settings.json")
        if os.path.exists(bundled):
            path = bundled
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            # デフォルト値をベースに、保存済みの値で上書き
            settings = DEFAULT_SETTINGS.copy()
            settings.update(saved)
            return settings
        except Exception:
            return DEFAULT_SETTINGS.copy()
    return DEFAULT_SETTINGS.copy()

def save_settings(settings: dict):
    """設定をJSONファイルに保存する。"""
    path = _get_settings_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"設定保存エラー: {e}")
