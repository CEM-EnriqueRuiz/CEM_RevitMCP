# Runtime checks of the service session file (CEMENGAL/CEM_Workspace#21), for tests/plugin/test_session_token.py: the
# secrets' parent class (ProtectedTokenFile) writes McpSessionToken's file into a scratch folder exactly as it writes
# the socket's token, and deletes it only while it still holds the session it was given. Loads the built net48 DLL into
# Windows PowerShell and prints one JSON object. The tokens are made up here and never printed.
param(
  [Parameter(Mandatory = $true)][string]$Dll,
  [Parameter(Mandatory = $true)][string]$Folder
)
$ErrorActionPreference = 'Stop'
$asm = [Reflection.Assembly]::LoadFrom($Dll)
$static = [Reflection.BindingFlags]'NonPublic, Public, Static, FlattenHierarchy'
$result = [ordered]@{}

$parent = $asm.GetType('CEM_RevitMCP.Security.ProtectedTokenFile')
$session = $asm.GetType('CEM_RevitMCP.Security.McpSessionToken')
$result.parentIsAbstract = [bool]($parent -and $parent.IsAbstract)
$result.sessionIsChild = [bool]($session -and $session.BaseType -eq $parent)
$result.authIsChild = [bool]($asm.GetType('CEM_RevitMCP.Security.McpAuthToken').BaseType -eq $parent)
$result.fileName = ($session.GetProperty('FilePath', $static).GetValue($null) | Split-Path -Leaf)

$write = $parent.GetMethod('Write', $static, $null, [type[]]@([string], [string], [string]), $null)
$delete = $parent.GetMethod('DeleteIfHolds', $static, $null, [type[]]@([string], [string]), $null)
$file = [string](Join-Path $Folder 'session-token')
[string]$first = 'eyJ.first.' + [guid]::NewGuid().ToString('N')
[string]$second = 'eyJ.second.' + [guid]::NewGuid().ToString('N')

$write.Invoke($null, @($Folder, 'session-token', $first)) | Out-Null
$result.firstWritten = ([IO.File]::ReadAllText($file) -ceq $first)
$acl = Get-Acl $file
$result.protected = $acl.AreAccessRulesProtected
$result.identities = @($acl.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value })
$folderAcl = Get-Acl $Folder
$result.folderProtected = $folderAcl.AreAccessRulesProtected
$result.folderIdentities = @($folderAcl.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique)

# A newer sign-in replaced it: deleting the older session leaves the newer one.
$write.Invoke($null, @($Folder, 'session-token', $second)) | Out-Null
$delete.Invoke($null, @($file, $first)) | Out-Null
$result.newerKept = ((Test-Path $file) -and ([IO.File]::ReadAllText($file) -ceq $second))
$delete.Invoke($null, @($file, $second)) | Out-Null
$result.deletedWhenHeld = -not (Test-Path $file)

# An empty session is refused before anything is written.
$save = $session.GetMethod('Save', $static)
try { $save.Invoke($null, @('  ')) | Out-Null; $result.emptyRefused = $false }
catch { $result.emptyRefused = ($_.Exception.InnerException -is [ArgumentException]) }

# CEMENGAL/CEM_Workspace#59: each Revit's own copy is session-token.<session id>; Clear removes the shared file and every
# Revit's copy, and nothing else (never a temp file of Write, never another name). In a scratch folder of its own.
$own = $session.GetMethod('OwnFileName', $static)
$clearIn = $session.GetMethod('ClearIn', $static)
$id1 = [guid]::NewGuid().ToString('N'); $id2 = [guid]::NewGuid().ToString('N')
$result.ownName = $own.Invoke($null, @($id1)) -ceq ('session-token.' + $id1)
try { $own.Invoke($null, @('NOT-AN-ID')) | Out-Null; $result.ownBadRefused = $false }
catch { $result.ownBadRefused = ($_.Exception.InnerException -is [ArgumentException]) }
$clearFolder = [string](Join-Path (Split-Path $Folder) 'RevitMCP-clear')
foreach ($name in @('session-token', ('session-token.' + $id1), ('session-token.' + $id2))) {
  $write.Invoke($null, @($clearFolder, $name, ('eyJ.' + [guid]::NewGuid().ToString('N')))) | Out-Null
}
[IO.File]::WriteAllText((Join-Path $clearFolder ('session-token.' + $id1 + '.0123.tmp')), 'x')
[IO.File]::WriteAllText((Join-Path $clearFolder 'session-token.notanid'), 'x')
$result.clearedAll = [bool]$clearIn.Invoke($null, @($clearFolder))
$result.clearLeft = @(Get-ChildItem $clearFolder -Force | ForEach-Object { $_.Name } | Sort-Object)

$result.entries = @(Get-ChildItem $Folder -Force -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
$result.user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$result | ConvertTo-Json -Compress -Depth 4
