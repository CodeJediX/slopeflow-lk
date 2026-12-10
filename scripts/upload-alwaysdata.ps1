[CmdletBinding()]
param(
    [Parameter(Mandatory)] [ValidatePattern('^[a-z0-9][a-z0-9-]{0,62}$')] [string] $Account,
    [string] $SshUser,
    [string] $IdentityFile,
    [string] $Python = 'python'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $SshUser) { $SshUser = $Account }
if ($SshUser -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$') { throw 'Invalid SSH user.' }

$archive = Join-Path $root 'build\hosting\floodsentinel.tar.gz'
& $Python (Join-Path $PSScriptRoot 'prepare-hosting.py') --output $archive
if ($LASTEXITCODE -ne 0) { throw 'Could not package the hosting files.' }

$digest = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
$server = "$SshUser@ssh-$Account.alwaysdata.net"
$sshOptions = @('-o', 'BatchMode=yes')
if ($IdentityFile) {
    $sshOptions += @('-i', (Resolve-Path -LiteralPath $IdentityFile).Path, '-o', 'IdentitiesOnly=yes')
}
& ssh @sshOptions $server 'umask 077; mkdir -p "$HOME/floodsentinel/incoming"'
if ($LASTEXITCODE -ne 0) { throw 'SSH login failed. Check the registered SSH key and verified host fingerprint.' }
& scp @sshOptions $archive "$($server):floodsentinel/incoming/$digest.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'Could not upload the hosting package.' }

$remote = @'
set -eu
site="$HOME/floodsentinel"
bootstrap="$(mktemp "$site/incoming/bootstrap.XXXXXX")"
trap 'rm -f -- "$bootstrap"' EXIT
tar -xOzf "$site/incoming/__DIGEST__.tar.gz" deploy/alwaysdata/install.sh > "$bootstrap"
sh "$bootstrap" "__DIGEST__"
'@
& ssh @sshOptions $server $remote.Replace('__DIGEST__', $digest).Replace([string][char]13, '')
if ($LASTEXITCODE -ne 0) { throw 'The hosted release failed validation.' }
Write-Output "Release uploaded for https://$Account.alwaysdata.net"
