# ========================================================
# 波均し (ループ音源 生成モジュール)
# ファイルの役割: 設計図(LoopPlan)から編曲・レンダリングを行い、継ぎ目のないループ音源を生成する
# ========================================================
#
# 【責務分離の方針】
# ローカルLLM に全ノートを列挙させない。小型モデルは長いノート列で必ず拍を落とし、
# その瞬間ループが壊れるため。LLM の担当は「どんな曲か」を決める音楽ディレクター役に限定し、
# 「いつ鳴るか」は常にこのモジュールが拍グリッド上で決定論的に決める。
# → ループ長は常にアプリ側が保証できる。
# ========================================================
import numpy as np
from dataclasses import dataclass, field, asdict

from loop_synth import (master_eq, normalize, render_note, reverb,
                        seam_report, soft_clip, to_stereo, wrap_tail)
import loop_synth

# 生成時のサンプリングレート (本体の出力設定 44100Hz に合わせる)
SR = 44100

# 使用可能なパート種別
VALID_ROLES = ("pad", "bass", "pluck", "lead", "noise", "kick")


# ============================
# 音楽理論ユーティリティ
# ============================
PC_ORDER = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

NOTE_TO_PC = {
    "C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "FB": 4,
    "F": 5, "E#": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9,
    "A#": 10, "BB": 10, "B": 11, "CB": 11,
}

SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11], "ionian": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10], "natural_minor": [0, 2, 3, 5, 7, 8, 10],
    "aeolian": [0, 2, 3, 5, 7, 8, 10], "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11], "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "locrian": [0, 1, 3, 5, 6, 8, 10],
    "pentatonic_minor": [0, 3, 5, 7, 10], "pentatonic_major": [0, 2, 4, 7, 9],
}

CHORD_QUALITIES = {
    "": [0, 4, 7], "maj": [0, 4, 7], "M": [0, 4, 7],
    "m": [0, 3, 7], "min": [0, 3, 7], "-": [0, 3, 7],
    "dim": [0, 3, 6], "o": [0, 3, 6], "aug": [0, 4, 8], "+": [0, 4, 8],
    "5": [0, 7], "no3": [0, 7],
    "sus2": [0, 2, 7], "sus4": [0, 5, 7], "sus": [0, 5, 7],
    "6": [0, 4, 7, 9], "m6": [0, 3, 7, 9],
    "7": [0, 4, 7, 10], "dom7": [0, 4, 7, 10],
    "maj7": [0, 4, 7, 11], "M7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10], "min7": [0, 3, 7, 10], "-7": [0, 3, 7, 10],
    "m7b5": [0, 3, 6, 10], "hdim7": [0, 3, 6, 10],
    "dim7": [0, 3, 6, 9], "o7": [0, 3, 6, 9],
    "7sus4": [0, 5, 7, 10], "sus47": [0, 5, 7, 10],
    "add9": [0, 4, 7, 14], "madd9": [0, 3, 7, 14], "m(add9)": [0, 3, 7, 14],
    "9": [0, 4, 7, 10, 14], "maj9": [0, 4, 7, 11, 14], "M9": [0, 4, 7, 11, 14],
    "m9": [0, 3, 7, 10, 14], "min9": [0, 3, 7, 10, 14],
    "11": [0, 7, 10, 14, 17], "m11": [0, 3, 7, 10, 14, 17],
}


def note_to_pc(name):
    """音名からピッチクラス(0-11)を返す。'C#' -> 1。未知なら C 扱い"""
    if not name:
        return 0
    key = name.strip()
    key = key[0].upper() + key[1:].replace("♯", "#").replace("♭", "b")
    return NOTE_TO_PC.get(key.upper(), 0)


def scale_pcs(key, scale):
    """キーとスケール名から、スケールに含まれるピッチクラスの集合を返す"""
    root = note_to_pc(key)
    steps = SCALES.get((scale or "minor").strip().lower().replace(" ", "_"), SCALES["minor"])
    return sorted({(root + s) % 12 for s in steps})


def parse_chord(symbol):
    """
    コード記号を (ルートのピッチクラス, 構成音インターバル) に分解する。'Am7' -> (9, [0,3,7,10])
    LLM は表記が揺れるため、未知の記号でも例外を投げず最も近い解釈にフォールバックする。
    """
    s = (symbol or "C").strip().replace("♯", "#").replace("♭", "b").split("/")[0]
    if not s:
        return 0, CHORD_QUALITIES[""]

    i = 2 if (len(s) > 1 and s[1] in "#b") else 1
    root = note_to_pc(s[:i])
    quality = s[i:]

    if quality in CHORD_QUALITIES:
        return root, CHORD_QUALITIES[quality]
    for cand in (quality.lower(), quality.replace("(", "").replace(")", "")):
        if cand in CHORD_QUALITIES:
            return root, CHORD_QUALITIES[cand]

    # 最後の砦: 'm' で始まればマイナー、'7' を含めばセブンス
    ivs = [0, 3, 7] if quality[:1] in ("m", "-") else [0, 4, 7]
    if "7" in quality:
        ivs = ivs + ([10] if quality[:1] in ("m", "-") or "maj" not in quality else [11])
    return root, ivs


def chord_pitches(symbol, octave, n=4):
    """コード記号から MIDI ノート番号を n 個返す。足りなければオクターブ上に積む"""
    root, ivs = parse_chord(symbol)
    base = 12 * (octave + 1) + root   # MIDI規格: C4 = 60 なので octave=4 のとき base=60+root
    out = []
    k = 0
    while len(out) < n:
        out.append(base + ivs[k % len(ivs)] + 12 * (k // len(ivs)))
        k += 1
    return out


def snap_to_scale(pitch, pcs):
    """スケール外の音を最も近いスケール音に寄せる (変な音が混じっても破綻させない)"""
    if pitch % 12 in pcs:
        return pitch
    for d in (1, -1, 2, -2, 3, -3):
        if (pitch + d) % 12 in pcs:
            return pitch + d
    return pitch


def midi_to_freq(p):
    """MIDIノート番号を周波数(Hz)に変換する"""
    return 440.0 * (2.0 ** ((p - 69.0) / 12.0))


# ============================
# 設計図 (LLM との契約)
# ============================
@dataclass
class PartPlan:
    """1パート(楽器)ぶんの設計"""
    role: str = "pad"          # pad/bass/pluck/lead/noise/kick
    octave: int = 4
    density: float = 0.5       # 0=まばら 1=詰まっている
    gain: float = 0.8
    pan: float = 0.0           # -1=左 0=中央 1=右
    motif: list = field(default_factory=list)   # 度数のコンター (pluck/lead 用)


@dataclass
class LoopPlan:
    """ループ音源1本ぶんの設計図"""
    title: str = "untitled"
    bpm: float = 90.0
    bars: int = 8
    beats_per_bar: int = 4
    key: str = "A"
    scale: str = "minor"
    chords: list = field(default_factory=lambda: ["Am", "F", "C", "G"])
    parts: list = field(default_factory=list)
    reverb: float = 0.35           # 0..1 (残響の量)
    reverb_decay: float = 2.2      # 残響の長さ(秒)
    delay_beats: float = 0.0       # ディレイの間隔(拍)。0で無効
    delay_feedback: float = 0.35
    swing: float = 0.0             # 0..0.3 (裏拍の後ろへのずらし量)
    seed: int = 0

    def total_beats(self):
        return float(self.bars * self.beats_per_bar)


def _clamp(v, lo, hi):
    """数値を範囲内に丸める。数値に変換できない場合は下限を返す"""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return lo
    return max(lo, min(hi, v))


def coerce_loop_plan(raw, seed=0):
    """
    LLM が返した生の辞書を、安全な LoopPlan に矯正する。
    ここがアプリとLLMの信頼境界であり、どんな出鱈目な値が来ても破綻させない。
    """
    raw = raw or {}
    bars = int(_clamp(raw.get("bars", 8), 1, 64))
    bpb = int(_clamp(raw.get("beats_per_bar", 4), 2, 12))

    chords = [str(c) for c in (raw.get("chords") or []) if str(c).strip()]
    if not chords:
        chords = ["Am", "F", "C", "G"]
    if len(chords) > bars * bpb:
        chords = chords[: bars * bpb]

    parts = []
    for p in (raw.get("parts") or []):
        role = str(p.get("role", "pad")).lower().strip()
        if role not in VALID_ROLES:
            role = "pad"
        motif = [int(m) for m in (p.get("motif") or []) if isinstance(m, (int, float))][:16]
        parts.append(PartPlan(
            role=role,
            octave=int(_clamp(p.get("octave", 4), 0, 8)),
            density=_clamp(p.get("density", 0.5), 0.0, 1.0),
            gain=_clamp(p.get("gain", 0.8), 0.0, 1.5),
            pan=_clamp(p.get("pan", 0.0), -1.0, 1.0),
            motif=motif,
        ))
    if not parts:
        parts = [PartPlan("pad", 4, 0.2, 0.8), PartPlan("bass", 2, 0.4, 0.9)]

    return LoopPlan(
        title=str(raw.get("title", "untitled"))[:80],
        bpm=_clamp(raw.get("bpm", 90), 40, 200),
        bars=bars,
        beats_per_bar=bpb,
        key=str(raw.get("key", "A"))[:3],
        scale=str(raw.get("scale", "minor")),
        chords=chords,
        parts=parts,
        reverb=_clamp(raw.get("reverb", 0.35), 0.0, 0.9),
        reverb_decay=_clamp(raw.get("reverb_decay", 2.2), 0.2, 8.0),
        delay_beats=_clamp(raw.get("delay_beats", 0.0), 0.0, 4.0),
        delay_feedback=_clamp(raw.get("delay_feedback", 0.3), 0.0, 0.85),
        swing=_clamp(raw.get("swing", 0.0), 0.0, 0.3),
        seed=seed,
    )


def plan_to_dict(plan):
    """設計図を辞書に変換する (ログ出力・保存用)"""
    return asdict(plan)


# ============================
# 編曲 (設計図 → ノートイベント)
# ============================
@dataclass
class Note:
    start: float   # 開始位置(拍)
    dur: float     # 音価(拍)
    pitch: int     # MIDIノート番号
    vel: float     # 強さ 0..1


@dataclass
class Part:
    role: str
    gain: float
    pan: float
    notes: list


def _chord_segments(plan):
    """(開始拍, 長さ拍, コード記号) のリスト。合計は必ず総拍数に一致する"""
    total = plan.total_beats()
    n = len(plan.chords)
    return [(total * i / n, total * (i + 1) / n - total * i / n, c)
            for i, c in enumerate(plan.chords)]


def _grid(start, length, step, swing):
    """[start, start+length) を step 拍で刻む。swing は裏拍を後ろへずらす"""
    out = []
    k = 0
    while True:
        t = start + k * step
        if t >= start + length - 1e-9:
            break
        out.append(t + (step * swing if (swing > 0 and k % 2 == 1) else 0.0))
        k += 1
    return out


def _build_pad(notes, plan, p, segs, pcs, rng, total):
    """コードを白玉(長い音)で鳴らす。密度が低いほど長く伸ばして繋ぎ目を滑らかにする"""
    n_voices = 3 if p.density < 0.5 else 4
    for (s, ln, sym) in segs:
        # 少しだけ次のコードに被せると和音の切り替わりが自然になる
        dur = ln * (1.05 + 0.25 * (1.0 - p.density))
        for j, pit in enumerate(chord_pitches(sym, p.octave, n_voices)):
            notes.append(Note(s, dur, pit, 0.42 + 0.06 * rng.random() - 0.03 * j))


def _build_bass(notes, plan, p, segs, pcs, rng, total):
    """コードのルート音を中心にベースラインを組む"""
    for (s, ln, sym) in segs:
        root = 12 * (p.octave + 1) + parse_chord(sym)[0]
        if p.density < 0.3:
            notes.append(Note(s, ln * 0.98, root, 0.85))
            continue

        step = 1.0 if p.density < 0.65 else 0.5
        for t in _grid(s, ln, step, plan.swing):
            if rng.random() > 0.15 + 0.85 * p.density:
                continue
            pit = root
            if rng.random() < 0.18:
                # たまに5度上やオクターブへ跳ぶ
                pit = snap_to_scale(root + rng.choice((7, 12, -5)), pcs)
            vel = 0.9 if (t % plan.beats_per_bar) < 1e-6 else 0.7
            notes.append(Note(t, step * 0.9, pit, vel))


def _build_pluck(notes, plan, p, segs, pcs, rng, total):
    """コードトーンのアルペジオ。motif は和音構成音のインデックス列として使う"""
    step = 0.5 if p.density < 0.7 else 0.25
    motif = p.motif or [0, 1, 2, 1, 3, 2, 1, 0]
    idx = 0
    for (s, ln, sym) in segs:
        pitches = chord_pitches(sym, p.octave, 5)
        for t in _grid(s, ln, step, plan.swing):
            idx += 1
            if rng.random() > 0.25 + 0.75 * p.density:
                continue
            m = motif[idx % len(motif)]
            pit = pitches[abs(m) % len(pitches)] + (12 if m > len(pitches) else 0)
            notes.append(Note(t, step * 1.6, snap_to_scale(pit, pcs), 0.5 + 0.2 * rng.random()))


def _build_lead(notes, plan, p, segs, pcs, rng, total):
    """スケール上のゆるいメロディ。ループ末尾は解決音へ着地させて戻りを自然にする"""
    motif = p.motif or [0, 2, 4, 2, 0, -3, 0, 4]
    base = 12 * (p.octave + 1) + sorted(pcs)[0]
    step = 1.0 if p.density < 0.5 else 0.5
    k = 0
    for (s, ln, sym) in segs:
        for t in _grid(s, ln, step, plan.swing):
            k += 1
            if rng.random() > 0.2 + 0.6 * p.density:
                continue
            pit = snap_to_scale(base + motif[k % len(motif)] * 2, pcs)
            if t >= total - plan.beats_per_bar:
                # 最終小節はコードトーンへ解決させる
                pit = chord_pitches(sym, p.octave, 3)[k % 3]
            notes.append(Note(t, step * 1.4, pit, 0.55 + 0.15 * rng.random()))


def _build_noise(notes, plan, p, segs, pcs, rng, total):
    """ハイハット的なテクスチャ。ピッチはフィルターのカットオフとして解釈される"""
    step = 0.5 if p.density < 0.6 else 0.25
    for t in _grid(0.0, total, step, plan.swing):
        if rng.random() > 0.2 + 0.8 * p.density:
            continue
        accent = (t % plan.beats_per_bar) < 1e-6
        notes.append(Note(t, step * 0.5, 84, 0.75 if accent else 0.4 + 0.2 * rng.random()))


def _build_kick(notes, plan, p, segs, pcs, rng, total):
    """バスドラム。密度に応じて打点を増やす"""
    bpb = plan.beats_per_bar
    for bar in range(plan.bars):
        hits = [0.0] if p.density < 0.4 else [0.0, bpb / 2.0]
        if p.density > 0.75:
            hits.append(bpb - 0.5)
        for h in hits:
            notes.append(Note(bar * bpb + h, 0.5, 36, 0.95 if h == 0.0 else 0.8))


_ROLE_BUILDERS = {
    "pad": _build_pad, "bass": _build_bass, "pluck": _build_pluck,
    "lead": _build_lead, "noise": _build_noise, "kick": _build_kick,
}


def arrange(plan):
    """
    設計図からノートイベント列を組み立てる。
    タイミングはすべて「拍」で表現し、小節境界を必ず踏む。
    音符が末尾を超えて伸びることは許可する (超過分は wrap_tail が先頭へ折り返す)。
    """
    import random
    segs = _chord_segments(plan)
    pcs = scale_pcs(plan.key, plan.scale)
    total = plan.total_beats()

    parts = []
    for pi, p in enumerate(plan.parts):
        # パートごとに seed を分けることで、同じ設計図なら常に同じ曲になる
        prng = random.Random((plan.seed or 0) * 1000 + pi)
        notes = []
        _ROLE_BUILDERS.get(p.role, _build_pad)(notes, plan, p, segs, pcs, prng, total)
        parts.append(Part(role=p.role, gain=p.gain, pan=p.pan, notes=notes))
    return parts


# ============================
# レンダリング
# ============================
def loop_length_samples(plan, sr=SR):
    """
    ループ長を整数サンプルで確定させる。
    以後すべての発音タイミングはこの値から逆算するため、誤差が累積しない。
    """
    return int(round(sr * 60.0 / plan.bpm * plan.total_beats()))


def _render_parts(plan, parts, sr):
    """全パートのノートを1本のバッファに合成する (リリースの尾を含む長さで返す)"""
    L = loop_length_samples(plan, sr)
    spb = L / plan.total_beats()      # 1拍あたりサンプル数 (Lから割り戻すので誤差が積もらない)

    buf = np.zeros((L + int(sr * 3.0), 2))   # 末尾に尾のぶんの余白を確保

    for pi, part in enumerate(parts):
        rng = np.random.default_rng((plan.seed or 0) * 977 + pi)
        pan = float(np.clip(part.pan, -1.0, 1.0))
        gl = np.sqrt((1.0 - pan) / 2.0) * np.sqrt(2.0)   # 定パワーパンニング
        gr = np.sqrt((1.0 + pan) / 2.0) * np.sqrt(2.0)

        for nt in part.notes:
            start = int(round(nt.start * spb))
            dur_s = max(0.02, nt.dur * spb / sr)
            sig = render_note(part.role, midi_to_freq(nt.pitch), dur_s, nt.vel, sr, rng) * part.gain
            end = start + len(sig)
            if end > len(buf):
                buf = np.pad(buf, ((0, end - len(buf)), (0, 0)))
            buf[start:end, 0] += sig * gl
            buf[start:end, 1] += sig * gr

    return buf, L


def render_loop(plan, sr=SR):
    """
    設計図からループ音源を生成して (音声データ, メタ情報) を返す。

    処理順序の制約 (ここを崩すと静かに破綻する):
        合成 → ディレイ → リバーブ → マスターEQ → 【wrap_tail】 → ソフトクリップ → 正規化
              └── LTI。ここまでは絶対に尾を切らない ──┘   └ memoryless のみ可 ┘
    """
    parts = arrange(plan)
    buf, L = _render_parts(plan, parts, sr)

    if plan.delay_beats > 0 and plan.delay_feedback > 0:
        d = int(round(plan.delay_beats * (L / plan.total_beats())))
        buf = loop_synth.delay(buf, d, plan.delay_feedback, mix=0.32, ping_pong=True)

    if plan.reverb > 0:
        buf = reverb(buf, sr, plan.reverb_decay, plan.reverb, seed=plan.seed or 0)

    buf = master_eq(buf, sr)          # EQ は必ず wrap_tail の前
    looped = wrap_tail(buf, L)        # ← ここでループが完成する
    looped = normalize(soft_clip(looped, 1.2), -1.0)

    meta = {
        "title": plan.title, "bpm": plan.bpm, "bars": plan.bars,
        "beats_per_bar": plan.beats_per_bar, "key": plan.key, "scale": plan.scale,
        "chords": plan.chords, "sample_rate": sr,
        "loop_samples": int(L), "loop_seconds": round(L / sr, 6),
        "note_count": sum(len(p.notes) for p in parts),
        "seed": plan.seed,
        "seam": seam_report(looped),
    }
    return looped, meta


# ============================
# ワンショット効果音
# ============================
@dataclass
class SfxLayer:
    osc: str = "sine"        # sine/saw/square/triangle/noise
    f0: float = 880.0        # 開始周波数
    f1: float = 880.0        # 終端周波数 (f0 と変えるとピッチスイープになる)
    amp: float = 0.8
    attack: float = 0.003
    decay: float = 0.25
    hp: float = 0.0          # ハイパス(Hz)。0で無効
    lp: float = 0.0          # ローパス(Hz)。0で無効


@dataclass
class SfxPlan:
    name: str = "sfx"
    duration: float = 0.5
    layers: list = field(default_factory=list)
    reverb: float = 0.12
    reverb_decay: float = 0.8


def coerce_sfx_plan(raw):
    """効果音の設計図を安全な値に矯正する"""
    raw = raw or {}
    layers = []
    for l in (raw.get("layers") or [])[:6]:
        kind = str(l.get("osc", "sine")).lower()
        if kind not in ("sine", "saw", "square", "triangle", "noise"):
            kind = "sine"
        layers.append(SfxLayer(
            osc=kind,
            f0=_clamp(l.get("f0", 880), 20, 18000),
            f1=_clamp(l.get("f1", l.get("f0", 880)), 20, 18000),
            amp=_clamp(l.get("amp", 0.8), 0.0, 1.0),
            attack=_clamp(l.get("attack", 0.003), 0.0, 1.0),
            decay=_clamp(l.get("decay", 0.25), 0.005, 4.0),
            hp=_clamp(l.get("hp", 0.0), 0.0, 18000),
            lp=_clamp(l.get("lp", 0.0), 0.0, 20000),
        ))
    if not layers:
        layers = [SfxLayer("sine", 880, 1320, 0.8, 0.002, 0.25)]

    return SfxPlan(
        name=str(raw.get("name", "sfx"))[:60],
        duration=_clamp(raw.get("duration", 0.5), 0.05, 6.0),
        layers=layers,
        reverb=_clamp(raw.get("reverb", 0.12), 0.0, 0.8),
        reverb_decay=_clamp(raw.get("reverb_decay", 0.8), 0.1, 4.0),
    )


def render_sfx(plan, sr=SR, seed=0):
    """
    ワンショット効果音を合成する。
    ループ用ではないので、尾は素直に伸ばして終端でフェードアウトさせる。
    """
    rng = np.random.default_rng(seed)
    total = int(sr * (plan.duration + max(l.decay for l in plan.layers) + 0.1))
    buf = np.zeros(total)

    for layer in plan.layers:
        n = min(total, int(sr * (plan.duration + layer.decay)))
        t = np.arange(n) / sr
        env = np.exp(-4.5 * t / max(layer.decay, 1e-3))
        a_n = max(1, int(layer.attack * sr))
        env[:a_n] *= np.linspace(0.0, 1.0, a_n)

        if layer.osc == "noise":
            sig = rng.standard_normal(n)
            if layer.hp > 0:
                sig = loop_synth.highpass(sig, sr, layer.hp)
            if layer.lp > 0:
                sig = loop_synth.lowpass(sig, sr, layer.lp)
            if abs(layer.f1 - layer.f0) > 1:
                # ノイズでも f0->f1 をうねりとして反映させる
                sweep = np.geomspace(max(layer.f0, 20), max(layer.f1, 20), n)
                sig = sig * (0.5 + 0.5 * np.sin(loop_synth.TWO_PI * np.cumsum(sweep) / sr))
        else:
            f = np.geomspace(max(layer.f0, 20.0), max(layer.f1, 20.0), n)
            ph = loop_synth.TWO_PI * np.cumsum(f) / sr
            if layer.osc == "sine":
                sig = np.sin(ph)
            elif layer.osc == "square":
                sig = np.tanh(np.sin(ph) * 6.0)
            elif layer.osc == "triangle":
                sig = 2.0 / np.pi * np.arcsin(np.sin(ph))
            else:
                sig = loop_synth.lowpass(2.0 * ((ph / loop_synth.TWO_PI) % 1.0) - 1.0,
                                         sr, min(sr * 0.4, 12000.0))
            if layer.lp > 0:
                sig = loop_synth.lowpass(sig, sr, layer.lp)

        buf[:n] += sig * env * layer.amp

    out = to_stereo(buf)
    if plan.reverb > 0:
        out = reverb(out, sr, plan.reverb_decay, plan.reverb, seed=seed)

    # 終端 20ms をフェードしてプチノイズを防ぐ
    f_n = min(len(out), int(sr * 0.02))
    out[-f_n:] *= np.linspace(1.0, 0.0, f_n)[:, None]
    out = normalize(out, -1.5)

    return out, {"name": plan.name, "sample_rate": sr,
                 "seconds": round(len(out) / sr, 4), "layers": len(plan.layers)}
