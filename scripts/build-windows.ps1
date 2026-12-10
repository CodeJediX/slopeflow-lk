[CmdletBinding()]
param([string] $OfflineRuntime)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$hostProject = Join-Path $root 'apps\windows'
if (-not $OfflineRuntime) {
    Push-Location $hostProject
    try {
        if (Test-Path -LiteralPath 'package-lock.json') { npm.cmd ci }
        else { npm.cmd install }
        if ($LASTEXITCODE -ne 0) { throw 'Electron dependency install failed.' }
        npm.cmd run make -- --arch=x64
        if ($LASTEXITCODE -ne 0) { throw 'Electron Forge packaging failed.' }
    } finally { Pop-Location }
    return
}

$offlinePath = (Resolve-Path -LiteralPath $OfflineRuntime).Path
$electronVersion = (Get-Content -LiteralPath (Join-Path $hostProject 'package.json') -Raw | ConvertFrom-Json).devDependencies.electron
if ((Split-Path -Leaf $offlinePath) -ne "electron-v$electronVersion-win32-x64.zip") {
    throw "Use the official Electron $electronVersion Windows x64 runtime ZIP."
}
$output = Join-Path $root 'build\windows'
$stage = Join-Path $output ([Guid]::NewGuid().ToString('N'))
$app = Join-Path $stage 'SlopeFlowLK-win32-x64'
New-Item -ItemType Directory -Force -Path $app | Out-Null
[System.IO.Compression.ZipFile]::ExtractToDirectory($offlinePath, $app)
Rename-Item -LiteralPath (Join-Path $app 'electron.exe') -NewName 'SlopeFlowLK.exe'
$resources = Join-Path $app 'resources\app'
New-Item -ItemType Directory -Path $resources | Out-Null
Copy-Item -LiteralPath (Join-Path $hostProject 'src') -Destination $resources -Recurse
Copy-Item -LiteralPath (Join-Path $hostProject 'package.json') -Destination $resources

$compiler = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $compiler)) { throw 'The .NET Framework C# compiler is required for offline packaging.' }
$installer = Join-Path $stage 'SlopeFlowLKSetup.exe'
$icon = Join-Path $hostProject 'src\renderer\assets\slopeflow.ico'
$compileArguments = @('/nologo', '/target:winexe', '/platform:x64', "/out:$installer",
    "/win32icon:$icon",
    '/r:System.Windows.Forms.dll', '/r:System.IO.Compression.dll', '/r:System.IO.Compression.FileSystem.dll',
    (Join-Path $PSScriptRoot 'WindowsInstaller.cs'))
& $compiler @compileArguments
if ($LASTEXITCODE -ne 0) { throw 'Offline installer compile failed.' }

$payload = Join-Path $stage 'payload.zip'
[System.IO.Compression.ZipFile]::CreateFromDirectory($app, $payload, [System.IO.Compression.CompressionLevel]::Fastest, $false)
$inputStream = [System.IO.File]::OpenRead($payload)
$outputStream = [System.IO.File]::Open($installer, [System.IO.FileMode]::Append)
try {
    $inputStream.CopyTo($outputStream)
    $footer = [BitConverter]::GetBytes([long] $inputStream.Length)
    $outputStream.Write($footer, 0, $footer.Length)
} finally {
    $outputStream.Dispose()
    $inputStream.Dispose()
}
Remove-Item -LiteralPath $payload
Copy-Item -LiteralPath $installer -Destination (Join-Path $output 'SlopeFlowLKSetup.exe') -Force
Remove-Item -LiteralPath $installer
Write-Output "Installer: $(Join-Path $output 'SlopeFlowLKSetup.exe')"
Write-Output "Portable app: $(Join-Path $app 'SlopeFlowLK.exe')"
