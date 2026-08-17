; ========================================================
; 波均し - Inno Setup インストーラー定義
; ファイルの役割: exe・付属ファイルの配置、ショートカット、任意コンポーネント(Ollama)の導入を定義する
; ========================================================
; 必要環境: Inno Setup 6.1 以降 (Ollama の自動ダウンロードに CreateDownloadPage を使うため)
; ビルド方法: リポジトリ直下で build_installer.ps1 を実行する
;             (PyInstaller → ISCC の順に自動で走ります)
; ========================================================

; バージョンは build_installer.ps1 から /DMyAppVersion=... で上書きできる
#ifndef MyAppVersion
  #define MyAppVersion "1.1.0"
#endif

#define MyAppName "波均し"
#define MyAppNameEn "Naminarashi"
#define MyAppPublisher "波均し"
#define MyAppExeName "波均し.exe"
#define MyAppURL "https://ollama.com/download"

; ビルド成果物とリソースの場所 (このファイルから見た相対パス)
#define SrcExe "..\dist\" + MyAppExeName
#define SrcIcon "..\icon.ico"

[Setup]
AppId={{8E1C4F7A-2B93-4D65-9C10-5F3A7B6E2D48}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppSupportURL={#MyAppURL}
VersionInfoVersion={#MyAppVersion}

; 管理者権限を要求せず、既定でユーザー領域へインストールする。
; アプリは settings.json を実行ファイルの隣に書こうとするため、書き込める場所に入れるのが望ましい。
; (Program Files に入れた場合も %APPDATA% へ自動退避するので動作はする)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes

; 出力設定
OutputDir=output
OutputBaseFilename={#MyAppNameEn}_Setup_{#MyAppVersion}
SetupIconFile={#SrcIcon}
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}

; ffmpeg を同梱しているため展開後は数百MB。圧縮は強めにかける
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64

; 空き容量の目安 (ワンファイルexeは起動時に一時展開するため多めに見ておく)
ExtraDiskSpaceRequired=1073741824

[Languages]
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"

[Types]
Name: "full";    Description: "すべてインストール"
Name: "compact"; Description: "本体のみ"
Name: "custom";  Description: "カスタム"; Flags: iscustom

[Components]
Name: "main"; Description: "波均し 本体"; Types: full compact custom; Flags: fixed
Name: "ollama"; Description: "ローカルLLM (Ollama) も導入する ※音源生成の表現力が上がります"; Types: full

[Tasks]
Name: "desktopicon"; Description: "デスクトップにショートカットを作成する"; GroupDescription: "追加のアイコン:"

[Files]
Source: "{#SrcExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "setup_llm.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\波均し_技術ドキュメント.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} をアンインストール"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; --- Ollama 本体のインストール (選択済み かつ 未導入 かつ ダウンロード成功時のみ) ---
Filename: "{tmp}\OllamaSetup.exe"; Parameters: "/SILENT"; \
  StatusMsg: "Ollama をインストールしています..."; \
  Check: ShouldRunOllamaSetup; Flags: waituntilterminated

; --- 推奨モデルの取得 (約4.7GB あるため既定はオフ) ---
Filename: "{app}\setup_llm.bat"; \
  Description: "音源生成用モデル (qwen2.5:7b-instruct / 約4.7GB) を今すぐ取得する"; \
  Flags: postinstall shellexec skipifsilent unchecked; Components: ollama

; --- 本体の起動 ---
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} を起動する"; \
  Flags: nowait postinstall skipifsilent

[UninstallDelete]
; アプリが生成した設定ファイルを消す (Ollama 本体とモデルは残す)
Type: files; Name: "{app}\settings.json"
Type: filesandordirs; Name: "{userappdata}\{#MyAppName}"

[Code]
var
  DownloadPage: TDownloadWizardPage;
  OllamaReady: Boolean;   { OllamaSetup.exe の取得に成功したか }

{ ---------------------------------------------------------
  Ollama が既に導入されているかを調べる
  Windows 版 Ollama の既定は %LOCALAPPDATA%\Programs\Ollama
  --------------------------------------------------------- }
function IsOllamaInstalled(): Boolean;
begin
  Result :=
    FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe')) or
    FileExists(ExpandConstant('{sd}\Program Files\Ollama\ollama.exe')) or
    FileExists(ExpandConstant('{sd}\Program Files (x86)\Ollama\ollama.exe'));
end;

{ Ollama を取りに行く必要があるか (選択済み かつ 未導入) }
function NeedsOllamaDownload(): Boolean;
begin
  Result := WizardIsComponentSelected('ollama') and (not IsOllamaInstalled());
end;

{ [Run] から呼ばれる。ダウンロードに成功したときだけ実行する }
function ShouldRunOllamaSetup(): Boolean;
begin
  Result := NeedsOllamaDownload() and OllamaReady;
end;

function OnDownloadProgress(const Url, FileName: String;
                            const Progress, ProgressMax: Int64): Boolean;
begin
  if ProgressMax > 0 then
    Log(Format('Ollama ダウンロード中: %d / %d バイト', [Progress, ProgressMax]));
  Result := True;
end;

procedure InitializeWizard;
begin
  OllamaReady := False;
  DownloadPage := CreateDownloadPage(
    'ローカルLLM (Ollama) の取得',
    '音源生成で使う Ollama のインストーラーをダウンロードしています。',
    @OnDownloadProgress);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;

  if CurPageID <> wpReady then
    Exit;

  if not NeedsOllamaDownload() then
    Exit;

  { インストール開始の直前に Ollama のインストーラーを取得する }
  DownloadPage.Clear;
  DownloadPage.Add('https://ollama.com/download/OllamaSetup.exe', 'OllamaSetup.exe', '');
  DownloadPage.Show;
  try
    try
      DownloadPage.Download;
      OllamaReady := True;
    except
      { 取得に失敗しても本体の導入は続けられるようにする。
        波均しは Ollama が無くても内蔵プリセットで音源を生成できるため。 }
      OllamaReady := False;
      if MsgBox('Ollama のダウンロードに失敗しました。' + #13#10 + #13#10 +
                GetExceptionMessage + #13#10 + #13#10 +
                'Ollama なしでインストールを続けますか?' + #13#10 +
                '(波均しは内蔵プリセットで音源生成できます。' + #13#10 +
                ' 後から https://ollama.com/download で導入することもできます)',
                mbError, MB_YESNO) = IDYES then
        Result := True
      else
        Result := False;
    end;
  finally
    DownloadPage.Hide;
  end;
end;

{ 導入完了メッセージに、LLM まわりの案内を足す }
function UpdateReadyMemo(const Space, NewLine, MemoUserInfoInfo, MemoDirInfo,
  MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
var
  S: String;
begin
  S := '';
  if MemoDirInfo <> '' then S := S + MemoDirInfo + NewLine + NewLine;
  if MemoTypeInfo <> '' then S := S + MemoTypeInfo + NewLine + NewLine;
  if MemoComponentsInfo <> '' then S := S + MemoComponentsInfo + NewLine + NewLine;
  if MemoTasksInfo <> '' then S := S + MemoTasksInfo + NewLine + NewLine;

  if WizardIsComponentSelected('ollama') then
  begin
    if IsOllamaInstalled() then
      S := S + 'ローカルLLM:' + NewLine + Space +
           'Ollama は導入済みのため、追加のダウンロードは行いません。' + NewLine
    else
      S := S + 'ローカルLLM:' + NewLine + Space +
           'Ollama のインストーラー (約1GB) をダウンロードして実行します。' + NewLine;
  end
  else
    S := S + 'ローカルLLM:' + NewLine + Space +
         '導入しません (内蔵プリセットで音源生成できます)。' + NewLine;

  Result := S;
end;
