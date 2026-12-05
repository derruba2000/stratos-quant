#ifndef AppVersion
  #error AppVersion must be supplied
#endif

[Setup]
AppId={{D5F92A48-7C13-4E9B-8A61-3B4F9E2C1D80}
AppName=StratosQuant
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\StratosQuant
DefaultGroupName=StratosQuant
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=stratos-quant-Windows-x64-Setup
SetupIconFile=..\build\logoStrat.ico
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\stratos-quant-ui.exe

[Files]
Source: "..\dist\stratos-quant\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\StratosQuant"; Filename: "{app}\stratos-quant-ui.exe"; Parameters: "--inbrowser"
