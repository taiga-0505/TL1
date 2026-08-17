# ========================================================
# 波均し (参照音源 解析モジュール)
# ファイルの役割: 既存の音源からキー・BPM・コード進行・音色傾向を推定し、それに馴染む音源を作るための材料にする
# ========================================================
#
# 【素朴に実装すると必ず踏む地雷と、その対策】
#  ① パワースペクトルのままクロマ化 → 低域の基音が支配し和声情報が潰れる
#     → 対数圧縮してから積算する
#  ② 調性プロファイル相関だけで判定 → 平行調(Am↔C)と属調(D↔A)で必ず転ぶ
#     (構成音が同じなので相関では原理的に区別できない)
#     → 低域クロマ(ベースの音)と冒頭の音を主音の事前分布として加算する
#  ③ ドラムがクロマを汚染 → 和音推定が壊れる
#     → HPSS(メディアンフィルタ)で和声成分だけを使い、打撃成分はBPM検出に回す
#  ④ 曲全体をN等分してコード推定 → 参照がループを何周もしていると区間がコードをまたぐ
#     → クロマの自己相似で進行の周期を直接測り、区間の開始位置も総当たり探索する
# ========================================================
import os
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from shutil import which

import numpy as np
import soundfile as sf
from scipy import signal

# 解析はこのサンプリングレートに落として行う (精度を保ちつつ計算量を抑える)
ANALYSIS_SR = 22050
N_FFT = 4096
HOP = 512

PC_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Krumhansl-Schmuckler 調性プロファイル (各音がどれだけ「その調らしいか」の重み)
KS_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

# ダイアトニック和音 (度数, 品質サフィックス, 構成音インターバル)
DIATONIC_MAJOR = [(0, "", [0, 4, 7]), (2, "m", [0, 3, 7]), (4, "m", [0, 3, 7]),
                  (5, "", [0, 4, 7]), (7, "", [0, 4, 7]), (9, "m", [0, 3, 7]),
                  (11, "dim", [0, 3, 6]), (0, "maj7", [0, 4, 7, 11]),
                  (5, "maj7", [0, 4, 7, 11]), (7, "7", [0, 4, 7, 10]),
                  (9, "m7", [0, 3, 7, 10]), (2, "m7", [0, 3, 7, 10])]
DIATONIC_MINOR = [(0, "m", [0, 3, 7]), (2, "dim", [0, 3, 6]), (3, "", [0, 4, 7]),
                  (5, "m", [0, 3, 7]), (7, "m", [0, 3, 7]), (8, "", [0, 4, 7]),
                  (10, "", [0, 4, 7]), (0, "m7", [0, 3, 7, 10]),
                  (3, "maj7", [0, 4, 7, 11]), (7, "7", [0, 4, 7, 10]),
                  (8, "maj7", [0, 4, 7, 11]), (10, "7", [0, 4, 7, 10])]

W_BASS = 0.6           # 低域クロマ全体の「主音らしさ」の重み
W_HEAD = 0.7           # 冒頭のベース音の重み (ループ素材は主音から始まることが多い)
REPEAT_THRESHOLD = 0.88  # この値以上の自己相似があれば「反復している」と判断する


# ============================
# 解析結果
# ============================
@dataclass
class AudioProfile:
    """参照音源から読み取った特徴のまとめ"""
    path: str = ""
    duration: float = 0.0
    bpm: float = 90.0
    bpm_confidence: float = 0.0
    key: str = "C"
    scale: str = "major"
    key_confidence: float = 0.0
    chords: list = field(default_factory=list)
    centroid_hz: float = 0.0
    brightness: str = "neutral"    # dark / neutral / bright
    onset_rate: float = 0.0        # 1秒あたりのオンセット数
    density: float = 0.5           # 0..1
    rms_dbfs: float = -20.0
    stereo_width: float = 0.0      # 0=モノ 1=広い
    low_ratio: float = 0.0         # 低域(200Hz未満)のエネルギー比

    def summary(self):
        """GUIのログに1行で出す用の要約"""
        return (f"{self.key} {self.scale} / {self.bpm:.1f} BPM / "
                f"{'-'.join(self.chords)} / {self.brightness} / 密度 {self.density:.2f}")


def profile_to_dict(p):
    return asdict(p)


# ============================
# 音声の読み込み
# ============================
def load_audio(path, sr=ANALYSIS_SR, max_seconds=120.0, ffmpeg_path=None):
    """
    解析用にモノラル化・リサンプルして読み込む。
    戻り値: (モノラル波形, ステレオ幅, サンプリングレート)
    soundfile が読めない形式は ffmpeg 経由で WAV に変換してから読む。
    """
    try:
        x, in_sr = sf.read(path, always_2d=True)
    except Exception:
        exe = ffmpeg_path or which("ffmpeg")
        if not exe or not os.path.exists(exe):
            raise RuntimeError(f"{os.path.basename(path)} を読み込めませんでした。"
                               f"WAV/FLAC/OGG/MP3 に変換してから指定してください。")
        with tempfile.TemporaryDirectory() as td:
            tmp = os.path.join(td, "conv.wav")
            subprocess.run([exe, "-v", "quiet", "-y", "-i", path, tmp], check=True)
            x, in_sr = sf.read(tmp, always_2d=True)

    # ステレオ幅 = 左右の相関の低さ
    if x.shape[1] >= 2:
        l, r = x[:, 0], x[:, 1]
        denom = np.std(l) * np.std(r) + 1e-12
        corr = float(np.mean((l - l.mean()) * (r - r.mean())) / denom)
        width = float(np.clip(1.0 - corr, 0.0, 1.0))
    else:
        width = 0.0

    m = x.mean(axis=1)
    if len(m) > int(in_sr * max_seconds):
        m = m[: int(in_sr * max_seconds)]
    if in_sr != sr:
        g = np.gcd(int(in_sr), int(sr))
        m = signal.resample_poly(m, sr // g, int(in_sr) // g)
    return m.astype(np.float64), width, sr


# ============================
# 前処理 (STFT / HPSS)
# ============================
def _stft_mag(y, sr):
    f, t, Z = signal.stft(y, sr, nperseg=N_FFT, noverlap=N_FFT - HOP, window="hann")
    return f, t, np.abs(Z)


def hpss(S, k=17):
    """
    簡易 harmonic/percussive 分離 (メディアンフィルタ法)。
    時間方向のメディアン = 持続音(和声)、周波数方向のメディアン = 打撃音。
    ソフトマスクで分けて、和声側をクロマに、打撃側をオンセット検出に使う。
    """
    from scipy.ndimage import median_filter
    H = median_filter(S, size=(1, k), mode="nearest")
    P = median_filter(S, size=(k, 1), mode="nearest")
    H2, P2 = H ** 2, P ** 2
    d = H2 + P2 + 1e-12
    return S * (H2 / d), S * (P2 / d)


def onset_envelope(S):
    """半波整流したスペクトルフラックス (音の立ち上がりの強さの時系列)"""
    d = np.diff(np.log1p(S * 100.0), axis=1)
    env = np.concatenate([[0.0], np.maximum(d, 0.0).sum(axis=0)])
    env -= signal.medfilt(env, kernel_size=min(31, len(env) // 2 * 2 + 1))
    return np.maximum(env, 0.0)


# ============================
# BPM 推定
# ============================
def fold_tempo(bpm, lo=72.0, hi=144.0):
    """
    テンポのオクターブ誤り(2倍/半分)を実用レンジに畳む。
    152 と 76 は自己相関上ほぼ等価で原理的に判別できないため、レンジを決め打ちする。
    """
    if bpm <= 0:
        return lo
    while bpm >= hi:
        bpm /= 2.0
    while bpm < lo:
        bpm *= 2.0
    return bpm


def estimate_tempo(env, sr, bpm_range=(55.0, 190.0), prior_bpm=110.0, n_comb=4):
    """
    自己相関 + くし形スコア + テンポ事前分布で BPM を推定する。
    単純な自己相関のピークは 5:4 のような音楽的に無意味な周期にも立つため、
    「真の拍周期なら2倍・3倍・4倍のラグにもピークが立つはず」というくし形スコアで偽ピークを落とす。
    """
    fps = sr / HOP
    e = env - env.mean()
    ac = signal.correlate(e, e, mode="full")[len(e) - 1:]
    ac[0] = 0.0
    ac = ac / (np.max(np.abs(ac)) + 1e-12)

    lag_lo = max(1, int(round(60.0 * fps / bpm_range[1])))
    lag_hi = min(len(ac) - 1, int(round(60.0 * fps / bpm_range[0])))
    if lag_hi <= lag_lo:
        return prior_bpm, 0.0

    lags = np.arange(lag_lo, lag_hi + 1)
    bpms = 60.0 * fps / lags
    comb = np.zeros(len(lags))
    for m in range(1, n_comb + 1):
        idx = lags * m
        ok = idx < len(ac)
        comb[ok] += ac[idx[ok]] / m

    score = comb * np.exp(-0.5 * (np.log2(bpms / prior_bpm) / 0.9) ** 2)
    i = int(np.argmax(score))
    k = int(lags[i])

    # 放物線補間でラグを精密化する
    if 1 <= k < len(ac) - 1:
        a, b, c = ac[k - 1], ac[k], ac[k + 1]
        denom = a - 2 * b + c
        k_ref = k + (0.5 * (a - c) / denom) if abs(denom) > 1e-12 else k
    else:
        k_ref = k

    conf = float((score[i] - score.mean()) / (score.std() + 1e-12))
    return float(60.0 * fps / max(k_ref, 1e-9)), float(np.clip(conf / 6.0, 0.0, 1.0))


# ============================
# クロマ / 調性推定
# ============================
def chroma(S, freqs, fmin=80.0, fmax=3000.0):
    """
    (12, フレーム数) のクロマグラムを作る。
    対数圧縮してから積算する。パワー(S^2)のまま積むと低域の基音がすべてを支配し、
    和声の情報が潰れて調性推定が相対長短調に転びやすくなる。
    """
    band = (freqs >= fmin) & (freqs <= fmax)
    f = freqs[band]
    pc = np.round(12 * np.log2(np.maximum(f, 1e-9) / 440.0) + 69).astype(int) % 12
    A = np.log1p(S[band] * 50.0)

    out = np.zeros((12, A.shape[1]))
    for p in range(12):
        sel = pc == p
        if sel.any():
            out[p] = A[sel].sum(axis=0)
    return out / (out.max(axis=0, keepdims=True) + 1e-12)


def estimate_key(C, Cb, head_frames=None):
    """
    (キー名, 'major'|'minor', 信頼度) を返す。
    調性プロファイル相関に、低域クロマと冒頭の音による主音の事前分布を加えて曖昧さを潰す。
    """
    v = C.mean(axis=1)
    v = v - v.mean()

    b = Cb.mean(axis=1)
    b = b / (b.sum() + 1e-12)

    hf = head_frames or max(1, Cb.shape[1] // 12)
    h = Cb[:, :hf].mean(axis=1)
    h = h / (h.sum() + 1e-12)

    # 一様分布なら 0、特定の音が突出していれば正になる補正項
    prior = W_BASS * (b * 12.0 - 1.0) + W_HEAD * (h * 12.0 - 1.0)

    scored = []
    for mode, prof in (("major", KS_MAJOR), ("minor", KS_MINOR)):
        p = prof - prof.mean()
        for root in range(12):
            r = float(np.corrcoef(v, np.roll(p, root))[0, 1])
            scored.append((r + float(prior[root]), root, mode))
    scored.sort(reverse=True)

    top = scored[0]
    margin = top[0] - scored[1][0]
    return PC_NAMES[top[1]], top[2], float(np.clip(0.4 + margin * 1.5, 0.0, 1.0))


# ============================
# コード進行の推定
# ============================
def _chord_templates(key_pc, mode):
    """
    (記号, 正規化テンプレート, バイアス) のリスト。
    4和音は次元が多いぶん相関が出やすく何でも7thになってしまうので、軽く不利にする。
    """
    table = DIATONIC_MAJOR if mode == "major" else DIATONIC_MINOR
    out = []
    for deg, suffix, ivs in table:
        root = (key_pc + deg) % 12
        tpl = np.zeros(12)
        for iv in ivs:
            tpl[(root + iv) % 12] = 1.0
        tpl[root] += 0.5              # ルートを少し重く
        tpl -= tpl.mean()
        out.append((f"{PC_NAMES[root]}{suffix}",
                    tpl / (np.linalg.norm(tpl) + 1e-12),
                    -0.05 if len(ivs) > 3 else 0.0))
    return out


def _self_similarity(C, lag, min_overlap=0):
    """
    lag フレームずらしたクロマとの平均コサイン類似度。
    重なりが少ないラグは値が当てにならないため、最低限の重なりを要求する。
    """
    n = C.shape[1]
    if lag <= 0 or lag >= n or (n - lag) < min_overlap:
        return -1.0
    a, b = C[:, :-lag], C[:, lag:]
    num = (a * b).sum(axis=0)
    den = np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0) + 1e-12
    return float(np.mean(num / den))


def estimate_period(C, sr, bpm, beats_per_bar=4):
    """
    コード進行が一巡する長さ(秒)を、クロマの自己相似から推定する。
    BPMから小節を切るだけだと、テンポがオクターブ違いで検出された瞬間に区間が全部ずれる。
    参照が1周期しかない場合(ループ素材そのものを渡されたとき)は全体を1周期とみなす。
    """
    fps = sr / HOP
    dur = C.shape[1] / fps
    bar_s = 60.0 / max(bpm, 1e-6) * beats_per_bar

    best = (-1.0, None)
    for mult in (0.5, 1.0, 2.0):
        for bars in (2, 4, 8, 16):
            period = 60.0 / max(bpm * mult, 1e-6) * beats_per_bar * bars
            if period < 1.5 or period > dur * 0.9:
                continue
            lag = int(round(period * fps))
            s = _self_similarity(C, lag, min_overlap=max(int(2 * fps), lag // 2))
            if s > best[0]:
                best = (s, period)

    if best[1] is not None and best[0] >= REPEAT_THRESHOLD:
        return best[1], best[0]

    n_bars = max(1, int(round(dur / bar_s)))
    for cand in (16, 8, 4, 2, 1):
        if cand <= n_bars:
            return cand * bar_s, float(max(best[0], 0.0))
    return dur, 0.0


def estimate_chords(C, Cb, sr, bpm, key_pc, mode, n=4, beats_per_bar=4, onset_env=None):
    """
    進行の周期を n 等分し、各区間をダイアトニック和音テンプレートと照合する。
    区間の開始位置(グリッドのオフセット)も総当たりで探索する。
    これを省くとコード境界が半端な位置で切れ、進行が1区間ずれて出てくる。
    """
    cands = _chord_templates(key_pc, mode)
    bias = np.array([b for _, _, b in cands])
    fps = sr / HOP
    period, _ = estimate_period(C, sr, bpm, beats_per_bar)
    seg_frames = period * fps / n
    total_frames = C.shape[1]
    n_rep = max(1, int(total_frames / (seg_frames * n)))   # 参照が何周ぶんあるか

    mix = C + 0.6 * (Cb / (Cb.max(axis=0, keepdims=True) + 1e-12))
    inset = seg_frames * 0.15   # 区間の頭と尻を捨てる (隣のコードの滲みを避ける)

    # 残響の深い素材では、減衰中のフレームに前のコードが残り続けて進行が潰れる。
    # オンセット強度でフレームを重み付けし「和音が変わった瞬間」を優先する。
    if onset_env is not None and len(onset_env) >= total_frames:
        w_all = onset_env[:total_frames]
        w_all = 1.0 + 3.0 * (w_all / (np.percentile(w_all, 95) + 1e-12)).clip(0, 1)
    else:
        w_all = np.ones(total_frames)

    def score_at(a0):
        a, b = int(a0 + inset), int(a0 + seg_frames - inset)
        if b <= a or b > total_frames:
            return None
        w = w_all[a:b]
        seg = (mix[:, a:b] * w).sum(axis=1) / (w.sum() + 1e-12)
        seg = seg - seg.mean()
        seg = seg / (np.linalg.norm(seg) + 1e-12)
        return np.array([float(seg @ t) for _, t, _ in cands]) + bias

    best_total, best = -1e9, [PC_NAMES[key_pc] + ("m" if mode == "minor" else "")] * n
    for off_i in range(12):
        off = seg_frames * off_i / 12.0
        acc, ok = [], True
        for k in range(n):
            v, hit = np.zeros(len(cands)), 0
            for r in range(n_rep):
                s = score_at(off + (r * n + k) * seg_frames)
                if s is not None:
                    v += s
                    hit += 1
            if hit == 0:
                ok = False
                break
            acc.append(v / hit)
        if not ok:
            continue
        total = sum(float(a.max()) for a in acc)
        if total > best_total:
            best_total = total
            best = [cands[int(np.argmax(a))][0] for a in acc]
    return best


# ============================
# 解析の統合
# ============================
def analyze(path, n_chords=8, ffmpeg_path=None):
    """参照音源を解析して AudioProfile を返す"""
    y, width, sr = load_audio(path, ffmpeg_path=ffmpeg_path)
    if len(y) < sr:
        raise ValueError("参照音源が短すぎます (1秒以上必要です)")

    freqs, times, S = _stft_mag(y, sr)
    Sh, Sp = hpss(S)                       # 和声成分 / 打撃成分

    env_p = onset_envelope(Sp)             # 打撃側 = 拍の手がかり
    env_h = onset_envelope(Sh)             # 和声側 = コードが変わった瞬間
    bpm, bpm_conf = estimate_tempo(env_p, sr)
    bpm = fold_tempo(bpm)

    C = chroma(Sh, freqs)
    Cb = chroma(Sh, freqs, fmin=40.0, fmax=260.0)      # ベース帯のクロマ
    key, mode, key_conf = estimate_key(C, Cb)
    chords = estimate_chords(C, Cb, sr, bpm, PC_NAMES.index(key), mode, n_chords,
                             onset_env=env_h)

    Sp2 = S ** 2
    tot = Sp2.sum() + 1e-12
    centroid = float((Sp2.sum(axis=1) * freqs).sum() / tot)
    low_ratio = float(Sp2[freqs < 200].sum() / tot)

    # オンセット密度から「音数の詰まり具合」を求める
    peaks, _ = signal.find_peaks(env_p, height=env_p.mean() + env_p.std(),
                                 distance=int(0.06 * sr / HOP))
    dur = len(y) / sr
    onset_rate = len(peaks) / dur
    density = float(np.clip(onset_rate * 60.0 / max(bpm, 1e-6) / 2.0, 0.05, 1.0))

    return AudioProfile(
        path=os.path.basename(path), duration=round(dur, 3),
        bpm=round(bpm, 2), bpm_confidence=round(bpm_conf, 3),
        key=key, scale=mode, key_confidence=round(key_conf, 3),
        chords=chords,
        centroid_hz=round(centroid, 1),
        brightness="dark" if centroid < 900 else ("bright" if centroid > 2200 else "neutral"),
        onset_rate=round(onset_rate, 2), density=round(density, 3),
        rms_dbfs=round(float(20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-12)), 2),
        stereo_width=round(width, 3), low_ratio=round(low_ratio, 3),
    )
