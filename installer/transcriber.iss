; Для сборки откройте этот файл в Inno Setup и нажмите Build > Compile.
#define AppName "Локальный транскрибатор"
#define AppVersion "1.2.3"
#define AppFolder "LocalTranscriber"
#define AppExeName "LocalTranscriber.exe"
#define QueueArgs "--queue --queue-settings"
#define ContextTitle "Транскрибировать локально"
#define GuideName "Инструкция по запуску.pdf"

[Setup]
AppId={{D9B4D7DE-157C-4E5E-878C-F05B21C52B1F}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppFolder}
DefaultGroupName={#AppName}
UninstallDisplayName={#AppName}
OutputDir=..\release
OutputBaseFilename={#AppFolder}-Setup
Compression=lzma2/fast
SolidCompression=yes
PrivilegesRequired=lowest

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "sessions"; Description: "Включить сессии 1-на-1 с разделением голосов"; Flags: unchecked

[InstallDelete]
Type: files; Name: "{app}\sessions.enabled"; Tasks: not sessions
Type: files; Name: "{app}\download_diarization.ps1"; Tasks: not sessions
Type: files; Name: "{group}\Скачать модель разделения голосов.lnk"; Tasks: not sessions

[Files]
Source: "..\dist\{#AppFolder}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\output\pdf\Транскрибатор - инструкция.pdf"; DestDir: "{app}"; DestName: "{#GuideName}"; Flags: ignoreversion
Source: "sessions.enabled"; DestDir: "{app}"; Flags: ignoreversion; Tasks: sessions
Source: "..\scripts\download_diarization.ps1"; DestDir: "{app}"; Flags: ignoreversion; Tasks: sessions

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Parameters: "{#QueueArgs}"
Name: "{group}\Инструкция по запуску"; Filename: "{app}\{#GuideName}"
Name: "{group}\Скачать модель разделения голосов"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -NoExit -ExecutionPolicy Bypass -File ""{app}\download_diarization.ps1"""; Tasks: sessions

[Run]
Filename: "{app}\{#AppExeName}"; Parameters: "{#QueueArgs}"; Description: "Открыть настройки автоматической очереди"; Flags: postinstall nowait skipifsilent
Filename: "{app}\{#GuideName}"; Description: "Открыть инструкцию по запуску"; Flags: shellexec postinstall nowait skipifsilent

[Registry]
; Пункт показывается в классическом меню Windows. В Windows 11 он находится в «Показать дополнительные параметры».
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\{#AppFolder}"; ValueType: string; ValueData: "{#ContextTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\{#AppFolder}\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\{#AppFolder}"; ValueType: string; ValueData: "{#ContextTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\{#AppFolder}\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\{#AppFolder}"; ValueType: string; ValueData: "{#ContextTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\{#AppFolder}\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\{#AppFolder}"; ValueType: string; ValueData: "{#ContextTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\{#AppFolder}\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\{#AppFolder}"; ValueType: string; ValueData: "{#ContextTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\{#AppFolder}\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\{#AppFolder}"; ValueType: string; ValueData: "{#ContextTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\{#AppFolder}\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\{#AppFolder}"; ValueType: string; ValueData: "{#ContextTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\{#AppFolder}\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
