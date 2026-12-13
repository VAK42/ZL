#ifndef MyAppName
  #error "AppName Must Be Provided By Workflow"
#endif
#ifndef MyAppVersion
  #error "AppVersion Must Be Provided By Workflow"
#endif
#define MyAppURL "https://github.com/cun0906-ops/Zalo-Software"
#define MyAppExeName "ZaloPro.exe"
[Setup]
SetupIconFile=..\server\static\adaFavicon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
AppId={{9C52E584-38A2-4D3B-BA61-73934BC7DE81}
AppName={#MyAppName}
AppVerName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=ADA Group
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\ZaloPro
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputBaseFilename=ZaloProSetup
OutputDir=..\dist
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=*.exe
[Tasks]
Name: "desktopicon"; Description: "Tạo Biểu Tượng Ngoài Màn Hình Desktop"; GroupDescription: "Tùy Chọn Bổ Sung:"
[Dirs]
Name: "{app}\data"; Flags: uninsneveruninstall
Name: "{app}\profiles"; Flags: uninsneveruninstall
[InstallDelete]
Type: files; Name: "{autoprograms}\ZaloPro.lnk"
Type: files; Name: "{autodesktop}\ZaloPro.lnk"
[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\{#MyAppExeName}"
Type: files; Name: "{app}\.env"
Type: files; Name: "{app}\error.log"
Type: dirifempty; Name: "{app}"
[Files]
Source: "..\dist\ZaloPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#if FileExists(AddBackslash(SourcePath) + "..\tmp\MicrosoftEdgeWebview2Setup.exe")
Source: "..\tmp\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsWebView2
#endif
[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
#if FileExists(AddBackslash(SourcePath) + "..\tmp\MicrosoftEdgeWebview2Setup.exe")
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Installing Microsoft Edge WebView2 Runtime..."; Flags: waituntilterminated; Check: NeedsWebView2
#endif
Filename: "{app}\{#MyAppExeName}"; Description: "Khởi Chạy {#MyAppName} Ngay Bây Giờ"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Flags: nowait skipifnotsilent
[Code]
function HasWebView2Key(RootKey: Integer): Boolean;
var
  Ver: String;
begin
  Result := RegQueryStringValue(RootKey, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Ver) and (Ver <> '') and (Ver <> '0.0.0.0');
end;
function NeedsWebView2: Boolean;
begin
  Result := not (HasWebView2Key(HKLM32) or HasWebView2Key(HKCU));
end;
procedure KillRunningApp;
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#MyAppExeName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(1200);
end;
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  KillRunningApp;
  Result := '';
end;
function InitializeUninstall(): Boolean;
begin
  KillRunningApp;
  Result := True;
end;
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    if MsgBox('Bạn Có Muốn Xóa Toàn Bộ Dữ Liệu Tài Khoản & Hồ Sơ Trình Duyệt Ko?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{app}\data'), True, True, True);
      DelTree(ExpandConstant('{app}\profiles'), True, True, True);
      DelTree(ExpandConstant('{app}\models'), True, True, True);
      RemoveDir(ExpandConstant('{app}'));
    end;
  end;
end;