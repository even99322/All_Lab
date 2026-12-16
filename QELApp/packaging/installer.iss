; 量子工程平台（桌面版）Windows 安裝程式。
;   pyinstaller --noconfirm packaging\qelapp.spec
;   iscc /DAppVersion=0.1.0 packaging\installer.iss   →  dist\QELApp_v0.1.0_windows-setup.exe
; 裝在使用者資料夾（%LOCALAPPDATA%\Programs\QELApp），不需要管理員。
; 程式內更新：下載新的安裝程式後用 /SILENT /SUPPRESSMSGBOXES /NORESTART /RELAUNCH=1 執行，裝完自己重開。
; 0.2.2：開始換檔案前先等程式結束（程式持有 mutex CCUQEL.QELApp.Running），再把還在跑、從安裝資料夾執行的
;        程式（QELApp.exe、QtWebEngineProcess.exe）結束掉。以前程式還沒完全關掉就刪 _internal，檔案被鎖住換不完，
;        留下一半的檔案 →「Failed to start embedded python interpreter」。
#ifndef AppVersion
  #define AppVersion "0.0"
#endif

[Setup]
AppId={{8B1F6C3A-2D47-4E9B-A5C1-7F0E3D9B2A64}
AppName=量子工程平台
AppVersion={#AppVersion}
AppVerName=量子工程平台 {#AppVersion}
AppPublisher=CCU QEL
DefaultDirName={localappdata}\Programs\QELApp
DefaultGroupName=量子工程平台
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=QELApp_v{#AppVersion}_windows-setup
VersionInfoVersion={#AppVersion}
VersionInfoCompany=CCU QEL
VersionInfoDescription=量子工程平台 安裝程式
VersionInfoProductName=量子工程平台
VersionInfoProductTextVersion={#AppVersion}
UninstallDisplayIcon={app}\QELApp.exe
SetupIconFile=qelapp.ico
UninstallDisplayName=量子工程平台
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "在桌面建立捷徑"; GroupDescription: "捷徑："
Name: "autostart"; Description: "開機後自動在系統匣執行（量測結束通知；背景監控網路與 HFSS——實驗室網路要求）"; GroupDescription: "其他："

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\QELApp\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; AppUserModelID 跟程式裡的一樣（qelapp/__init__.py WIN_APP_ID）：釘選到工作列後更新也不會失效
Name: "{group}\量子工程平台"; Filename: "{app}\QELApp.exe"; AppUserModelID: "CCUQEL.QELApp"
Name: "{group}\解除安裝 量子工程平台"; Filename: "{uninstallexe}"
Name: "{autodesktop}\量子工程平台"; Filename: "{app}\QELApp.exe"; Tasks: desktopicon; AppUserModelID: "CCUQEL.QELApp"
Name: "{userstartup}\量子工程平台"; Filename: "{app}\QELApp.exe"; Parameters: "--minimized"; Tasks: autostart; AppUserModelID: "CCUQEL.QELApp"

[Run]
Filename: "{app}\QELApp.exe"; Description: "開啟量子工程平台"; Flags: nowait postinstall skipifsilent
; 程式內更新（/RELAUNCH=1）：安靜安裝完自己重開
Filename: "{app}\QELApp.exe"; Flags: nowait; Check: WantRelaunch

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  I, Code: Integer;
  Dir: String;
begin
  Result := '';
  for I := 1 to 60 do
  begin
    if not CheckForMutexes('CCUQEL.QELApp.Running') then
      Break;
    Sleep(500);
  end;
  Dir := ExpandConstant('{app}');
  if DirExists(Dir) then
  begin
    Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -ExecutionPolicy Bypass -Command "$d=''' + Dir + '''; ' +
      'Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($d, [StringComparison]::OrdinalIgnoreCase) } | ' +
      'Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 800"',
      '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;

function WantRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
