; Inno Setup script for the Windows installer.
;   iscc /DAppVersion=0.1.0 packaging\installer.iss
; Installs for the current user only, so no administrator prompt.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{7A0C2B9E-5D1F-4C3A-9E2B-6F1D8A4C3B21}
AppName=Prompt DLP
AppVersion={#AppVersion}
AppPublisher=Amit Chatriki
AppPublisherURL=https://github.com/AmithChatriki/prompt-dlp
DefaultDirName={localappdata}\Programs\Prompt DLP
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
; A fixed name, so the README can link to the latest release's installer directly.
OutputBaseFilename=PromptDLP-Setup
SetupIconFile=prompt-dlp.ico
UninstallDisplayIcon={app}\prompt-dlp.exe
UninstallDisplayName=Prompt DLP
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "autostart"; Description: "Start Prompt DLP when I sign in to Windows"

[Files]
Source: "..\dist\prompt-dlp\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Prompt DLP"; Filename: "{app}\prompt-dlp.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Prompt DLP"; ValueData: """{app}\prompt-dlp.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\prompt-dlp.exe"; Description: "Start Prompt DLP now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im prompt-dlp.exe"; Flags: runhidden; RunOnceId: "StopPromptDLP"

[UninstallDelete]
; Logs only: types, counts and timings, never pasted text.
Type: filesandordirs; Name: "{localappdata}\PromptDLP"

[Code]
// The agent has no visible window for the installer to ask to close, so a
// running copy is stopped before its files are replaced.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im prompt-dlp.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := '';
end;
