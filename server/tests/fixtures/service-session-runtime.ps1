# Runtime checks of this Revit's session on the RevitMCP service (CEMENGAL/CEM_Workspace#59), for
# tests/plugin/test_service_session.py: the built net48 DLL, loaded into Windows PowerShell, gives the session id, the
# session/label notification, the connected dialog's naming of this Revit and the add-in's connect address. Prints one
# JSON object. No token is involved.
param(
  [Parameter(Mandatory = $true)][string]$Dll
)
$ErrorActionPreference = 'Stop'
# Windows PowerShell reads this file as ANSI and writes the console's code page: non-ASCII only as code points, out as UTF-8.
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$enye = [string][char]0x00F1
$dot = [string][char]0x00B7
$asm = [Reflection.Assembly]::LoadFrom($Dll)
$session = $asm.GetType('CEM_RevitMCP.Core.ServiceSession')
$address = $asm.GetType('CEM_RevitMCP.Configuration.ServiceAddress')
$account = $asm.GetType('CEM_RevitMCP.UI.ConnectedAccount')
$result = [ordered]@{}

$result.id = $session::Id
$result.idStable = ($session::Id -ceq $session::Id)
$result.idValid = $session::IsId($session::Id)
$result.badIds = @('', 'x', ('A' * 32), ('a' * 31), ('a' * 33), 'legacy', (('a' * 32) + "`n")) | ForEach-Object { $session::IsId($_) }
$result.pidIsThisProcess = ($session::ProcessId -eq $PID)
$result.label = $session::LabelNotification('PC-A', 1234, ('Torre ' + $enye + '.rvt'))
$result.labelNoDocument = $session::LabelNotification('PC-A', 1234, $null)
$result.describe = $session::Describe('PC-A', 1234, 'Torre.rvt', ('0123abcd' + ('e' * 24)))
$result.describeNoDocument = $session::Describe('PC-A', 1234, $null, ('0123abcd' + ('e' * 24)))
$result.connectNes = $address::ConnectUri('https://vpn.cemengal.app', ('a' * 32)).AbsoluteUri
$result.connectHere = $address::ConnectUri('http://localhost:7445', ('b' * 32)).AbsoluteUri
try { $address::ConnectUri('https://vpn.cemengal.app', 'x&evil=1') | Out-Null; $result.connectBadRefused = $false }
catch { $result.connectBadRefused = $true }
$admin = $account::FromMe('{"email": "a@example.com", "role": "admin"}')
$result.dialog = $account::Message('http://localhost:7445', $admin, ('PC-A ' + $dot + ' pid 1234 ' + $dot + ' Torre.rvt (session 0123abcd)'))
$result.dialogNoRevit = ($account::Message('http://localhost:7445', $admin, '') -ceq $account::Message('http://localhost:7445', $admin))
$result | ConvertTo-Json -Compress -Depth 4
