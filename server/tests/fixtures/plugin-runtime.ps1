# Runtime checks of plugin code that never touches Revit (decision 0022), for tests/plugin/test_runtime.py: the Logger's
# escaping of caller text, and the write of the local socket's token while other handles keep reading the file. Since
# CEMENGAL/CEM_Workspace#68 the token's file is written by CEM_CSharpExtended.Connection.Service.dll, which the add-in
# ships beside its own DLL: it is loaded from there, as Revit loads it, and writes under a scratch folder
# (<Root>\Cemengal\RevitMCP, the folder the add-in names). Loads the built net48 DLLs into Windows PowerShell and prints
# one JSON object. The tokens are random and never printed. And what a press of the button does first and says (ButtonPress).
param(
  [Parameter(Mandatory = $true)][string]$Dll,
  [Parameter(Mandatory = $true)][string]$Root,
  [Parameter(Mandatory = $true)][string]$StopFile,
  [int]$Issues = 200
)
$ErrorActionPreference = 'Stop'
$asm = [Reflection.Assembly]::LoadFrom($Dll)
$static = [Reflection.BindingFlags]'NonPublic, Public, Static'
$result = [ordered]@{}

# --- Logger's argument escaping (CEM_CSharpExtended's EscapeForLog under the Logger's own EscapeArgs policy): what a
# caller sends must not become a new line, or a terminal control sequence, in mcp-*.log.
$result.logTextGone = -not [bool]$asm.GetType('CEM_RevitMCP.Utils.LogText')
$logger = $asm.GetType('CEM_RevitMCP.Utils.Logger')
$escapeArgs = if ($logger) { $logger.GetMethod('EscapeArgs', $static, $null, [type[]]@([object[]]), $null) }
$result.loggerEscape = [bool]$escapeArgs
if ($escapeArgs) {
  # One string argument through the Logger's policy; the result is that argument's escaped text.
  $one = { param($value) $escapeArgs.Invoke($null, @(, [object[]]@($value)))[0] }
  $nasty = "a`r`nb`tc" + [char]0x0 + [char]0x1B + [char]0x7F + [char]0x85 + [char]0x9B + [char]0x2028 + [char]0x2029 + 'd'
  $once = & $one $nasty
  $result.escaped = [int[]][char[]]$once
  $result.idempotent = ($once -ceq (& $one $once))
  # Built from char codes: Windows PowerShell reads a script without a BOM in the ANSI code page.
  $plain = 'send_code_to_revit Revisi' + [char]0xF3 + 'n ' + [char]0xF1 + ' ' + [char]0x20AC + ' \u000A'
  $result.plain = [int[]][char[]](& $one $plain)
  $result.plainIn = [int[]][char[]]$plain
  # A null argument stays null (string.Format prints it as empty); an object whose text is null escapes to "".
  Add-Type -TypeDefinition 'public sealed class NullText { public override string ToString() { return null; } }'
  $mixed = $escapeArgs.Invoke($null, @(, [object[]]@($null, [NullText]::new(), [char]0x1B)))
  $result.nullArgIsNull = ($null -eq $mixed[0])
  $result.nullTextEscaped = $mixed[1]
  $result.charEscaped = [string]$mixed[2]
  $result.nullArgs = ($null -eq $escapeArgs.Invoke($null, @(, $null)))
  $formatArgs = $escapeArgs.Invoke($null, @(, [object[]]@("x`ny", 1.5, [DateTime]::new(2026, 11, 9))))
  $result.formattable = ($formatArgs[1] -is [double]) -and ($formatArgs[2] -is [DateTime])
  $result.formatted = [string]::Format([Globalization.CultureInfo]::InvariantCulture, '{0}|{1:N1}|{2:yyyy-MM-dd}', $formatArgs)
}

# --- The token file's write (CemProtectedFolder.Write, what CemLocalToken.Issue calls) under two readers:
# - the Python client's own read (token_reader.py, RevitTokenFile.read_text) in a tight loop, in its own process
#   (it shares delete, as Node's readFileSync did): the POSIX rename's case;
# - here, a scanner-like .NET reader that does NOT share delete (FileShare.Read), holding each open for about 2 ms
#   every 10 ms: the bounded retry's case. One that never lets go cannot be outwaited; the write then fails clearly.
Add-Type -TypeDefinition @"
public static class TokenReader
{
    public static volatile bool Stop;
    public static int Reads;
    public static void Start(string path)
    {
        var thread = new System.Threading.Thread(() =>
        {
            var buffer = new byte[256];
            while (!Stop)
            {
                try
                {
                    using (var s = new System.IO.FileStream(path, System.IO.FileMode.Open, System.IO.FileAccess.Read, System.IO.FileShare.Read))
                    {
                        s.Read(buffer, 0, buffer.Length);
                        System.Threading.Thread.Sleep(2);
                    }
                    Reads++;
                }
                catch (System.IO.IOException) { }
                catch (System.UnauthorizedAccessException) { }
                System.Threading.Thread.Sleep(10);
            }
        });
        thread.IsBackground = true;
        thread.Start();
    }
}
"@
# The add-in's own values: the folder name comes from its RevitServiceLink.App, never spelt here.
$library = [Reflection.Assembly]::LoadFrom((Join-Path (Split-Path $Dll) 'CEM_CSharpExtended.Connection.Service.dll'))
$app = $asm.GetType('CEM_RevitMCP.Core.RevitServiceLink').GetField('App', $static).GetValue($null)
$result.app = [ordered]@{ folder = $app.Folder; route = $app.RoutePrefix; port = $app.LocalPort; product = $app.Product; application = $app.Application }
$result.calls = $asm.GetType('CEM_RevitMCP.Core.RevitServiceLink').GetField('ConcurrentCalls', $static).GetValue($null)

# --- The button: what a press does first, by whether this Revit is attached and whether the local port is its own, and what
# it says when it did not connect. As char codes: Windows PowerShell prints in the console's code page.
$button = $asm.GetType('CEM_RevitMCP.Core.ButtonPress')
if ($button) {
  $result.press = [ordered]@{}
  foreach ($attached in $true, $false) {
    foreach ($port in $true, $false) { $result.press["$attached,$port"] = [string]$button.GetMethod('First').Invoke($null, @($attached, $port)) }
  }
  $outcomes = $library.GetType('CEM_CSharpExtended.Connection.Service.CemServiceLinkOutcome')
  $result.said = [ordered]@{ closed = [int[]][char[]]$button.GetField('Closed').GetValue($null) }
  foreach ($port in $true, $false) {
    foreach ($outcome in 'Unreachable', 'SignInNeeded') {
      $text = $button.GetMethod('NotConnected').Invoke($null, @($port, [Enum]::Parse($outcomes, $outcome), 'https://servicio', 'motivo'))
      $result.said["$(if ($port) { 'port' } else { 'none' }),$outcome"] = [int[]][char[]]$text
    }
  }
}

$folderType = $library.GetType('CEM_CSharpExtended.Connection.Service.CemProtectedFolder')
$instance = [Reflection.BindingFlags]'NonPublic, Public, Instance'
$scratch = $folderType.GetConstructor($instance, $null, [type[]]@([string], [string]), $null)
$protected = if ($scratch) { $scratch.Invoke(@($Root, $app.Folder)) }
$write = if ($protected) { $folderType.GetMethod('Write', $instance, $null, [type[]]@([string], [string]), $null) }
$result.writeSeam = [bool]$write
$Folder = if ($protected) { $protected.FullPath } else { Join-Path $Root 'none' }
$result.folder = $Folder
$file = Join-Path $Folder 'token'
$failures = 0
$firstError = $null
$last = $null
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 32
$clock = [Diagnostics.Stopwatch]::StartNew()
if ($write) {
  [TokenReader]::Start($file)
  for ($i = 0; $i -lt $Issues; $i++) {
    $rng.GetBytes($bytes)
    $hex = -join ($bytes | ForEach-Object { $_.ToString('x2') })
    try { $write.Invoke($protected, @('token', $hex)) | Out-Null; $last = $hex }
    catch { $failures++; if (-not $firstError) { $firstError = $_.Exception.InnerException.Message } }
  }
  [TokenReader]::Stop = $true
}
Set-Content -Path $StopFile -Value 'stop'
Start-Sleep -Milliseconds 100
$result.ms = $clock.ElapsedMilliseconds
$result.issues = $Issues
$result.failures = $failures
$result.firstError = $firstError
$result.dotnetReads = [TokenReader]::Reads
if (Test-Path $file) {
  $result.lastMatches = ([IO.File]::ReadAllText($file) -ceq $last)
  $acl = Get-Acl $file
  $result.protected = $acl.AreAccessRulesProtected
  $result.identities = @($acl.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value })
}
$result.entries = @(Get-ChildItem $Folder -Force -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
$result.user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$result | ConvertTo-Json -Compress -Depth 4
