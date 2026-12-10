[CmdletBinding()]
param([switch] $Release, [switch] $Firebase, [switch] $Offline, [string] $BackendOrigin, [string] $GradlePath)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $env:ANDROID_HOME) { $env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
if (-not (Test-Path -LiteralPath $env:ANDROID_HOME)) { throw 'Set ANDROID_HOME to your Android SDK.' }
if (-not $env:JAVA_HOME) {
    $studioJava = Join-Path $env:ProgramFiles 'Android\Android Studio\jbr'
    if (Test-Path -LiteralPath $studioJava) { $env:JAVA_HOME = $studioJava }
}
if ($Release) {
    foreach ($variable in @('FLOODSENTINEL_ANDROID_KEYSTORE', 'FLOODSENTINEL_ANDROID_STORE_PASSWORD',
        'FLOODSENTINEL_ANDROID_KEY_ALIAS', 'FLOODSENTINEL_ANDROID_KEY_PASSWORD')) {
        if (-not (Test-Path "Env:$variable")) { throw "Set $variable for a signed release APK." }
    }
}
Push-Location (Join-Path $root 'apps\android')
try {
    if (-not $GradlePath) { $GradlePath = Join-Path (Get-Location) 'gradlew.bat' }
    $arguments = @(if ($Release) { 'assembleRelease' } else { 'assembleDebug' })
    if ($Firebase) {
        if (-not (Test-Path -LiteralPath 'app\google-services.json')) { throw 'Place google-services.json in apps/android/app first.' }
        $arguments += '-PenableFirebase=true'
    }
    if ($BackendOrigin) { $arguments += "-PbackendOrigin=$BackendOrigin" }
    if ($Offline) { $arguments += '--offline' }
    & $GradlePath @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Android build failed.' }
    $apk = if ($Release) { 'app\build\outputs\apk\release\app-release.apk' } else { 'app\build\outputs\apk\debug\app-debug.apk' }
    Get-Item -LiteralPath $apk | Select-Object -ExpandProperty FullName
} finally { Pop-Location }
