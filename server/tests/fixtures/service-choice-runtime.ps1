# Runtime checks of the sign-in window's «Servicio» choice (CEMENGAL/CEM_Workspace#47), for
# tests/plugin/test_service_choice.py: the built net48 DLL, loaded into Windows PowerShell, gives the fixed list and its
# pairs (each service with the CEM_API that signs in for it), remembers the choice in a scratch folder exactly as it does
# in %LOCALAPPDATA%\Cemengal\RevitMCP, reads it only through the path its writer accepts, and deletes a saved session
# whatever it holds, saying whether one is left. Prints one JSON object. The sessions are made up here and never
# printed, and nothing outside -Folder's parent (a pytest scratch folder) is written. Every junction made here is
# removed as a link, never followed.
param(
  [Parameter(Mandatory = $true)][string]$Dll,
  [Parameter(Mandatory = $true)][string]$Folder
)
$ErrorActionPreference = 'Stop'
$asm = [Reflection.Assembly]::LoadFrom($Dll)
$static = [Reflection.BindingFlags]'NonPublic, Public, Static, FlattenHierarchy'
$choiceType = $asm.GetType('CEM_RevitMCP.Configuration.ServiceChoice')
$fileType = $asm.GetType('CEM_RevitMCP.Security.ServiceChoiceFile')
$parentType = $asm.GetType('CEM_RevitMCP.Security.ProtectedTokenFile')
$address = $asm.GetType('CEM_RevitMCP.Configuration.ServiceAddress')
$scratch = [string](Split-Path $Folder)
$result = [ordered]@{}
$links = New-Object System.Collections.Generic.List[string]

function Get-Entry($choice) {
  [ordered]@{ key = $choice.Key; label = $choice.Label; service = $choice.ServiceUrl; signIn = $choice.SignInUrl; shown = $choice.ToString() }
}
function Get-Key($choice) { if ($null -eq $choice) { 'none' } else { $choice.Key } }
function New-Junction([string]$link, [string]$target) {
  New-Item -ItemType Directory -Force $target | Out-Null
  New-Item -ItemType Directory -Force (Split-Path $link) | Out-Null
  New-Item -ItemType Junction -Path $link -Value $target | Out-Null
  $links.Add($link)
}

try {
  # The list and its pairs.
  $result.all = @($choiceType::All | ForEach-Object { Get-Entry $_ })
  $result.default = $choiceType::Default.Key
  $result.listIsReadOnly = $choiceType::All.GetType().FullName
  $result.connect = @($choiceType::All | ForEach-Object { $address::ConnectUri($_.ServiceUrl).AbsoluteUri })
  $result.signInIsHttps = @($choiceType::All | ForEach-Object { ([Uri]$_.SignInUrl).Scheme -eq 'https' -and ([Uri]$_.SignInUrl).UserInfo -eq '' })

  # A key names an entry exactly; anything else names none.
  $keys = [ordered]@{ nes = 'nes'; local = 'local'; upper = 'LOCAL'; spaced = ' local'; empty = ''; other = 'x'; address = 'https://evil.example' }
  $result.fromKey = [ordered]@{}
  foreach ($name in $keys.Keys) { $result.fromKey[$name] = Get-Key ($choiceType::FromKey($keys[$name])) }
  $result.fromKey['null'] = Get-Key ($choiceType::FromKey($null))

  # What the file holds, and what a file's text names.
  $result.textNes = $fileType::Text($choiceType::Nes)
  $result.textLocal = $fileType::Text($choiceType::ThisComputer)
  $texts = [ordered]@{
    nes = '{"service":"nes"}'; local = '{"service":"local"}'; extraKey = '{"service":"local","other":1}'; empty = ''; blank = '   ';
    notJson = '<html>'; truncated = '{"service":"lo'; array = '["local"]'; number = '{"service":1}'; nullValue = '{"service":null}';
    unknown = '{"service":"other"}'; upper = '{"service":"LOCAL"}'; address = '{"service":"https://evil.example"}';
    otherKey = '{"api_url":"https://evil.example"}'; nested = '{"service":{"key":"local"}}'
  }
  $result.parse = [ordered]@{}
  foreach ($name in $texts.Keys) { $result.parse[$name] = Get-Key ($fileType::Parse($texts[$name])) }
  $result.parse['null'] = Get-Key ($fileType::Parse($null))

  # The memory, in scratch folders.
  $read = $fileType.GetMethod('Read', $static, $null, [type[]]@([string]), $null)
  $save = $fileType.GetMethod('Save', $static, $null, [type[]]@([string], $choiceType), $null)
  function Read-Choice([string]$folder) { Get-Key ($read.Invoke($null, @($folder))) }
  function Save-Choice([string]$folder, $choice) {
    try { $save.Invoke($null, @($folder, $choice)) | Out-Null; 'saved' } catch { 'refused' }
  }
  $file = [string](Join-Path $Folder 'service.json')
  $result.parentIsTheSecretsWriter = ($fileType.BaseType -eq $parentType)
  $result.realFile = [string]$fileType.GetProperty('FilePath', $static).GetValue($null)
  $result.missingFolder = Read-Choice ([string](Join-Path $Folder 'missing'))

  $save.Invoke($null, @($Folder, $choiceType::ThisComputer)) | Out-Null
  $result.savedLocal = Read-Choice $Folder
  $result.savedText = [IO.File]::ReadAllText($file)
  $bytes = [IO.File]::ReadAllBytes($file)
  $result.savedBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
  $acl = Get-Acl $file
  $result.protected = $acl.AreAccessRulesProtected
  $result.identities = @($acl.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value })

  $save.Invoke($null, @($Folder, $choiceType::Nes)) | Out-Null
  $result.savedNes = Read-Choice $Folder

  $save.Invoke($null, @($Folder, $choiceType::ThisComputer)) | Out-Null
  $stream = [IO.File]::Open($file, 'Open', 'Read', 'None')
  try { $result.locked = Read-Choice $Folder } finally { $stream.Dispose() }
  $result.unlocked = Read-Choice $Folder

  [IO.File]::WriteAllText($file, '<html>')
  $result.garbage = Read-Choice $Folder
  [IO.File]::WriteAllText($file, '{"service":"other"}')
  $result.unknown = Read-Choice $Folder
  # The size bound, 1024 bytes: the same choice padded to it is read, one byte more is not.
  $local = '{"service":"local"}'
  [IO.File]::WriteAllText($file, $local + (' ' * (1024 - $local.Length)))
  $result.at1024 = Read-Choice $Folder
  [IO.File]::WriteAllText($file, $local + (' ' * (1025 - $local.Length)))
  $result.at1025 = Read-Choice $Folder
  [IO.File]::WriteAllText($file, '')
  $result.emptyFile = Read-Choice $Folder

  $saveNull = $null
  try { $save.Invoke($null, @($Folder, $null)) | Out-Null; $saveNull = $false }
  catch { $saveNull = ($_.Exception.InnerException -is [ArgumentNullException]) }
  $result.saveNullRefused = $saveNull

  $result.entries = @(Get-ChildItem $Folder -Force | ForEach-Object { $_.Name })

  # A folder where the file should be: unreadable, so no entry.
  $odd = [string](Join-Path $scratch 'odd')
  New-Item -ItemType Directory -Force (Join-Path $odd 'service.json') | Out-Null
  $result.folderAtFile = Read-Choice $odd

  # A junction planted at each level the writer refuses (Cemengal, RevitMCP, service.json; QA-2, SEC-2, I-1): the read
  # names no entry, the write is refused, and the junction's target keeps what it held. The control, the same layout
  # without a junction, is read.
  $plain = [string](Join-Path $scratch 'plain\Cemengal\RevitMCP')
  New-Item -ItemType Directory -Force $plain | Out-Null
  [IO.File]::WriteAllText((Join-Path $plain 'service.json'), $local)
  $result.junctionControl = Read-Choice $plain

  $realCem = [string](Join-Path $scratch 'targetCem')
  New-Item -ItemType Directory -Force (Join-Path $realCem 'RevitMCP') | Out-Null
  [IO.File]::WriteAllText((Join-Path $realCem 'RevitMCP\service.json'), $local)
  New-Junction ([string](Join-Path $scratch 'atCem\Cemengal')) $realCem
  $atCem = [string](Join-Path $scratch 'atCem\Cemengal\RevitMCP')

  $realApp = [string](Join-Path $scratch 'targetApp')
  New-Item -ItemType Directory -Force $realApp | Out-Null
  [IO.File]::WriteAllText((Join-Path $realApp 'service.json'), $local)
  New-Junction ([string](Join-Path $scratch 'atApp\Cemengal\RevitMCP')) $realApp
  $atApp = [string](Join-Path $scratch 'atApp\Cemengal\RevitMCP')

  $realFile = [string](Join-Path $scratch 'targetFile')
  New-Junction ([string](Join-Path $scratch 'atFile\Cemengal\RevitMCP\service.json')) $realFile
  $atFile = [string](Join-Path $scratch 'atFile\Cemengal\RevitMCP')

  $result.junction = [ordered]@{}
  foreach ($case in @(@('cemengal', $atCem), @('revitmcp', $atApp), @('file', $atFile))) {
    $result.junction[$case[0]] = [ordered]@{ read = Read-Choice $case[1]; write = Save-Choice $case[1] $choiceType::Nes }
  }
  $result.junctionTargets = [ordered]@{
    cemengal = [IO.File]::ReadAllText((Join-Path $realCem 'RevitMCP\service.json'))
    revitmcp = [IO.File]::ReadAllText((Join-Path $realApp 'service.json'))
    file = @(Get-ChildItem $realFile -Force | ForEach-Object { $_.Name })
  }

  # The saved session goes whatever it holds, before a session of another entry is saved (QA-1, SEC-1, I-2): the delete
  # answers true only when no file is left.
  $deleteAny = $parentType.GetMethod('DeleteAny', $static, $null, [type[]]@([string]), $null)
  $sessions = [string](Join-Path $scratch 'sessions')
  New-Item -ItemType Directory -Force $sessions | Out-Null
  $session = [string](Join-Path $sessions 'session-token')
  $result.clear = [ordered]@{}
  $result.clear.none = $deleteAny.Invoke($null, @($session))
  [IO.File]::WriteAllText($session, 'eyJ.other-entry.' + [guid]::NewGuid().ToString('N'))
  $result.clear.any = $deleteAny.Invoke($null, @($session))
  $result.clear.anyGone = -not (Test-Path $session)
  [IO.File]::WriteAllText($session, '   ')
  $result.clear.blank = $deleteAny.Invoke($null, @($session))
  [IO.File]::WriteAllText($session, 'eyJ.held.' + [guid]::NewGuid().ToString('N'))
  $held = [IO.File]::Open($session, 'Open', 'Read', 'Read')
  try {
    $result.clear.held = $deleteAny.Invoke($null, @($session))
    $result.clear.heldKept = Test-Path $session
  } finally { $held.Dispose() }
  $result.clear.released = $deleteAny.Invoke($null, @($session))
  $sessionTarget = [string](Join-Path $scratch 'targetSession')
  New-Item -ItemType Directory -Force $sessionTarget | Out-Null
  [IO.File]::WriteAllText((Join-Path $sessionTarget 'kept'), 'x')
  New-Junction $session $sessionTarget
  $result.clear.junction = $deleteAny.Invoke($null, @($session))
  $result.clear.junctionTarget = @(Get-ChildItem $sessionTarget -Force | ForEach-Object { $_.Name })

  # A junction at either folder above the session (QA-8, SEC-3): the delete refuses it, answers false, and the
  # session-token at the junction's target stays. The control, the same layout without a junction, is deleted.
  $plainClear = [string](Join-Path $scratch 'clearPlain\Cemengal\RevitMCP')
  New-Item -ItemType Directory -Force $plainClear | Out-Null
  [IO.File]::WriteAllText((Join-Path $plainClear 'session-token'), 'eyJ.plain.' + [guid]::NewGuid().ToString('N'))
  $result.clear.folderControl = $deleteAny.Invoke($null, @([string](Join-Path $plainClear 'session-token')))
  $result.clear.folderControlGone = -not (Test-Path (Join-Path $plainClear 'session-token'))

  $clearCemTarget = [string](Join-Path $scratch 'targetClearCem')
  New-Item -ItemType Directory -Force (Join-Path $clearCemTarget 'RevitMCP') | Out-Null
  [IO.File]::WriteAllText((Join-Path $clearCemTarget 'RevitMCP\session-token'), 'eyJ.cem.' + [guid]::NewGuid().ToString('N'))
  New-Junction ([string](Join-Path $scratch 'clearAtCem\Cemengal')) $clearCemTarget
  $clearAppTarget = [string](Join-Path $scratch 'targetClearApp')
  New-Item -ItemType Directory -Force $clearAppTarget | Out-Null
  [IO.File]::WriteAllText((Join-Path $clearAppTarget 'session-token'), 'eyJ.app.' + [guid]::NewGuid().ToString('N'))
  New-Junction ([string](Join-Path $scratch 'clearAtApp\Cemengal\RevitMCP')) $clearAppTarget
  $result.clear.folderJunction = [ordered]@{
    cemengal = [ordered]@{
      answer = $deleteAny.Invoke($null, @([string](Join-Path $scratch 'clearAtCem\Cemengal\RevitMCP\session-token')))
      kept = Test-Path (Join-Path $clearCemTarget 'RevitMCP\session-token')
    }
    revitmcp = [ordered]@{
      answer = $deleteAny.Invoke($null, @([string](Join-Path $scratch 'clearAtApp\Cemengal\RevitMCP\session-token')))
      kept = Test-Path (Join-Path $clearAppTarget 'session-token')
    }
  }
}
finally {
  foreach ($link in $links) { if (Test-Path $link) { [IO.Directory]::Delete($link, $false) } }
}

$result.user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$result | ConvertTo-Json -Compress -Depth 5
