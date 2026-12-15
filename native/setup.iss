#include "..\build\version.iss"
[Setup]
AppId={{707E5943-BA2E-4120-9EE5-3B3DE4112D8B}}
AppName=Solverse PDF Tools
AppVersion={#Version}
VersionInfoVersion={#Version}.0
AppPublisher=Solverse
DefaultDirName={autopf}\Solverse PDF Tools
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\Solverse.exe
WizardStyle=modern
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=PDF_Tools_Setup_v{#Version}
Compression=lzma2/fast
SolidCompression=yes

[Files]
Source: "..\dist\Solverse\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\build\SolverseMenu.dll"; DestDir: "{app}"; Flags: restartreplace uninsrestartdelete ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"
Source: "licenses\*"; DestDir: "{app}\licenses"

[Icons]
Name: "{autoprograms}\Solverse PDF Tools"; Filename: "{app}\Solverse.exe"

[Registry]
#include "..\build\menu.iss"


[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  Key, Command: String;
  I: Integer;
begin
  if CurStep <> ssPostInstall then exit;
  for I := 0 to 1 do begin
    Key := 'Software\Classes\SystemFileAssociations\.pdf\shell\';
    if I = 0 then Key := Key + 'MergePDFs' else Key := Key + 'SplitPDF';
    { v2 used a DropTarget instead of a command. Only remove our own verb. }
    if (I = 0) and RegQueryStringValue(HKLM64, Key + '\DropTarget', 'CLSID', Command) then
      if Uppercase(Command) = '{C25FF893-9205-476D-8249-930868447218}' then
        RegDeleteKeyIncludingSubkeys(HKLM64, Key);
    if RegQueryStringValue(HKLM64, Key + '\command', '', Command) then
      if (Pos('\pdf tools\merge_pdf\merge_launcher.exe"', Lowercase(Command)) > 0) or
         (Pos('\pdf tools\split_pdf\split_launcher.exe"', Lowercase(Command)) > 0) or
         (Pos('\pdf tools\merge_pdfs.exe"', Lowercase(Command)) > 0) or
         (Pos('\pdf tools\split_pdf.exe"', Lowercase(Command)) > 0) or
         (Pos('\pdf tools\merge_pdf\merge_pdfs.exe"', Lowercase(Command)) > 0) or
         (Pos('\pdf tools\split_pdf\split_pdf.exe"', Lowercase(Command)) > 0) then
        RegDeleteKeyIncludingSubkeys(HKLM64, Key);
  end;
end;
