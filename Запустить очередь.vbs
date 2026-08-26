' Фоновый запуск очереди без окна PowerShell. Дважды щёлкните этот файл.
Option Explicit

Dim shell, fso, projectFolder, pythonw, command
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
projectFolder = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = projectFolder & "\.venv\Scripts\pythonw.exe"

If Not fso.FileExists(pythonw) Then
    MsgBox "Среда приложения ещё не установлена." & vbCrLf & vbCrLf & _
        "Откройте PowerShell в папке проекта и один раз выполните:" & vbCrLf & _
        "powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1", _
        vbExclamation, "Локальный транскрибатор"
    WScript.Quit 1
End If

shell.CurrentDirectory = projectFolder
command = Chr(34) & pythonw & Chr(34) & " -m src.main --queue --queue-settings"
shell.Run command, 0, False
