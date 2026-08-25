; Для сборки откройте этот файл в Inno Setup и нажмите Build > Compile.
#define AppName "Локальный транскрибатор"
#define AppVersion "0.1.0"
#define AppExeName "LocalTranscriber.exe"

[Setup]
AppId={{D9B4D7DE-157C-4E5E-878C-F05B21C52B1F}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\LocalTranscriber
DefaultGroupName={#AppName}
UninstallDisplayName={#AppName}
OutputDir=..\release
OutputBaseFilename=LocalTranscriber-Setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: "..\dist\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Registry]
; Пункт показывается в классическом меню Windows. В Windows 11 он находится в «Показать дополнительные параметры».
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LocalTranscriber"; ValueType: string; ValueData: "Транскрибировать локально"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LocalTranscriber\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LocalTranscriber"; ValueType: string; ValueData: "Транскрибировать локально"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LocalTranscriber\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LocalTranscriber"; ValueType: string; ValueData: "Транскрибировать локально"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LocalTranscriber\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LocalTranscriber"; ValueType: string; ValueData: "Транскрибировать локально"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LocalTranscriber\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LocalTranscriber"; ValueType: string; ValueData: "Транскрибировать локально"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LocalTranscriber\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LocalTranscriber"; ValueType: string; ValueData: "Транскрибировать локально"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LocalTranscriber\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LocalTranscriber"; ValueType: string; ValueData: "Транскрибировать локально"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LocalTranscriber\command"; ValueType: string; ValueData: """{app}\{#AppExeName}"" ""%1"""; Flags: uninsdeletekey
