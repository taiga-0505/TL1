# ========================================================
# 波均し (音声処理コアモジュール)
# ファイルの役割: 音声ファイルの各種処理(ノーマライズ、カット、エフェクト適用など)を担う主要機能ブロック
# ========================================================
import os
from pydub import AudioSegment
import matplotlib.pyplot as plt
import numpy as np

# ============================
# メイン音声処理関数
# ============================
def process_audio(input_path, output_path, target_dbfs=-3.0, target_sample_rate=44100,
                  trim_mode="前後カット", output_format="wav", fade_duration_ms=50, mp3_bitrate="192",
                  silence_thresh=-40, min_silence_len=100, high_pass_freq=0,
                  normalize_mode="ピーク", target_lufs=-14.0, noise_gate_thresh=0, loop_mode="無し",
                  force_mono=True):
    """
    音声ファイルを読み込み、ノイズゲート、無音カット、フェード適用、ローカットフィルター、ノーマライズ、サンプリングレート変換を行う。

    force_mono: True で従来通りモノラルに統一する。
                生成したループBGMのようにステレオの広がりを保ちたい場合のみ False を指定する。
    """
    try:
        # 入力ファイルパスから音声を読み込み、AudioSegmentオブジェクトを生成
        audio = AudioSegment.from_file(input_path)

        # ノイズゲートの適用 (指定された閾値未満の区間を無音に置換し、バックグラウンドノイズを低減する)
        if noise_gate_thresh < 0:
            audio = _apply_noise_gate(audio, noise_gate_thresh)

        # 無音カット処理フラグ
        trimmed = False
        
        # trim_modeに応じた無音部分のカット処理
        if trim_mode != "無し":
            from pydub.silence import detect_nonsilent
            # 音声内の有音区間(無音ではない部分)を検出
            nonsilent_ranges = detect_nonsilent(audio, min_silence_len=min_silence_len, silence_thresh=silence_thresh)
            if nonsilent_ranges:
                # 最初の有音区間の開始位置と、最後の有音区間の終了位置を取得
                start_trim = nonsilent_ranges[0][0]
                end_trim = nonsilent_ranges[-1][1]
                
                # 指定されたモードに合わせて音声データをスライスしてカット
                if trim_mode == "前だけカット":
                    audio = audio[start_trim:]
                    trimmed = True
                elif trim_mode == "後ろだけカット":
                    audio = audio[:end_trim]
                    trimmed = True
                elif trim_mode == "前後カット":
                    audio = audio[start_trim:end_trim]
                    trimmed = True

        # フェードイン・フェードアウトの適用処理
        if fade_duration_ms > 0:
            # 音声の長さよりフェードが長い場合は、音声の半分までに制限してエラーを防ぐ
            max_fade = len(audio) // 2
            fade = min(fade_duration_ms, max_fade)
            if fade > 0:
                # カットモードに応じて、適切な場所にフェードイン・フェードアウトを適用
                if trim_mode in ("前だけカット", "前後カット", "無し"):
                    audio = audio.fade_in(fade)
                if trim_mode in ("後ろだけカット", "前後カット", "無し"):
                    audio = audio.fade_out(fade)

        # ローカットフィルターの適用 (指定された周波数以下の低音成分をカット)
        if high_pass_freq > 0:
            from pydub.effects import high_pass_filter
            audio = high_pass_filter(audio, high_pass_freq)

        # ループ化処理 (SE向けクロスフェード or BGM向け解析)
        if loop_mode == "SE向け(クロスフェード)":
            crossfade_duration = min(500, len(audio) // 4)
            if crossfade_duration > 0:
                half = len(audio) // 2
                part1 = audio[:half]
                part2 = audio[half:]
                # 前半と後半を入れ替え、中央をクロスフェードすることで両端がシームレスに繋がる波形にする
                audio = part2.append(part1, crossfade=crossfade_duration)

        elif loop_mode == "BGM向け(AI解析)":
            import tempfile
            import soundfile as sf
            import io
            
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name
            audio.export(tmp_path, format="wav")
            
            try:
                from pymusiclooper.core import MusicLooper
                looper = MusicLooper(tmp_path)
                pairs = looper.find_loop_pairs()
                if pairs:
                    best_pair = pairs[0]
                    # PyDubはms単位のため、正確なサンプル単位で切り出してクリックノイズを防ぐ
                    wav_buffer = io.BytesIO()
                    audio.export(wav_buffer, format="wav")
                    wav_buffer.seek(0)
                    data, rate = sf.read(wav_buffer)
                    
                    start_s = max(0, best_pair.loop_start)
                    end_s = min(len(data), best_pair.loop_end)
                    cropped = data[start_s:end_s]
                    
                    out_buffer = io.BytesIO()
                    sf.write(out_buffer, cropped, rate, format="WAV")
                    out_buffer.seek(0)
                    audio = AudioSegment.from_wav(out_buffer)
            except Exception as e:
                # 解析エラー時やインポートエラー時は元の波形を維持
                print(f"BGMループ解析エラー: {e}")
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)

        # ノーマライズ処理 (音量の正規化)
        if normalize_mode == "LUFS":
            # LUFS基準でのラウドネスノーマライズを適用
            audio = _normalize_lufs(audio, target_lufs)
        else:
            # ピークノーマライズ: 音声全体の最大ピークが目標値(target_dbfs)になるようゲインを調整
            change_in_dbfs = target_dbfs - audio.max_dBFS
            audio = audio.apply_gain(change_in_dbfs)

        # 出力用の音声フォーマットの統一 (16bit, サンプリングレート変換)
        final_audio = audio.set_sample_width(2).set_frame_rate(target_sample_rate)
        if force_mono:
            # SE・ボイスの一括処理では従来通りモノラルに統一する
            final_audio = final_audio.set_channels(1)

        # 音声のエクスポート (指定されたフォーマットで出力ファイルパスに保存)
        export_params = {}
        if output_format == "mp3":
            # MP3の場合はビットレートをパラメータに追加
            export_params["bitrate"] = f"{mp3_bitrate}k"
        
        # 最終的な音声ファイルを出力先に保存
        final_audio.export(output_path, format=output_format, **export_params)
        
        # 正常終了を返す
        return True, "Success"

    except Exception as e:
        # 例外発生時はエラーメッセージを返す
        return False, str(e)


# ============================
# LUFSノーマライズ処理 (内部関数)
# ============================
def _normalize_lufs(audio, target_lufs):
    """
    LUFSベースのラウドネスノーマライズを行う。
    pyloudnormを使用して、人間の聴覚に近い音量調整を実現する。
    """
    import soundfile as sf
    import pyloudnorm as pyln
    import io

    # AudioSegmentオブジェクトからWAV形式のバイナリデータ(bytes)へ変換し、numpy配列として読み込む
    wav_buffer = io.BytesIO()
    audio.export(wav_buffer, format="wav")
    wav_buffer.seek(0)
    data, rate = sf.read(wav_buffer)

    try:
        # 入力データの現在のラウドネス(LUFS)を測定
        meter = pyln.Meter(rate)
        current_loudness = meter.integrated_loudness(data)

        # 指定された目標ラウドネス(target_lufs)に合わせて音声データを正規化
        normalized_data = pyln.normalize.loudness(data, current_loudness, target_lufs)
    except ValueError:
        # 音声が短すぎる(0.4秒未満など)場合は測定エラーになるため、ピークノーマライズにフォールバック
        change_in_dbfs = -3.0 - audio.max_dBFS
        return audio.apply_gain(change_in_dbfs)

    # 正規化されたnumpy配列を再びWAV形式のバイナリデータに変換し、AudioSegmentオブジェクトに戻す
    out_buffer = io.BytesIO()
    sf.write(out_buffer, normalized_data, rate, format="WAV")
    out_buffer.seek(0)
    return AudioSegment.from_wav(out_buffer)


# ============================
# ノイズゲート適用処理 (内部関数)
# ============================
def _apply_noise_gate(audio, threshold_dbfs, chunk_ms=10):
    """
    簡易ノイズゲート。音声をchunk_ms単位に分割し、
    各チャンクの音量が閾値以下の場合は無音に置き換える。
    """
    chunks = []
    # 置き換え用の無音セグメントを生成
    silence = AudioSegment.silent(duration=chunk_ms, frame_rate=audio.frame_rate)
    
    # 音声データをchunk_msの単位(デフォルト10ms)で分割してループ処理
    for i in range(0, len(audio), chunk_ms):
        chunk = audio[i:i + chunk_ms]
        if chunk.dBFS < threshold_dbfs:
            # チャンクの音量が閾値以下の場合は、無音データに置き換えて追加
            chunks.append(silence)
        else:
            # 閾値より大きい場合はそのままのチャンクを追加
            chunks.append(chunk)
    
    # チャンクが存在しない場合は元の音声を返す
    if not chunks:
        return audio
    
    # 分割・置換したチャンクを全て結合して1つの音声に戻す
    result = chunks[0]
    for chunk in chunks[1:]:
        result += chunk
    return result


# ============================
# 波形比較画像生成処理
# ============================
def generate_comparison_image(input_path, output_path, output_image_path):
    """
    処理前後の波形画像を生成して並べて表示する (比較用)
    """
    try:
        # 処理前の元音声と、処理後の出力音声を読み込み
        in_audio = AudioSegment.from_file(input_path)
        out_audio = AudioSegment.from_file(output_path)
        
        # 音声データをサンプルの配列(numpy array)に変換
        in_samples = np.array(in_audio.get_array_of_samples())
        out_samples = np.array(out_audio.get_array_of_samples())
        
        # ステレオ音声の場合は描画軽量化のため片チャンネル(Lチャンネル)のみを抽出
        if in_audio.channels == 2:
            in_samples = in_samples[::2]
        if out_audio.channels == 2:
            out_samples = out_samples[::2]

        # 2段のグラフを持つ図(Figure)を作成
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, sharey=True)
        
        # 処理前の波形を上段(ax1)に描画
        ax1.plot(in_samples, color='gray', alpha=0.8)
        ax1.set_title("Input (Original)")
        ax1.set_ylabel("Amplitude")
        ax1.grid(True, alpha=0.3)

        # 処理後の波形を下段(ax2)に描画
        ax2.plot(out_samples, color='#1f77b4', alpha=0.9)
        ax2.set_title(f"Output (Normalized to -3dB)")
        ax2.set_xlabel("Sample Index")
        ax2.set_ylabel("Amplitude")
        ax2.grid(True, alpha=0.3)

        # グラフのレイアウトを調整し、指定されたパスに画像として保存
        plt.tight_layout()
        plt.savefig(output_image_path, dpi=100)
        plt.close()
        return True
    except Exception as e:
        # 例外発生時はコンソールにエラーを出力し、失敗を返す
        print(f"Error generating comparison: {e}")
        return False
