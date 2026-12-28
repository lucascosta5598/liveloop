#define MyAppName "LiveLoop"
#define MyAppVersion "0.4.0"
[Setup]
AppId={{86F82DA6-65D0-43A6-9D65-31F759FBB57B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
; OBS runs in portable mode and must be able to persist its WebSocket/scenes config.
DefaultDirName={localappdata}\Programs\LiveLoop
DefaultGroupName=LiveLoop
OutputDir=..\outputs
OutputBaseFilename=LiveLoop-Setup-{#MyAppVersion}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
[Files]
Source: "..\outputs\LiveLoop.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\avatar\avatar_manifest.json"; DestDir: "{app}\assets\avatar"; Flags: ignoreversion
Source: "..\assets\avatar\human_avatar_manifest.json"; DestDir: "{app}\assets\avatar"; Flags: ignoreversion
Source: "..\assets\avatar\liveloop-human-balaclava-concept-v1.png"; DestDir: "{app}\assets\avatar"; Flags: ignoreversion
Source: "..\assets\avatar\liveloop-human-balaclava-preview.png"; DestDir: "{app}\assets\avatar"; Flags: ignoreversion
Source: "..\assets\avatar\liveloop-human-balaclava-v1.blend"; DestDir: "{app}\assets\avatar"; Flags: ignoreversion
Source: "..\assets\avatar\liveloop-human-balaclava-v1.glb"; DestDir: "{app}\assets\avatar"; Flags: ignoreversion
Source: "..\assets\avatar\reactions\*"; DestDir: "{app}\assets\avatar\reactions"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\work\portable\obs\*"; DestDir: "{app}\work\portable\obs"; Excludes: "config\*"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\work\downloads\vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "..\work\downloads\vc_redist.x86.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
[Icons]
Name: "{group}\LiveLoop"; Filename: "{app}\LiveLoop.exe"
Name: "{autodesktop}\LiveLoop"; Filename: "{app}\LiveLoop.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"
[Run]
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; Verb: runas; StatusMsg: "Preparando componentes do Windows (64 bits)..."; Flags: shellexec waituntilterminated; Check: NeedsVCRedistX64
Filename: "{tmp}\vc_redist.x86.exe"; Parameters: "/install /quiet /norestart"; Verb: runas; StatusMsg: "Preparando componentes do Windows (32 bits)..."; Flags: shellexec waituntilterminated; Check: NeedsVCRedistX86
Filename: "{app}\LiveLoop.exe"; Description: "Abrir LiveLoop"; Flags: nowait postinstall skipifsilent

[Code]
function NeedsVCRedistX64: Boolean;
var
  Installed: Cardinal;
begin
  Result := (not RegQueryDWordValue(HKLM64,
    'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64',
    'Installed', Installed)) or (Installed <> 1);
end;

function NeedsVCRedistX86: Boolean;
var
  Installed: Cardinal;
begin
  Result := (not RegQueryDWordValue(HKLM32,
    'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x86',
    'Installed', Installed)) or (Installed <> 1);
end;
