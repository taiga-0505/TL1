# 波均し - ビルドと配布

インストーラーを作るのに必要な手順をまとめています。

## 必要なもの

| ソフト | 用途 | 入手先 |
|---|---|---|
| Python 3.10 以降 | ビルド実行 | https://www.python.org/ |
| Inno Setup 6.1 以降 | インストーラー生成 | https://jrsoftware.org/isdl.php |

Inno Setup は winget が一番早く入ります。

```powershell
winget install -e --id JRSoftware.InnoSetup
```

> [!IMPORTANT]
> Inno Setup は **6.1 以降** が必要です。Ollama の自動ダウンロードに `CreateDownloadPage` を使っているためです。

> [!WARNING]
> **Microsoft Store 版の Python は避けてください。**
> ファイルアクセスが仮想化されているため PyInstaller が非対応としており、
> ビルドに失敗することがあります。`python.exe` のパスに `WindowsApps` が
> 含まれていれば Store 版です。python.org 版か winget 版を使ってください。
>
> ```powershell
> winget install -e --id Python.Python.3.12
> ```

### Python のバージョンについて

依存パッケージ (numba / librosa / scipy / PyInstaller など) は比較的新しい Python にも
対応していますが、リリース直後の Python ではビルド済みパッケージが未公開のことがあります。
`pip install` で失敗した場合は、一つ前のバージョンで仮想環境を作り直してください。

```powershell
py install 3.12          # Python ランチャーで 3.12 を追加する
py -3.12 -m venv venv
build.bat                # venv があれば自動的にそちらが使われる
```

`py install` が使えない環境では winget を使ってください。

## ビルド手順

リポジトリ直下の **`build.bat` をダブルクリック** するだけです。

```
build.bat
```

成果物は次の場所に出ます。

```
dist\波均し.exe                                  ← 単体で動く実行ファイル
installer\output\Naminarashi_Setup_1.1.0.exe    ← 配布用インストーラー
```

初回は仮想環境を作っておくと、システムの Python に依存が混ざりません。

```powershell
python -m venv venv
```

`venv` があればビルドスクリプトが自動的にそちらを使います。

### よく使うオプション

```
build.bat -Version 1.2.0   :: バージョンを指定
build.bat -SkipDeps        :: pip install を省略 (2回目以降が速い)
build.bat -ExeOnly         :: exe だけ作る (Inno Setup が無くても動く)
build.bat -Clean           :: build/dist を消してから作り直す
build.bat -InnoSetupPath "D:\Tools\Inno Setup 6\ISCC.exe"
                           :: ISCC.exe の場所を直接指定する
```

Inno Setup は既定のインストール先・レジストリ・PATH の順に自動探索します。
見つからない場合のみ `-InnoSetupPath` を使ってください。

### PowerShell から直接実行したい場合

Windows は既定で `.ps1` の実行を禁止しているため、そのまま
`.\build_installer.ps1` を叩くと次のエラーになります。

```
このシステムではスクリプトの実行が無効になっているため、
ファイル build_installer.ps1 を読み込むことができません。
```

`build.bat` はこれを回避するためのラッパーです。PowerShell から直接動かしたい場合は
次のいずれかを使ってください。

```powershell
# その場かぎりで許可する (推奨。システム設定を変えません)
powershell -ExecutionPolicy Bypass -File .\build_installer.ps1

# 今開いているウィンドウの中だけ許可する
Set-ExecutionPolicy -Scope Process Bypass
.\build_installer.ps1

# 自分のユーザーに対して恒久的に許可する (管理者権限は不要)
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\build_installer.ps1
```

> [!NOTE]
> `.\` が必要な点にも注意してください。PowerShell は安全のため、
> カレントディレクトリのコマンドをパス指定なしでは実行しません。

ビルドスクリプトは PyInstaller を回す前に音源生成モジュールを実際に動かし、
ループの継ぎ目検証まで通ることを確認します。ここで落ちた場合はビルドを中止します。

## インストーラーの構成

| 項目 | 内容 |
|---|---|
| インストール先 | 既定は `%LOCALAPPDATA%\Programs\波均し` (管理者権限なし) |
| 権限 | 不要。ユーザーが希望すれば全ユーザー向けも選択可能 |
| コンポーネント | 本体 (必須) / ローカルLLM (Ollama) (任意) |
| ショートカット | スタートメニュー、デスクトップ (任意) |

### ローカルLLM (Ollama) の扱い

LLM 本体を同梱すると数GBになるため、**任意コンポーネント**として扱っています。

1. インストール時に「ローカルLLM (Ollama) も導入する」を選ぶと、
   公式サイトから `OllamaSetup.exe` をダウンロードしてサイレントインストールします
2. 既に Ollama が入っている場合はダウンロードをスキップします
3. ダウンロードに失敗しても、確認のうえ**本体のインストールは続行できます**
4. 推奨モデル (約4.7GB) の取得は完了画面のチェック (既定オフ) か、
   後から `setup_llm.bat` を実行して行います

Ollama が無くても音源生成機能は動作します (内蔵プリセットにフォールバックします)。

## 配布前の確認項目

- [ ] インストーラーを実行してアプリが起動する
- [ ] 一括ノーマライズが従来通り動く
- [ ] 音源生成ウィンドウで WAV が出力される (**Ollama を入れていない状態でも**)
- [ ] 生成した音源をループ再生して継ぎ目が聞こえない
- [ ] 設定がアプリ終了後に保存される
- [ ] アンインストールできる

> [!NOTE]
> 3つめは特に重要です。配布先の大半には Ollama が入っていないため、
> 「LLM 無しの状態」が実質的な既定の動作になります。

## ファイルの文字コード (触るときの注意)

Windows のツールはそれぞれ設定ファイルの読み方が違うため、**エンコーディングを変えると壊れます**。

| ファイル | 文字コード | 理由 |
|---|---|---|
| `build.bat` | **ASCII のみ** | cmd.exe はバッチをコンソールのコードページ (日本語環境では CP932) で読む。UTF-8 の日本語を書くと化けたうえ、コマンドとして実行されてしまう |
| `installer/setup_llm.bat` | **CP932 (Shift-JIS)** | 同上。日本語メッセージを出すため CP932 で保存している |
| `build_installer.ps1` | **UTF-8 (BOM 付き)** | Windows PowerShell 5.1 は BOM の無い UTF-8 を ANSI として読む |
| `installer/波均し.iss` | **UTF-8 (BOM 付き)** | Inno Setup は BOM が無いと ANSI として読む |
| `src/*.py` | UTF-8 (BOM なし) | Python 3 の既定 |

> [!WARNING]
> エディタの「UTF-8 で保存」を安易にかけないでください。特に `.bat` の 2 つは
> UTF-8 にすると日本語コメント行がコマンドとして実行され、意味不明なエラーが出ます。

## 既知の注意点

**exe のサイズが大きい**
ffmpeg と ffprobe だけで約200MB、librosa / numba / scipy を含めると
実行ファイルは数百MBになります。ワンファイル形式のため、起動のたびに
一時フォルダへ展開されて初回起動が遅くなります。
起動を速くしたい場合は `波均し.spec` をワンフォルダ形式に変更してください
(`EXE(...)` から `a.binaries, a.datas` を外し、`COLLECT(...)` を追加する)。

**コード署名**
署名していない exe は SmartScreen の警告が出ます。配布規模が大きくなったら
コードサイニング証明書の導入を検討してください。`build_installer.ps1` の
Inno Setup 実行部に `/S` オプションを足せば署名処理を挟めます。
