# ========================================================
# 波均し (ローカルLLM連携モジュール)
# ファイルの役割: Ollama と通信して音源の設計図を作らせる。LLMが無い環境ではプリセット生成に自動で切り替える
# ========================================================
#
# 【配布に関する設計方針】
# 本体exe に LLM を同梱すると数GB になるため、Ollama は「あれば使う」外部依存として扱う。
# Ollama が未インストール・未起動・モデル未取得のいずれでも、キーワードベースの
# プリセット生成に自動でフォールバックし、機能そのものは必ず動作する。
# ========================================================
import hashlib
import json
import os
import urllib.error
import urllib.request

from loop_generator import coerce_loop_plan, coerce_sfx_plan

# 接続先とモデル (環境変数で上書き可能)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("NAMINARASHI_MODEL", "qwen2.5:7b-instruct")

# Ollama の入手先 (GUI の案内に使用)
OLLAMA_DOWNLOAD_URL = "https://ollama.com/download"


# ============================
# LLM へ渡すシステムプロンプト
# ============================
LOOP_SYSTEM = """あなたはループBGMの音楽ディレクターです。指定された雰囲気に合う設計図をJSONで出力します。

制約:
- bars は 2,4,8,16 のいずれか。chords の数は bars を割り切る数(1,2,4,8)にすること。
- ループ再生されるので、進行の最後から最初へ戻ったときに自然に繋がる進行にすること。
- parts は 2〜5 個。role は pad/bass/pluck/lead/noise/kick から選ぶ。
- octave は pad=3-5, bass=1-2, pluck=4-6, lead=4-5, noise=5, kick=1 が目安。
- density は 0.0-1.0。静かな曲ほど小さく。
- 落ち着いた曲は reverb 0.3-0.5 / reverb_decay 2-4、tight な曲は reverb 0.1-0.25。
- 説明文は書かず、JSONのみ出力すること。"""

SFX_SYSTEM = """あなたは効果音デザイナーです。指定されたイメージのワンショット効果音を、
加算合成レイヤーの設計図としてJSONで出力します。

制約:
- duration は 0.05-3.0 秒。
- layers は 1〜4 個。osc は sine/saw/square/triangle/noise。
- f0 -> f1 でピッチスイープする(上昇なら f1>f0)。noise レイヤーは hp/lp で音色を決める。
- attack は 0.001-0.05、decay は音の長さに合わせる。
- 説明文は書かず、JSONのみ出力すること。"""


# ============================
# 構造化出力用の JSON スキーマ
# ============================
# Ollama の structured outputs に渡すことで、パース失敗という失敗モードを潰す
LOOP_PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "bpm": {"type": "number"},
        "bars": {"type": "integer"},
        "beats_per_bar": {"type": "integer"},
        "key": {"type": "string"},
        "scale": {"type": "string"},
        "chords": {"type": "array", "items": {"type": "string"}},
        "parts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "role": {"type": "string",
                             "enum": ["pad", "bass", "pluck", "lead", "noise", "kick"]},
                    "octave": {"type": "integer"},
                    "density": {"type": "number"},
                    "gain": {"type": "number"},
                    "pan": {"type": "number"},
                    "motif": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["role", "octave", "density", "gain"],
            },
        },
        "reverb": {"type": "number"},
        "reverb_decay": {"type": "number"},
        "delay_beats": {"type": "number"},
        "delay_feedback": {"type": "number"},
        "swing": {"type": "number"},
    },
    "required": ["title", "bpm", "bars", "key", "scale", "chords", "parts"],
}

SFX_PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "duration": {"type": "number"},
        "reverb": {"type": "number"},
        "reverb_decay": {"type": "number"},
        "layers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "osc": {"type": "string",
                            "enum": ["sine", "saw", "square", "triangle", "noise"]},
                    "f0": {"type": "number"}, "f1": {"type": "number"},
                    "amp": {"type": "number"}, "attack": {"type": "number"},
                    "decay": {"type": "number"},
                    "hp": {"type": "number"}, "lp": {"type": "number"},
                },
                "required": ["osc", "f0", "f1", "amp", "attack", "decay"],
            },
        },
    },
    "required": ["name", "duration", "layers"],
}


class LLMUnavailable(RuntimeError):
    """Ollama に到達できない、または応答が不正だったことを表す例外"""
    pass


# ============================
# Ollama との通信
# ============================
def _request(path, payload=None, timeout=10.0, method="POST"):
    """Ollama の REST API を叩く。外部ライブラリを使わず標準ライブラリのみで実装"""
    url = f"{OLLAMA_URL}{path}"
    if payload is None:
        req = urllib.request.Request(url, method=method)
    else:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
        raise LLMUnavailable(str(e)) from e


def check_ollama(timeout=3.0):
    """
    Ollama の利用可否を調べる。GUI の接続ステータス表示に使う。
    戻り値: (利用可能か, 表示用メッセージ, 利用可能なモデル名のリスト)
    """
    try:
        res = _request("/api/tags", None, timeout=timeout, method="GET")
    except LLMUnavailable:
        return False, "Ollama 未検出 (プリセット生成で動作します)", []

    models = [m.get("name", "") for m in (res.get("models") or [])]
    if not models:
        return False, "Ollama は起動中ですがモデルが未取得です", []

    if DEFAULT_MODEL in models:
        return True, f"Ollama 接続OK ({DEFAULT_MODEL})", models
    # 既定モデルが無い場合は先頭のモデルで代用する
    return True, f"Ollama 接続OK (既定モデル未取得のため {models[0]} を使用)", models


def _resolve_model(model):
    """指定モデルが無ければ、取得済みモデルのいずれかにフォールバックする"""
    ok, _msg, models = check_ollama()
    if not ok:
        raise LLMUnavailable("Ollama に接続できません")
    return model if model in models else models[0]


def ask_ollama(system, user, schema, model=DEFAULT_MODEL, timeout=120.0, temperature=0.8):
    """LLM に JSON スキーマ準拠の応答をさせ、辞書として返す"""
    res = _request("/api/chat", {
        "model": _resolve_model(model),
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "format": schema,
        "stream": False,
        "options": {"temperature": temperature},
    }, timeout=timeout)

    content = (res.get("message") or {}).get("content", "")
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise LLMUnavailable(f"モデルの応答が不正なJSONでした: {e}") from e


def seed_from(text, explicit=None):
    """seed 未指定時に、プロンプト文字列から決定論的に seed を作る"""
    if explicit is not None:
        return int(explicit)
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)


# ============================
# フォールバック (LLM無しのプリセット生成)
# ============================
_MOODS = {
    "calm": dict(bpm=76, scale="minor", chords=["Am", "F", "C", "G"], reverb=0.45, decay=3.2,
                 parts=[("pad", 4, 0.18, 0.9, 0.0), ("bass", 2, 0.22, 0.7, 0.0),
                        ("pluck", 5, 0.35, 0.4, 0.25)]),
    "bright": dict(bpm=104, scale="major", chords=["C", "G", "Am", "F"], reverb=0.28, decay=1.8,
                   parts=[("pad", 4, 0.3, 0.6, -0.2), ("bass", 2, 0.55, 0.85, 0.0),
                          ("pluck", 5, 0.7, 0.5, 0.3), ("noise", 5, 0.5, 0.25, -0.35)]),
    "dark": dict(bpm=88, scale="phrygian", chords=["Dm", "Bb", "Gm", "A"], reverb=0.5, decay=3.8,
                 parts=[("pad", 3, 0.15, 1.0, 0.0), ("bass", 1, 0.3, 0.9, 0.0),
                        ("lead", 4, 0.25, 0.35, 0.2)]),
    "lofi": dict(bpm=82, scale="dorian", chords=["Fm7", "Bb7", "Ebmaj7", "Cm7"],
                 reverb=0.35, decay=2.2,
                 parts=[("pad", 4, 0.25, 0.7, -0.15), ("bass", 2, 0.5, 0.9, 0.0),
                        ("pluck", 5, 0.5, 0.4, 0.3), ("noise", 5, 0.45, 0.2, 0.0),
                        ("kick", 1, 0.5, 0.8, 0.0)]),
}

_KEYWORDS = {
    "calm": ["静か", "落ち着", "穏やか", "眠", "癒", "アンビエント", "calm", "quiet", "ambient", "sleep"],
    "bright": ["明る", "楽し", "元気", "かわい", "ポップ", "bright", "happy", "pop", "cute"],
    "dark": ["暗", "不穏", "緊張", "怖", "シリアス", "dark", "tense", "horror", "serious"],
    "lofi": ["lofi", "ローファイ", "チル", "chill", "jazz", "ジャズ", "作業", "study"],
}


def fallback_loop_plan(prompt, bars, seed):
    """プロンプト中のキーワードから雰囲気を判定し、プリセットの設計図を返す"""
    p = (prompt or "").lower()
    mood, best = "calm", 0
    for m, kws in _KEYWORDS.items():
        hit = sum(1 for k in kws if k.lower() in p)
        if hit > best:
            mood, best = m, hit

    cfg = _MOODS[mood]
    return coerce_loop_plan({
        "title": f"{mood}-loop", "bpm": cfg["bpm"], "bars": bars, "beats_per_bar": 4,
        "key": cfg["chords"][0][0], "scale": cfg["scale"], "chords": cfg["chords"],
        "parts": [{"role": r, "octave": o, "density": d, "gain": g, "pan": pan}
                  for (r, o, d, g, pan) in cfg["parts"]],
        "reverb": cfg["reverb"], "reverb_decay": cfg["decay"],
        "delay_beats": 0.75 if mood in ("calm", "lofi") else 0.0,
        "delay_feedback": 0.32,
        "swing": 0.12 if mood == "lofi" else 0.0,
    }, seed)


def fallback_sfx_plan(prompt):
    """効果音のプリセット生成"""
    p = (prompt or "").lower()
    if any(k in p for k in ["通知", "notify", "ping", "ベル", "bell", "決定", "ok"]):
        raw = {"name": "notify", "duration": 0.7, "reverb": 0.2, "reverb_decay": 1.0, "layers": [
            {"osc": "sine", "f0": 1046, "f1": 1568, "amp": 0.8, "attack": 0.002, "decay": 0.35},
            {"osc": "sine", "f0": 2093, "f1": 2093, "amp": 0.25, "attack": 0.002, "decay": 0.18}]}
    elif any(k in p for k in ["衝撃", "impact", "打撃", "hit", "爆", "boom"]):
        raw = {"name": "impact", "duration": 0.9, "reverb": 0.3, "reverb_decay": 1.6, "layers": [
            {"osc": "sine", "f0": 180, "f1": 42, "amp": 1.0, "attack": 0.001, "decay": 0.45},
            {"osc": "noise", "f0": 200, "f1": 200, "amp": 0.5, "attack": 0.001, "decay": 0.2,
             "hp": 300, "lp": 6000}]}
    elif any(k in p for k in ["whoosh", "風切", "スワイプ", "swipe", "移動"]):
        raw = {"name": "whoosh", "duration": 0.6, "reverb": 0.15, "reverb_decay": 0.8, "layers": [
            {"osc": "noise", "f0": 400, "f1": 400, "amp": 0.9, "attack": 0.08, "decay": 0.3,
             "hp": 600, "lp": 5000}]}
    else:
        raw = {"name": "blip", "duration": 0.35, "reverb": 0.12, "reverb_decay": 0.6, "layers": [
            {"osc": "square", "f0": 660, "f1": 1320, "amp": 0.6, "attack": 0.002, "decay": 0.14}]}
    return coerce_sfx_plan(raw)


# ============================
# 公開API (設計図の作成)
# ============================
def make_loop_plan(prompt, bars=8, seed=None, model=DEFAULT_MODEL, use_llm=True, log=None):
    """
    ループ音源の設計図を作る。戻り値は (設計図, 生成元) で、生成元は 'llm' か 'preset'。
    """
    sd = seed_from(prompt or "", seed)
    if use_llm:
        try:
            user = f"雰囲気: {prompt}\n小節数は必ず {bars} にしてください。"
            raw = ask_ollama(LOOP_SYSTEM, user, LOOP_PLAN_SCHEMA, model=model)
            raw["bars"] = bars   # 尺はユーザー要件なのでLLMの裁量にしない
            return coerce_loop_plan(raw, sd), "llm"
        except LLMUnavailable as e:
            if log:
                log(f"LLM未使用({e}) → プリセット生成に切り替えます")
    return fallback_loop_plan(prompt, bars, sd), "preset"


def make_matched_plan(profile, prompt="", bars=8, seed=None, model=DEFAULT_MODEL,
                      use_llm=True, match="full", log=None):
    """
    参照音源の解析結果に合わせた設計図を作る。
    match: "tempo"=BPMのみ / "key"=BPM+キー / "full"=BPM+キー+コード進行
    解析で確定した値は LLM の出力より常に優先する (合わないと意味がないため)。
    """
    sd = seed_from(f"{profile.path}|{prompt}", seed)
    plan, source = None, "preset"

    if use_llm:
        try:
            facts = (
                f"参照音源の解析結果:\n"
                f"- キー: {profile.key} {profile.scale}(信頼度 {profile.key_confidence:.2f})\n"
                f"- BPM: {profile.bpm:.1f}(信頼度 {profile.bpm_confidence:.2f})\n"
                f"- 推定コード進行: {' - '.join(profile.chords)}\n"
                f"- 明るさ: {profile.brightness}(スペクトル重心 {profile.centroid_hz:.0f}Hz)\n"
                f"- 音数の密度: {profile.density:.2f}\n"
                f"- 低域の比率: {profile.low_ratio:.2f} / ステレオ幅: {profile.stereo_width:.2f}\n\n"
                f"この音源に馴染むループBGMを設計してください。"
                f"キー・BPM・コード進行は上記に合わせること。小節数は必ず {bars}。")
            if prompt:
                facts += f"\n追加の要望: {prompt}"
            raw = ask_ollama(LOOP_SYSTEM, facts, LOOP_PLAN_SCHEMA, model=model)
            raw["bars"] = bars
            plan, source = coerce_loop_plan(raw, sd), "llm"
        except LLMUnavailable as e:
            if log:
                log(f"LLM未使用({e}) → 解析結果ベースで生成します")

    if plan is None:
        plan = _plan_from_profile(profile, bars, sd)

    # 解析で確定した値で上書き (ここはLLMに譲らない)
    plan.bpm = float(profile.bpm)
    if match in ("key", "full"):
        plan.key = profile.key
        plan.scale = profile.scale
    if match == "full":
        plan.chords = list(profile.chords)
    return plan, source


def _plan_from_profile(profile, bars, seed):
    """LLM無しで、解析結果から編成を決めるヒューリスティック"""
    d = float(profile.density)
    parts = []

    # 明るさでパッドのオクターブと音量を決める
    if profile.brightness == "dark":
        parts.append({"role": "pad", "octave": 3, "density": max(0.12, d * 0.5),
                      "gain": 0.95, "pan": 0.0})
    elif profile.brightness == "bright":
        parts.append({"role": "pad", "octave": 5, "density": max(0.2, d * 0.6),
                      "gain": 0.6, "pan": -0.2 * profile.stereo_width})
    else:
        parts.append({"role": "pad", "octave": 4, "density": max(0.15, d * 0.55),
                      "gain": 0.8, "pan": 0.0})

    # 参照音源の低域が厚い場合はベースを控えめにする (帯域の食い合いを避ける)
    if profile.low_ratio < 0.55:
        parts.append({"role": "bass", "octave": 2, "density": min(0.7, d), "gain": 0.85, "pan": 0.0})
    else:
        parts.append({"role": "bass", "octave": 2, "density": min(0.4, d * 0.6),
                      "gain": 0.45, "pan": 0.0})

    if d > 0.3 or profile.brightness == "bright":
        parts.append({"role": "pluck", "octave": 5, "density": min(0.8, d + 0.1), "gain": 0.45,
                      "pan": 0.3 * max(profile.stereo_width, 0.3), "motif": [0, 2, 1, 3, 2, 0]})
    if d > 0.55:
        parts.append({"role": "noise", "octave": 5, "density": min(0.7, d), "gain": 0.22,
                      "pan": -0.3 * max(profile.stereo_width, 0.3)})

    rv = 0.5 if profile.brightness == "dark" else (0.22 if profile.brightness == "bright" else 0.35)
    rv = min(0.7, rv + 0.15 * profile.stereo_width)

    ref_name = os.path.splitext(profile.path)[0]
    return coerce_loop_plan({
        "title": f"match-{ref_name}", "bpm": profile.bpm, "bars": bars, "beats_per_bar": 4,
        "key": profile.key, "scale": profile.scale, "chords": profile.chords, "parts": parts,
        "reverb": rv, "reverb_decay": 3.4 if profile.brightness == "dark" else 2.0,
        "delay_beats": 0.75 if d < 0.5 else 0.0, "delay_feedback": 0.3, "swing": 0.0,
    }, seed)


def make_sfx_plan(prompt, model=DEFAULT_MODEL, use_llm=True, log=None):
    """効果音の設計図を作る。戻り値は (設計図, 生成元)"""
    if use_llm:
        try:
            raw = ask_ollama(SFX_SYSTEM, f"効果音のイメージ: {prompt}",
                             SFX_PLAN_SCHEMA, model=model)
            return coerce_sfx_plan(raw), "llm"
        except LLMUnavailable as e:
            if log:
                log(f"LLM未使用({e}) → プリセット生成に切り替えます")
    return fallback_sfx_plan(prompt), "preset"
