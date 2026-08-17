# ========================================================
# 波均し (ループ音源 合成・エフェクトモジュール)
# ファイルの役割: オシレータ/エンベロープ/空間系エフェクトと、ループの継ぎ目をゼロにする「テール折り返し」を担う
# ========================================================
#
# 【このモジュールの設計上もっとも重要な点】
# ループ音源が「プツッ」と鳴る最大の原因は、リバーブや音符の減衰が末尾で切られることにある。
# ディレイもリバーブも LTI (線形時不変) システムなので、
#   「入力を無限に繰り返したときの出力」
#     == 「1周期ぶんの線形畳み込み結果を、周期 L で折り返して加算したもの」
# が数学的に厳密に成り立つ (線形畳み込み → 巡回畳み込みへの変換)。
# したがって wrap_tail() を通した時点で、そのループの継ぎ目の不連続は原理的に消える。
# クロスフェードのような「ごまかし」ではない。
# ========================================================
import numpy as np
from scipy import signal

TWO_PI = 2.0 * np.pi


# ============================
# オシレータ (加算合成による帯域制限波形)
# ============================
def _harmonic_osc(freq, n, sr, weights, phase=0.0):
    """
    倍音を足し合わせて波形を作る。ナイキスト周波数を超える倍音は加えないため
    エイリアスノイズ (ジャリジャリした濁り) が原理的に発生しない。
    """
    t = np.arange(n, dtype=np.float64) / sr
    out = np.zeros(n, dtype=np.float64)
    nyq = sr * 0.45
    for k, w in weights:
        f = freq * k
        if f >= nyq:
            break
        out += w * np.sin(TWO_PI * f * t + phase * k)
    return out


def _saw_weights(max_h=28):
    """ノコギリ波の倍音構成 (全倍音、振幅は 1/k)"""
    return [(k, ((-1.0) ** (k + 1)) / k) for k in range(1, max_h + 1)]


def _square_weights(max_h=21):
    """矩形波の倍音構成 (奇数倍音のみ)"""
    return [(k, 1.0 / k) for k in range(1, max_h + 1, 2)]


def _triangle_weights(max_h=15):
    """三角波の倍音構成 (奇数倍音、振幅は 1/k^2 で符号交替)"""
    return [(k, ((-1.0) ** ((k - 1) // 2)) / (k * k)) for k in range(1, max_h + 1, 2)]


def osc(kind, freq, n, sr, rng=None, phase=0.0):
    """指定された波形種別のオシレータ出力を n サンプル生成する"""
    if kind == "sine":
        t = np.arange(n) / sr
        return np.sin(TWO_PI * freq * t + phase)
    if kind == "saw":
        return _harmonic_osc(freq, n, sr, _saw_weights()) * (2.0 / np.pi)
    if kind == "square":
        return _harmonic_osc(freq, n, sr, _square_weights()) * (4.0 / np.pi)
    if kind == "triangle":
        return _harmonic_osc(freq, n, sr, _triangle_weights()) * (8.0 / np.pi ** 2)
    if kind == "noise":
        r = rng if rng is not None else np.random.default_rng(0)
        return r.standard_normal(n)
    raise ValueError(f"未知のオシレータ種別: {kind}")


# ============================
# エンベロープ / フィルター
# ============================
def adsr(sr, dur_s, a, d, s, r, curve=3.0):
    """
    ADSR エンベロープを生成する。返る配列の長さは dur_s + r 秒。
    リリース部分を切り落とさずに返すことが重要 (超過分は wrap_tail が先頭へ折り返す)。
    s=0 の場合は d で 0 まで落ちるプラック (撥弦) 型になる。
    """
    a_n = max(1, int(a * sr))
    d_n = max(1, int(d * sr))
    r_n = max(1, int(r * sr))
    hold_n = max(0, int(dur_s * sr) - a_n - d_n)

    env = np.concatenate([
        np.linspace(0.0, 1.0, a_n, endpoint=False) ** 0.6,                       # アタック
        s + (1.0 - s) * np.exp(-curve * np.linspace(0.0, 1.0, d_n, endpoint=False)),  # ディケイ
        np.full(hold_n, s),                                                      # サステイン
    ])
    tail_start = env[-1] if len(env) else 0.0
    # リリース (指数減衰)
    env = np.concatenate([env, tail_start * np.exp(-curve * np.linspace(0.0, 1.0, r_n))])
    return env


def lowpass(x, sr, cutoff, order=2):
    """バターワース ローパスフィルター"""
    if cutoff <= 0 or cutoff >= sr * 0.49:
        return x
    b, a = signal.butter(order, cutoff / (sr * 0.5), btype="low")
    return signal.lfilter(b, a, x)


def highpass(x, sr, cutoff, order=2):
    """バターワース ハイパスフィルター"""
    if cutoff <= 20:
        return x
    b, a = signal.butter(order, min(cutoff / (sr * 0.5), 0.98), btype="high")
    return signal.lfilter(b, a, x)


# ============================
# ボイス (音色) 定義
# ============================
# osc: 波形種別 / uni: ユニゾン数 / det: デチューン量(cent) / a,d,s,r: エンベロープ
# lp: ローパスのカットオフ(Hz) / amp: 音量
VOICES = {
    "pad":   dict(osc="saw",      uni=3, det=9.0, a=0.45,  d=0.5,  s=0.72, r=1.8,  lp=2600.0,  amp=0.36),
    "bass":  dict(osc="triangle", uni=1, det=0.0, a=0.008, d=0.18, s=0.62, r=0.22, lp=1100.0,  amp=0.34),
    "pluck": dict(osc="saw",      uni=2, det=5.0, a=0.004, d=0.42, s=0.0,  r=0.35, lp=4200.0,  amp=0.50),
    "lead":  dict(osc="square",   uni=2, det=4.0, a=0.05,  d=0.3,  s=0.55, r=0.5,  lp=4200.0,  amp=0.40),
    "noise": dict(osc="noise",    uni=1, det=0.0, a=0.001, d=0.09, s=0.0,  r=0.06, lp=13000.0, amp=0.30),
    "kick":  dict(osc="sine",     uni=1, det=0.0, a=0.001, d=0.22, s=0.0,  r=0.12, lp=0.0,     amp=0.55),
}


def render_note(role, freq, dur_s, vel, sr, rng):
    """
    1音ぶんの波形を生成する。返る配列にはリリース (減衰の尾) が含まれており、
    指定した音価より長い。この尾を切らないことがシームレスループの前提になる。
    """
    v = VOICES.get(role, VOICES["pad"])
    env = adsr(sr, dur_s, v["a"], v["d"], v["s"], v["r"])
    n = len(env)

    if role == "kick":
        # ピッチが 120Hz → 45Hz へ急降下するサイン波 (バスドラムの基本形)
        t = np.arange(n) / sr
        f = 45.0 + 75.0 * np.exp(-t / 0.035)
        sig = np.sin(TWO_PI * np.cumsum(f) / sr)
    elif role == "noise":
        # ノイズをバンドパス的に整形 (ハイハット等のテクスチャ)
        sig = osc("noise", freq, n, sr, rng)
        sig = highpass(sig, sr, 4000.0)
        sig = lowpass(sig, sr, min(v["lp"], freq * 120.0))
    else:
        # ユニゾン (わずかにピッチをずらした複数の同波形) で厚みを出す
        sig = np.zeros(n)
        uni = v["uni"]
        for u in range(uni):
            cents = 0.0 if uni == 1 else v["det"] * (u - (uni - 1) / 2.0)
            f = freq * (2.0 ** (cents / 1200.0))
            sig += osc(v["osc"], f, n, sr, rng, phase=float(rng.random()) * TWO_PI)
        sig /= uni
        sig = lowpass(sig, sr, v["lp"])

    return sig * env * (v["amp"] * vel)


# ============================
# 空間系エフェクト
# ============================
def to_stereo(x):
    """モノラル配列をステレオ (N, 2) に変換する"""
    if x.ndim == 1:
        return np.stack([x, x], axis=1)
    return x


def delay(x, delay_samples, feedback, mix, ping_pong=True, floor_db=-70.0):
    """
    フィードバックディレイ。減衰が floor_db を下回るまでバッファを伸ばして返す
    (尾を切らないため、後段の wrap_tail で先頭に折り返せる)。
    """
    if delay_samples <= 0 or mix <= 0.0 or feedback <= 0.0:
        return x

    fb = min(max(feedback, 0.0), 0.9)
    reps = int(np.ceil(floor_db / (20.0 * np.log10(fb)))) if fb > 0 else 1
    reps = max(1, min(reps, 200))
    extra = delay_samples * (reps + 1)

    wet = np.pad(x, ((0, extra), (0, 0)))
    n = len(wet)
    d = delay_samples
    # d サンプルごとのブロック更新は、1サンプルずつの再帰的フィードバックと厳密に等価
    for i in range(d, n, d):
        j = min(i + d, n)
        src = wet[i - d: i - d + (j - i)]
        if ping_pong:
            src = src[:, ::-1]  # 左右を入れ替えて跳ね返す
        wet[i:j] += fb * src

    dry = np.pad(x, ((0, extra), (0, 0)))
    return dry * (1.0 - mix * 0.5) + (wet - dry) * mix


def reverb_ir(sr, decay_s, seed=0, predelay_s=0.012, damp_hz=6500.0):
    """指数減衰ノイズによる合成インパルス応答 (左右で非相関にして広がりを出す)"""
    rng = np.random.default_rng(seed)
    n = int(sr * decay_s)
    t = np.arange(n) / sr
    env = np.exp(-6.9 * t / max(decay_s, 1e-3))
    ir = rng.standard_normal((n, 2)) * env[:, None]

    # 反射密度を時間とともに増やす (自然な立ち上がりになる)
    density = np.clip(t / (decay_s * 0.25), 0.0, 1.0) ** 0.7
    ir *= (rng.random((n, 2)) < np.clip(density[:, None] * 0.9 + 0.1, 0, 1))

    for c in range(2):
        ir[:, c] = lowpass(ir[:, c], sr, damp_hz)  # 高域の吸収 (ダンピング)

    ir = np.pad(ir, ((int(sr * predelay_s), 0), (0, 0)))
    return ir / (np.sqrt(np.sum(ir ** 2, axis=0)) + 1e-12)


def reverb(x, sr, decay_s, mix, seed=0):
    """畳み込みリバーブ。出力は IR のぶん長くなる (切らないことが肝)"""
    if mix <= 0.0:
        return x
    ir = reverb_ir(sr, decay_s, seed)
    out_len = len(x) + len(ir) - 1
    wet = np.zeros((out_len, 2))
    for c in range(2):
        wet[:, c] = signal.fftconvolve(x[:, c], ir[:, c], mode="full")
    dry = np.pad(x, ((0, out_len - len(x)), (0, 0)))
    peak = np.max(np.abs(wet)) + 1e-12
    wet = wet / peak * (np.max(np.abs(dry)) + 1e-12)
    return dry * (1.0 - mix) + wet * mix


def master_eq(x, sr, hp_hz=32.0, tilt_db=-3.5):
    """
    超低域の掃除と、低域をわずかに抑えるティルト。
    【重要】必ず wrap_tail の *前* に適用すること。
    IIR フィルターを wrap 後にかけると、フィルター自身の立ち上がり過渡と尾が新しい継ぎ目を作る。
    """
    y = x.copy()
    for c in range(y.shape[1]):
        y[:, c] = highpass(y[:, c], sr, hp_hz)

    if tilt_db != 0.0:
        g = 10.0 ** (tilt_db / 20.0)
        low = np.zeros_like(y)
        for c in range(y.shape[1]):
            low[:, c] = lowpass(y[:, c], sr, 180.0)
        y = (y - low) + low * g
    return y


# ============================
# ループ化の核: テール折り返し
# ============================
def wrap_tail(x, loop_samples):
    """
    ループ長 L を超えた残響・減衰を、周期 L で先頭へ折り返して加算する。

    これにより x を無限ループ再生したときの定常状態と厳密に一致する信号が得られ、
    継ぎ目の不連続が原理的に消える。
    """
    L = loop_samples
    out = np.zeros((L, x.shape[1]))
    for i in range(0, len(x), L):
        seg = x[i:i + L]
        out[:len(seg)] += seg
    return out


def normalize(x, peak_dbfs=-1.0):
    """DC オフセットを除去してピークを目標値に揃える (DC はループの継ぎ目で段差になる)"""
    x = x - x.mean(axis=0, keepdims=True)
    peak = np.max(np.abs(x)) + 1e-12
    return x * (10.0 ** (peak_dbfs / 20.0) / peak)


def soft_clip(x, drive=1.2):
    """サンプル単位の飽和処理。memoryless なので wrap_tail の後に適用してもループを壊さない"""
    return np.tanh(x * drive) / np.tanh(drive)


# ============================
# ループ継ぎ目の検証
# ============================
def seam_report(audio):
    """
    継ぎ目の不連続量を、曲中の通常のサンプル間差分と比較して評価する。
    seam_percentile が 100% に近いほど継ぎ目が目立つ (クリックノイズが聞こえる)。
    """
    x = audio.mean(axis=1) if audio.ndim > 1 else audio
    d = np.abs(np.diff(x))
    seam = abs(float(x[0] - x[-1]))
    pct = float((d < seam).mean() * 100.0)
    return {
        "seam_jump": round(seam, 8),
        "median_sample_delta": round(float(np.median(d)), 8),
        "seam_percentile": round(pct, 3),
        "ok": pct < 99.0,
    }
