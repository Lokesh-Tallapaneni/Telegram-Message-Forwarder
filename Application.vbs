' Opens the app on Windows. The first run also installs what it needs.
Option Explicit
Dim shell, files, folder, python, needed, installed, code

Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
folder = files.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = folder
python = folder & "\.venv\Scripts\python.exe"
needed = folder & "\requirements.txt"
installed = folder & "\.venv\installed.txt"

If ReadFile(needed) <> ReadFile(installed) Then
    MsgBox "The app needs to install a few things first. This can take a few minutes.", 64, "Telegram Message Forwarder"
    If Not files.FileExists(python) Then
        code = shell.Run("cmd /c py -3 -m venv .venv || python -m venv .venv", 1, True)
        If code <> 0 Then Fail "Python 3.10 or newer is needed. Install it from python.org and try again."
    End If
    code = shell.Run("""" & python & """ -c ""import sys; sys.exit(sys.version_info < (3, 10))""", 0, True)
    If code <> 0 Then Fail "This needs Python 3.10 or newer. Install it, delete the .venv folder and try again."
    code = shell.Run("""" & python & """ -m pip install -r requirements.txt", 1, True)
    If code <> 0 Then Fail "The install didn't finish. Check your internet connection and try again."
    files.CopyFile needed, installed, True
End If

shell.Run """" & folder & "\.venv\Scripts\pythonw.exe"" main.py", 1, False

Function ReadFile(path)
    ReadFile = ""
    If files.FileExists(path) Then ReadFile = files.OpenTextFile(path).ReadAll
End Function

Sub Fail(message)
    MsgBox message, 16, "Telegram Message Forwarder"
    WScript.Quit 1
End Sub
