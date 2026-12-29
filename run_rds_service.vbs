Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

currentDir = "C:\Users\nuno.oliveira\OneDrive\Apps\PYTHON\assistente"
WshShell.CurrentDirectory = currentDir

pythonPath = "C:\Users\nuno.oliveira\AppData\Local\Python\pythoncore-3.15-64\pythonw.exe"
If Not fso.FileExists(pythonPath) Then
    If fso.FileExists(currentDir & "\.venv\Scripts\pythonw.exe") Then
        pythonPath = currentDir & "\.venv\Scripts\pythonw.exe"
    Else
        pythonPath = "pythonw"
    End If
End If

WshShell.Run """" & pythonPath & """ """ & currentDir & "\rds_service.py""", 0, False
