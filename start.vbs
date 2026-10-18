' Start Chess Coach with no console window and open it as an app window.
' The server stops by itself shortly after that window is closed.
Option Explicit

Dim sh, fso, root, url, i, edge, candidate
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
url = "http://127.0.0.1:8910"

' True only if chess-coach itself answers on this port. A plain "200 OK" is not enough: another
' local project could default to the same port and would otherwise look like "already running".
Function IsUp()
    Dim http
    On Error Resume Next
    Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
    http.setTimeouts 500, 500, 500, 500
    http.open "GET", url & "/health", False
    http.send
    IsUp = (Err.Number = 0 And http.Status = 200 And InStr(http.responseText, """chess-coach""") > 0)
    On Error GoTo 0
End Function

If Not IsUp() Then
    sh.CurrentDirectory = root
    sh.Environment("Process")("EXIT_ON_CLOSE") = "1"
    sh.Environment("Process")("API_RELOAD") = "0"
    ' pythonw has no console; window style 0 hides everything else
    sh.Run """" & root & "\.venv\Scripts\pythonw.exe"" -m chess_coach.api", 0, False
    For i = 1 To 60
        WScript.Sleep 500
        If IsUp() Then Exit For
    Next
    If Not IsUp() Then
        MsgBox "Chess Coach did not start. See logs\server.log for details.", 16, "Chess Coach"
        WScript.Quit 1
    End If
End If

edge = ""
For Each candidate In Array( _
    sh.ExpandEnvironmentStrings("%ProgramFiles(x86)%") & "\Microsoft\Edge\Application\msedge.exe", _
    sh.ExpandEnvironmentStrings("%ProgramFiles%") & "\Microsoft\Edge\Application\msedge.exe")
    If fso.FileExists(candidate) Then edge = candidate : Exit For
Next

If edge <> "" Then
    sh.Run """" & edge & """ --app=" & url, 1, False
Else
    sh.Run url, 1, False
End If
