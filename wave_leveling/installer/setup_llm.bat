@echo off
REM ========================================================
REM 波均し - 音源生成用ローカルLLMモデルの取得
REM 音源生成機能で Ollama を使う場合に、推奨モデルをダウンロードします。
REM (実行しなくても、波均しは内蔵プリセットで音源を生成できます)
REM ========================================================
setlocal

set MODEL=qwen2.5:7b-instruct

echo.
echo ==========================================================
echo   波均し - 音源生成用モデルの取得
echo ==========================================================
echo.
echo   取得するモデル : %MODEL%
echo   ダウンロード量 : 約 4.7 GB
echo   必要なVRAM     : 8GB 以上を推奨
echo.
echo   ※ このモデルが無くても波均しは動作します
echo      (内蔵プリセットで音源を生成します)
echo.

where ollama >nul 2>&1
if errorlevel 1 (
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
        set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
    ) else (
        echo [エラー] Ollama が見つかりませんでした。
        echo.
        echo   https://ollama.com/download からインストールしてから
        echo   このファイルをもう一度実行してください。
        echo.
        pause
        exit /b 1
    )
) else (
    set "OLLAMA=ollama"
)

choice /C YN /M "モデルをダウンロードしますか"
if errorlevel 2 goto :cancelled

echo.
echo ダウンロードを開始します。回線速度によっては数十分かかります...
echo.
"%OLLAMA%" pull %MODEL%
if errorlevel 1 (
    echo.
    echo [エラー] モデルの取得に失敗しました。
    echo   Ollama が起動しているか、通信環境を確認してください。
    echo.
    pause
    exit /b 1
)

echo.
echo ==========================================================
echo   完了しました。
echo   波均しの「音源生成」画面で Ollama 接続OK と表示されます。
echo ==========================================================
echo.
pause
exit /b 0

:cancelled
echo.
echo 中止しました。必要になったらこのファイルを再実行してください。
echo.
pause
exit /b 0
