# ========================================================
# 波均し (メインエントリーポイント)
# ファイルの役割: アプリケーションの起動、環境設定、およびバッチ処理の制御を行う
# ========================================================
import os
import sys
from pydub import AudioSegment
import pydub.utils
from gui import AppGUI
from core_processor import process_audio

# ============================
# 実行環境とパスの初期化
# ============================
# 実行環境がPyInstallerでパッケージ化されたexeファイルとして実行されているかを確認
if getattr(sys, 'frozen', False):
    # PyInstaller環境: 解凍先の一時フォルダ(MEIPASS)をベースパスとする
    base_path = sys._MEIPASS
else:
    # 開発環境: このスクリプトファイルがあるディレクトリの親ディレクトリをベースパスとする
    base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 同梱したffmpegおよびffprobeの実行ファイルパスを設定
ffmpeg_path = os.path.join(base_path, "bin", "ffmpeg.exe")
ffprobe_path = os.path.join(base_path, "bin", "ffprobe.exe")

# pydubが同梱のffmpeg/ffprobeを使用するようにパスを上書き設定
if os.path.exists(ffmpeg_path):
    AudioSegment.converter = ffmpeg_path
if os.path.exists(ffprobe_path):
    pydub.utils.get_prober_name = lambda: ffprobe_path


# ============================
# バッチ処理実行ロジック
# ============================
def run_batch_processing(input_path_or_dir, output_dir, target_dbfs, trim_mode,
                         output_format, mp3_bitrate, fade_duration_ms, include_subfolders,
                         silence_thresh, min_silence_len, high_pass_freq,
                         normalize_mode, target_lufs, noise_gate_thresh, loop_mode,
                         log_callback, progress_callback, finish_callback):
    """
    指定されたディレクトリ内の全音声ファイル、または単一の音声ファイルを処理する。
    include_subfolders=True の場合、サブフォルダ内のファイルも再帰的に処理する。
    """
    # 出力先ディレクトリが存在しない場合は新規作成する
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # 処理対象とする音声ファイルの拡張子リスト
    valid_extensions = ('.wav', '.mp3', '.ogg', '.aac', '.m4a', '.flac')
    
    # 入力パスがファイルかディレクトリかに応じて処理対象ファイルをリストアップ
    if os.path.isfile(input_path_or_dir):
        # 単一ファイルの場合、拡張子チェックを行う
        if not input_path_or_dir.lower().endswith(valid_extensions):
            log_callback("エラー: サポートされていないファイル形式です。")
            finish_callback(None, None, output_dir)
            return
        # 処理対象リストとして (ベースディレクトリ, 相対パス) の形式で登録
        input_dir = os.path.dirname(input_path_or_dir)
        files = [(input_dir, os.path.basename(input_path_or_dir))]
        
    elif os.path.isdir(input_path_or_dir):
        input_dir = input_path_or_dir
        if include_subfolders:
            # サブフォルダを含める場合、os.walkで再帰的にファイルを走査
            files = []
            for root, dirs, filenames in os.walk(input_dir):
                for f in filenames:
                    if f.lower().endswith(valid_extensions):
                        # ベースディレクトリからの相対パスを取得してリストに追加
                        rel_path = os.path.relpath(os.path.join(root, f), input_dir)
                        files.append((input_dir, rel_path))
        else:
            # 指定ディレクトリ直下のファイルのみを処理対象とする
            files = [(input_dir, f) for f in os.listdir(input_dir) if f.lower().endswith(valid_extensions)]
    else:
        # パスが無効な場合はエラーを出力して終了
        log_callback("エラー: 無効な入力パスです。")
        finish_callback(None, None, output_dir)
        return

    # 総ファイル数の取得
    total_files = len(files)
    
    if total_files == 0:
        log_callback("処理対象のファイルが見つかりません。")
        finish_callback(None, None, output_dir)
        return

    # 最後に処理したファイルのパスを保持する変数 (波形比較などで使用)
    last_input = None
    last_output = None

    # 各音声ファイルの処理ループ
    for idx, (base_dir, rel_path) in enumerate(files, start=1):
        # 個別ファイルの絶対パスを構成
        input_path = os.path.join(base_dir, rel_path)
        
        # 出力ファイル名を構成 (元のファイル名の先頭に連番を付与、拡張子を指定フォーマットに変更)
        name, _ = os.path.splitext(os.path.basename(rel_path))
        out_filename = f"{idx:03d}_{name}.{output_format}"
        
        # サブフォルダ内のファイルの場合、出力先にも同じサブフォルダ構造を作成する
        if os.path.dirname(rel_path):
            sub_output_dir = os.path.join(output_dir, os.path.dirname(rel_path))
            if not os.path.exists(sub_output_dir):
                os.makedirs(sub_output_dir)
            output_path = os.path.join(sub_output_dir, out_filename)
        else:
            output_path = os.path.join(output_dir, out_filename)
        
        # 処理開始のログ出力
        log_callback(f"処理中: {rel_path} -> {out_filename}")
        
        # core_processor.py の process_audio関数を呼び出し、実際の音声処理を実行
        success, msg = process_audio(
            input_path, output_path,
            target_dbfs=target_dbfs,
            trim_mode=trim_mode,
            output_format=output_format,
            fade_duration_ms=fade_duration_ms,
            mp3_bitrate=mp3_bitrate,
            silence_thresh=silence_thresh,
            min_silence_len=min_silence_len,
            high_pass_freq=high_pass_freq,
            normalize_mode=normalize_mode,
            target_lufs=target_lufs,
            noise_gate_thresh=noise_gate_thresh,
            loop_mode=loop_mode,
        )
        
        # 処理結果に応じたログ出力と状態の更新
        if not success:
            log_callback(f"エラー ({rel_path}): {msg}")
        else:
            last_input = input_path
            last_output = output_path
            
        # GUI側のプログレスバーを更新するためのコールバック呼び出し
        progress_callback(idx / total_files)

    # 全ファイルの処理が完了した後、完了処理のコールバックを呼び出し
    finish_callback(last_input, last_output, output_dir)


# ============================
# ループ音源生成の実行ロジック
# ============================
def _unique_path(output_dir, base_name, ext):
    """既存ファイルを上書きしないよう、必要に応じて連番を付けたパスを返す"""
    path = os.path.join(output_dir, f"{base_name}.{ext}")
    n = 2
    while os.path.exists(path):
        path = os.path.join(output_dir, f"{base_name}_{n:02d}.{ext}")
        n += 1
    return path



def run_loop_generation(prompt, output_dir, kind="BGM(ループ)", bars=8, seed=None,
                        ref_path="", match_level="full", use_llm=True,
                        apply_normalize=True, norm_params=None,
                        log_callback=print, progress_callback=None, finish_callback=None):
    """
    ローカルLLM(または内蔵プリセット)が作った設計図から、継ぎ目のないループ音源を生成する。

    apply_normalize=True の場合は生成後に既存の process_audio() を通し、
    アプリ全体で音量基準と出力フォーマットを揃える。
    ただし無音カット・フェード・ループ化処理はループを壊すため必ず無効化して呼び出す。
    """
    import tempfile
    import soundfile as sf

    # 重いモジュールは生成時に初めて読み込む (アプリの起動を遅くしないため)
    import loop_generator
    import llm_client

    def _progress(v):
        if progress_callback:
            progress_callback(v)

    def _finish(path, meta):
        if finish_callback:
            finish_callback(path, meta)

    try:
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        norm_params = norm_params or {}
        _progress(0.05)

        # --- 設計図の作成 ---
        if kind == "効果音":
            plan, source = llm_client.make_sfx_plan(prompt, use_llm=use_llm, log=log_callback)
            log_callback(f"設計図の作成元: {'ローカルLLM' if source == 'llm' else '内蔵プリセット'}")
            _progress(0.35)
            audio, meta = loop_generator.render_sfx(
                plan, seed=llm_client.seed_from(prompt or "", seed))
            base_name = plan.name

        else:
            if ref_path and os.path.exists(ref_path):
                # 参照音源からキー・BPM・コード進行を読み取る
                import loop_analyzer
                log_callback("参照音源を解析中...")
                profile = loop_analyzer.analyze(
                    ref_path, n_chords=bars,
                    ffmpeg_path=ffmpeg_path if os.path.exists(ffmpeg_path) else None)
                log_callback(f"解析結果: {profile.summary()}")
                _progress(0.25)
                plan, source = llm_client.make_matched_plan(
                    profile, prompt=prompt, bars=bars, seed=seed,
                    use_llm=use_llm, match=match_level, log=log_callback)
            else:
                plan, source = llm_client.make_loop_plan(
                    prompt, bars=bars, seed=seed, use_llm=use_llm, log=log_callback)

            log_callback(f"設計図の作成元: {'ローカルLLM' if source == 'llm' else '内蔵プリセット'}")
            log_callback(f"{plan.key} {plan.scale} / {plan.bpm:.1f} BPM / "
                         f"{plan.bars}小節 / {'-'.join(plan.chords)}")
            _progress(0.4)
            audio, meta = loop_generator.render_loop(plan)
            base_name = plan.title

        _progress(0.75)

        # --- 一時WAVへ書き出し ---
        safe_name = "".join(c for c in str(base_name) if c not in '\\/:*?"<>|').strip() or "loop"
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name
        sf.write(tmp_path, audio, meta["sample_rate"], subtype="PCM_24")

        try:
            out_format = norm_params.get("output_format", "wav")
            output_path = _unique_path(output_dir, safe_name, out_format)

            if apply_normalize:
                # 既存の処理パイプラインへ。カット系はループを壊すので強制的に無効化する
                success, msg = process_audio(
                    tmp_path, output_path,
                    target_dbfs=norm_params.get("target_dbfs", -3.0),
                    trim_mode="無し",
                    output_format=out_format,
                    fade_duration_ms=0,
                    mp3_bitrate=norm_params.get("mp3_bitrate", "192"),
                    high_pass_freq=0,
                    normalize_mode=norm_params.get("normalize_mode", "ピーク"),
                    target_lufs=norm_params.get("target_lufs", -14.0),
                    noise_gate_thresh=0,
                    loop_mode="無し",
                    force_mono=False,   # ループBGMのステレオ感を保つ
                )
                if not success:
                    log_callback(f"ノーマライズに失敗しました: {msg}")
                    _finish(None, meta)
                    return
            else:
                # 生成側で正規化済みなので、そのまま出力形式に変換するだけ
                seg = AudioSegment.from_wav(tmp_path)
                params = {"bitrate": f"{norm_params.get('mp3_bitrate', '192')}k"} \
                    if out_format == "mp3" else {}
                seg.export(output_path, format=out_format, **params)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

        _progress(1.0)
        seam = meta.get("seam")
        if seam:
            verdict = "OK (継ぎ目は通常の波形変化に埋もれています)" if seam["ok"] else "要確認"
            log_callback(f"ループ継ぎ目の検証: {seam['seam_percentile']}% → {verdict}")
        log_callback(f"生成完了: {os.path.basename(output_path)}")
        _finish(output_path, meta)

    except Exception as e:
        log_callback(f"生成エラー: {e}")
        _finish(None, None)


# ============================
# アプリケーション起動
# ============================
if __name__ == "__main__":
    # GUIアプリケーションのインスタンスを生成し、各処理関数をコールバックとして渡す
    app = AppGUI(process_callback=run_batch_processing,
                 generate_callback=run_loop_generation)
    # イベントループを開始してウィンドウを表示
    app.mainloop()
