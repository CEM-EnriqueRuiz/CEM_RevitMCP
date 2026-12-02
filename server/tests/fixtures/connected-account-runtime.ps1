# Runtime checks of ConnectedAccount (CEMENGAL/CEM_Workspace#21), for tests/plugin/test_connected_account.py: the built
# net48 DLL, loaded into Windows PowerShell, reads CEM_API's /auth/me answer and words the CEM_RevitMCP command's
# "connected" dialog. Prints one JSON object. No token is involved.
param(
  [Parameter(Mandatory = $true)][string]$Dll
)
$ErrorActionPreference = 'Stop'
$asm = [Reflection.Assembly]::LoadFrom($Dll)
$type = $asm.GetType('CEM_RevitMCP.UI.ConnectedAccount')
$url = 'http://localhost:7445'
$result = [ordered]@{}

$admin = $type::FromMe('{"id": 12, "email": "enruilo1@example.com", "full_name": "E", "is_active": true, "created_at": "2026-12-01T10:00:00", "role": "admin"}')
$result.email = $admin.Email
$result.role = $admin.Role
$result.connected = $type::Message($url, $admin)
$result.saved = $type::Message($url, $null)
$result.noRole = $null -eq $type::FromMe('{"email": "a@example.com"}')
$result.noEmail = $null -eq $type::FromMe('{"role": "admin"}')
$result.notObject = $null -eq $type::FromMe('[]')
$result.notJson = $null -eq $type::FromMe('<html>')
$result.empty = $null -eq $type::FromMe('')
$result.nullBody = $null -eq $type::FromMe($null)
$result | ConvertTo-Json -Compress
