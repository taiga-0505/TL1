# ========================================================
# 波均し - ビルド & インストーラー作成スクリプト
# ファイルの役割: 依存関係の準備 → PyInstaller で exe 化 → Inno Setup でインストーラー生成 を一気に行う
# ========================================================
#
# 使い方 (PowerShell をリポジトリ直下で開いて実行):
#     .\build_installer.ps1
#
# よく使うオプション:
#     .\build_installer.ps1 -Version 1.2.0     バージョンを指定する
#     .\build_installer.ps1 -SkipDeps          pip install を省略する (2回目以降が速い)
#     .\build_installer.ps1 -ExeOnly           exe だけ作ってインストーラーは作らない
#     .\build_installer.ps1 -Clean             build/dist を消してから作り直す
#     .\build_installer.ps1 -InnoSetupPath ... ISCC.exe の場所を直接指定する
# ========================================================
[CmdletBinding()]
param(
    [string]$Version = "1.1.0",
    [switch]$SkipDeps,
    [switch]$ExeOnly,
    [switch]$Clean,
    [string]$InnoSetupPath
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

# スクリプトの場所をリポジトリ直下とみなす (どこから実行しても動くように)
$Root = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $Root

$SpecFile     = Join-Path $Root "波均し.spec"
$IssFile      = Join-Path $Root "installer\波均し.iss"
$DistExe      = Join-Path $Root "dist\波均し.exe"
$OutputDir    = Join-Path $Root "installer\output"
$VenvDir      = Join-Path $Root "venv"

function Write-Step($msg) { Write-Host "`n=== $msg ===" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "  OK   $msg" -ForegroundColor Green }
function Write-Warn2($msg){ Write-Host "  !    $msg" -ForegroundColor Yellow }
function Fail($msg) {
    Write-Host "`n[エラー] $msg" -ForegroundColor Red
    exit 1
}

# ========================================================
# 1. 事前チェック
# ========================================================
Write-Step "事前チェック"

if (-not (Test-Path $SpecFile)) { Fail "波均し.spec が見つかりません。リポジトリ直下で実行してください。" }
if (-not (Test-Path $IssFile))  { Fail "installer\波均し.iss が見つかりません。" }
Write-Ok "ビルド定義ファイルを確認"

# --- Python の解決 (venv があれば優先して使う) ---
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (Test-Path $VenvPython) {
    $Python = $VenvPython
    Write-Ok "venv の Python を使用: $Python"
} else {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pyCmd) { Fail "Python が見つかりません。python.org から導入して PATH に通してください。" }
    $Python = $pyCmd.Source
    Write-Warn2 "venv が無いためシステムの Python を使用: $Python"
    Write-Warn2 "  (推奨: python -m venv venv を作ってから実行すると依存が混ざりません)"
}

$pyVer = & $Python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))"
$pyShort = [version](& $Python -c "import sys; print('%d.%d' % sys.version_info[:2])")
Write-Ok "Python $pyVer"

# --- 環境の相性を確認する ---
if ($pyShort -lt [version]"3.10") {
    Fail "Python $pyShort は古すぎます。3.10 以降を使用してください。"
}
if ($Python -like "*WindowsApps*") {
    Write-Warn2 "Microsoft Store 版の Python が使われています。"
    Write-Warn2 "  Store 版はファイルアクセスが仮想化されているため、PyInstaller が非対応としています。"
    Write-Warn2 "  そのままビルドを試しますが、失敗する場合は python.org 版を使ってください:"
    Write-Warn2 "      winget install -e --id Python.Python.3.12"
}

# --- 同梱する ffmpeg / ffprobe の確認 ---
foreach ($bin in @("src\bin\ffmpeg.exe", "src\bin\ffprobe.exe")) {
    if (-not (Test-Path (Join-Path $Root $bin))) {
        Fail "$bin がありません。exe に同梱する必要があります。"
    }
}
Write-Ok "ffmpeg / ffprobe を確認"

# --- Inno Setup (ISCC.exe) の探索 ---
function Find-InnoSetup {
    # 明示指定が最優先
    if ($InnoSetupPath) {
        if (Test-Path $InnoSetupPath) { return $InnoSetupPath }
        Fail "-InnoSetupPath に指定されたファイルがありません: $InnoSetupPath"
    }

    # 既定のインストール先
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 5\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 5\ISCC.exe"
    )
    foreach ($c in $candidates) {
        if ($c -and (Test-Path $c)) { return $c }
    }

    # レジストリのアンインストール情報からインストール先を引く
    $regKeys = @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1",
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1",
        "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
    )
    foreach ($k in $regKeys) {
        $loc = (Get-ItemProperty -Path $k -Name InstallLocation -ErrorAction SilentlyContinue).InstallLocation
        if ($loc) {
            $exe = Join-Path $loc "ISCC.exe"
            if (Test-Path $exe) { return $exe }
        }
    }

    # PATH に通っている場合
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    return $null
}

$ISCC = $null
if (-not $ExeOnly) {
    $ISCC = Find-InnoSetup
    if (-not $ISCC) {
        $hasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)
        $wingetHint = if ($hasWinget) {
            "  一番早い導入方法 (このPCで使えます):`n" +
            "      winget install -e --id JRSoftware.InnoSetup`n"
        } else {
            "  https://jrsoftware.org/isdl.php から入手してください。`n"
        }
        Fail @"
Inno Setup が見つかりません。インストーラーの生成にはこれが必要です。

$wingetHint
  導入後にこのウィンドウを閉じ、もう一度 build.bat を実行してください。
  (Ollama の自動ダウンロード機能を使うため 6.1 以降が必要です)

  別の場所に入れている場合は場所を直接指定できます:
      build.bat -InnoSetupPath "D:\Tools\Inno Setup 6\ISCC.exe"

  今は exe だけ作りたい場合:
      build.bat -ExeOnly
"@
    }
    Write-Ok "Inno Setup: $ISCC"
}

# ========================================================
# 2. 依存パッケージの準備
# ========================================================
if (-not $SkipDeps) {
    Write-Step "依存パッケージの導入"
    $depHint = @"

  Python $pyVer 向けのパッケージがまだ用意されていない可能性があります。
  少し前のバージョンで作り直すと解決することが多いです:

      py install 3.12                 (Python ランチャーで 3.12 を追加)
      py -3.12 -m venv venv
      build.bat

  py install が使えない場合:
      winget install -e --id Python.Python.3.12
"@

    & $Python -m pip install --upgrade pip --quiet
    & $Python -m pip install -r (Join-Path $Root "requirements.txt") --quiet
    if ($LASTEXITCODE -ne 0) { Fail ("requirements.txt の導入に失敗しました。" + $depHint) }
    & $Python -m pip install pyinstaller --quiet
    if ($LASTEXITCODE -ne 0) { Fail ("PyInstaller の導入に失敗しました。" + $depHint) }
    Write-Ok "依存パッケージを導入"
} else {
    Write-Step "依存パッケージの導入 (-SkipDeps によりスキップ)"
}

# --- 生成機能が実際に動くかを事前に確認する ---
Write-Step "音源生成モジュールの動作確認"
$checkScript = @'
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.getcwd(), "src"))
import loop_generator, llm_client
plan, src = llm_client.make_loop_plan("ビルド前の動作確認", bars=2, seed=1, use_llm=False)
audio, meta = loop_generator.render_loop(plan)
assert meta["seam"]["ok"], "ループ継ぎ目の検証に失敗しました"
print(f"OK loop={meta['loop_seconds']}s seam={meta['seam']['seam_percentile']}%")
'@
$checkScript | & $Python -
if ($LASTEXITCODE -ne 0) { Fail "音源生成モジュールが動作しません。ビルドを中止します。" }
Write-Ok "生成エンジンの動作を確認"

# ========================================================
# 3. PyInstaller で exe を作成
# ========================================================
Write-Step "exe のビルド (PyInstaller)"

if ($Clean) {
    foreach ($d in @("build", "dist")) {
        $p = Join-Path $Root $d
        if (Test-Path $p) { Remove-Item $p -Recurse -Force; Write-Ok "$d を削除" }
    }
}

# 数百MB を展開するため数分かかる
& $Python -m PyInstaller $SpecFile --noconfirm
if ($LASTEXITCODE -ne 0) { Fail "PyInstaller のビルドに失敗しました。" }
if (-not (Test-Path $DistExe)) { Fail "dist\波均し.exe が生成されませんでした。" }

$exeSize = [math]::Round((Get-Item $DistExe).Length / 1MB, 1)
Write-Ok "dist\波均し.exe を生成 ($exeSize MB)"

if ($ExeOnly) {
    Write-Host "`n-ExeOnly が指定されたためここで終了します。" -ForegroundColor Cyan
    Write-Host "  成果物: $DistExe"
    exit 0
}

# ========================================================
# 4. Inno Setup でインストーラーを作成
# ========================================================
Write-Step "インストーラーのビルド (Inno Setup)"

if (-not (Test-Path $OutputDir)) { New-Item -ItemType Directory -Path $OutputDir | Out-Null }

& $ISCC "/DMyAppVersion=$Version" $IssFile
if ($LASTEXITCODE -ne 0) { Fail "Inno Setup のビルドに失敗しました。" }

$setup = Get-ChildItem $OutputDir -Filter "*_Setup_$Version.exe" | Select-Object -First 1
if (-not $setup) { Fail "インストーラーが出力されませんでした。" }

$setupSize = [math]::Round($setup.Length / 1MB, 1)

Write-Host "`n=======================================================" -ForegroundColor Green
Write-Host "  ビルド完了" -ForegroundColor Green
Write-Host "=======================================================" -ForegroundColor Green
Write-Host "  バージョン    : $Version"
Write-Host "  exe           : $DistExe ($exeSize MB)"
Write-Host "  インストーラー: $($setup.FullName) ($setupSize MB)"
Write-Host ""
Write-Host "  配布前に確認しておくとよいこと:" -ForegroundColor Yellow
Write-Host "    1. インストーラーを実行して起動できるか"
Write-Host "    2. 音源生成ウィンドウで WAV が出力されるか (Ollama 無しでも動くこと)"
Write-Host "    3. アンインストールできるか"
Write-Host ""
