import sounddevice as sd
import threading
from pydub import AudioSegment
import numpy as np


class AudioPlayer:
    """
    GUIをブロックせずに別スレッドで音源をループ再生するためのクラス。

    再生ごとに通し番号 (token) を振り、古いスレッドが後片付けで
    新しい再生の状態を消してしまわないようにする。
    これがないと、停止ボタンを押しても playing が False のままになり、
    「停止のはずが再生し直される」状態になる。
    """

    def __init__(self, on_error=None):
        self.playing = False
        self.on_error = on_error          # 再生失敗を知らせるコールバック (任意)
        self._play_thread = None
        self._token = 0
        self._lock = threading.Lock()

    def play_loop(self, file_path):
        """指定されたファイルをループ再生する"""
        self.stop()
        with self._lock:
            self._token += 1
            token = self._token
            self.playing = True
        self._play_thread = threading.Thread(
            target=self._play_loop_task, args=(file_path, token), daemon=True)
        self._play_thread.start()

    def stop(self):
        """再生を停止する"""
        with self._lock:
            self.playing = False
            self._token += 1   # 走っているスレッドを無効化する
        try:
            sd.stop()
        except Exception:
            pass

    def _is_current(self, token):
        """自分がまだ最新の再生かどうか"""
        with self._lock:
            return self.playing and token == self._token

    def _play_loop_task(self, file_path, token):
        try:
            # pydubを使って読み込むことで、mp3やflacなど全フォーマットに対応
            audio = AudioSegment.from_file(file_path)

            # numpy配列に変換
            samples = np.array(audio.get_array_of_samples())

            # ステレオの場合は2次元配列にリシェイプ
            if audio.channels == 2:
                samples = samples.reshape((-1, 2))

            fs = audio.frame_rate

            # ループ再生
            while self._is_current(token):
                sd.play(samples, fs)
                # 再生が完了するか、sd.stop() が呼ばれるまで待機
                sd.wait()

        except Exception as e:
            # print では GUI から見えないので、コールバックがあれば通知する
            if self.on_error:
                try:
                    self.on_error(f"再生エラー: {e}")
                except Exception:
                    pass
            else:
                print(f"Audio playback error: {e}")
        finally:
            # 自分が最新の再生のときだけ状態を落とす
            with self._lock:
                if token == self._token:
                    self.playing = False
