' Abo Hatem Voice launcher: finishes the AI-engine setup if needed, then opens the app.
Set sh = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
here = fs.GetParentFolderName(WScript.ScriptFullName)
app = fs.GetParentFolderName(here)
If Not fs.FileExists(app & "\.ready") Then
  r = sh.Run("""" & here & "\setup_env.bat""", 1, True)
  If r <> 0 Then WScript.Quit r
End If
sh.CurrentDirectory = app
sh.Run """" & app & "\python\pythonw.exe"" """ & app & "\app.py""", 0, False
