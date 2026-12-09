Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
bat = """" & dir & "\Start-NeonClipping.bat"""
venvPy = dir & "\.venv\Scripts\python.exe"
If fso.FileExists(venvPy) Then
    sh.Run bat, 0, False
Else
    sh.Run bat, 1, False
End If
