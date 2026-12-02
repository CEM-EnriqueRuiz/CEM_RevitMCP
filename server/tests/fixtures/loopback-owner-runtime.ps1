# Runtime checks of LoopbackListenerOwner (CEMENGAL/CEM_Workspace#21, SEC-3), for tests/plugin/test_loopback_owner.py:
# the built net48 DLL, loaded into Windows PowerShell, reads who listens on the test's own ports and decides whether a
# Debug add-in may send its CEM session there. Prints one JSON object. No token is involved.
param(
  [Parameter(Mandatory = $true)][string]$Dll,
  [Parameter(Mandatory = $true)][int]$Pid4,
  [Parameter(Mandatory = $true)][int]$PortV4,
  [Parameter(Mandatory = $true)][int]$PortV6,
  [Parameter(Mandatory = $true)][int]$PortAny,
  [Parameter(Mandatory = $true)][int]$PortFree
)
$ErrorActionPreference = 'Stop'
$asm = [Reflection.Assembly]::LoadFrom($Dll)
$owner = $asm.GetType('CEM_RevitMCP.Security.LoopbackListenerOwner')
$me = [Security.Principal.WindowsIdentity]::GetCurrent().User
$result = [ordered]@{}

function Get-Refusal([scriptblock]$action) {
  try { & $action; return $null } catch { return $_.Exception.GetBaseException().Message }
}

$result.v4 = @($owner::ListenerProcesses($PortV4)) -contains $Pid4
$result.v6 = @($owner::ListenerProcesses($PortV6)) -contains $Pid4
$result.any = @($owner::ListenerProcesses($PortAny)) -contains $Pid4
$result.free = @($owner::ListenerProcesses($PortFree)).Count
$result.userIsMe = ($owner::ProcessUser($Pid4)).Value -eq $me.Value
$result.ownV4 = Get-Refusal { $owner::RequireCurrentUser($PortV4) }
$result.ownV6 = Get-Refusal { $owner::RequireCurrentUser($PortV6) }
$result.none = Get-Refusal { $owner::RequireCurrentUser($PortFree) }

$pids = [Collections.Generic.List[int]]::new(); $pids.Add(4242)
$system = [Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$asSystem = [Func[int, Security.Principal.SecurityIdentifier]] { param($p) $system }
$unknown = [Func[int, Security.Principal.SecurityIdentifier]] { param($p) $null }
$asMe = [Func[int, Security.Principal.SecurityIdentifier]] { param($p) $me }
$result.other = Get-Refusal { $owner::Check(7445, $pids, $asSystem, $me) }
$result.unreadable = Get-Refusal { $owner::Check(7445, $pids, $unknown, $me) }
$result.mine = Get-Refusal { $owner::Check(7445, $pids, $asMe, $me) }
$pids.Add(4343)
$mixed = [Func[int, Security.Principal.SecurityIdentifier]] { param($p) if ($p -eq 4242) { $me } else { $system } }
$result.mixed = Get-Refusal { $owner::Check(7445, $pids, $mixed, $me) }

$result | ConvertTo-Json -Compress
