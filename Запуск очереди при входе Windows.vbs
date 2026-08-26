' Служебный тихий запуск очереди при входе в Windows.
' Этот файл используется только записью автозапуска в реестре.
Option Explicit

Dim shell, fso, projectFolder, pythonw, command
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
projectFolder = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = projectFolder & "\.venv\Scripts\pythonw.exe"

If Not fso.FileExists(pythonw) Then
    WScript.Quit 1
End If

shell.CurrentDirectory = projectFolder
command = Chr(34) & pythonw & Chr(34) & " -m src.main --queue"
shell.Run command, 0, False
