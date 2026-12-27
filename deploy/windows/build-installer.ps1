[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Archive,
    [string] $Compiler,
    [string] $OutputDir,
    [string] $WindWakerArchive
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'PowerShell 7 or later is required.' }

$archivePath = (Resolve-Path -LiteralPath $Archive).Path
if ((Get-Item -LiteralPath $archivePath).PSIsContainer) { throw "Archive must be a ZIP file: $archivePath" }
$installerSource = Join-Path $PSScriptRoot 'randopolis.iss'
if (-not (Test-Path -LiteralPath $installerSource -PathType Leaf)) { throw "Installer source is missing: $installerSource" }
$installerSource = (Resolve-Path -LiteralPath $installerSource).Path

if ($Compiler) {
    if (Test-Path -LiteralPath $Compiler -PathType Leaf) { $compilerPath = (Resolve-Path -LiteralPath $Compiler).Path }
    else { $compilerPath = (Get-Command $Compiler -CommandType Application -ErrorAction Stop).Source }
}
else {
    $pf86 = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFilesX86)
    $pf = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFiles)
    $local = Join-Path ([Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)) 'Programs'
    $compilerPath = @(
        (Join-Path $pf86 'Inno Setup 6\ISCC.exe'),
        (Join-Path $pf 'Inno Setup 6\ISCC.exe'),
        (Join-Path $local 'Inno Setup 6\ISCC.exe')
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
    if (-not $compilerPath) {
        $compilerCommand = Get-Command ISCC.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($compilerCommand) { $compilerPath = $compilerCommand.Source }
    }
    if (-not $compilerPath) { throw 'Inno Setup 6 ISCC.exe was not found. Pass its path with -Compiler.' }
    $compilerPath = (Resolve-Path -LiteralPath $compilerPath).Path
}

if (-not $OutputDir) { $OutputDir = Join-Path $PSScriptRoot '..\..\setups' }
$outputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir)
if (Test-Path -LiteralPath $outputPath -PathType Leaf) { throw "Output path is a file: $outputPath" }
New-Item -ItemType Directory -Path $outputPath -Force | Out-Null
$outputPath = (Resolve-Path -LiteralPath $outputPath).Path
if (Test-Path -LiteralPath (Join-Path $outputPath 'Randopolis-Setup-win-x64.exe.sig')) {
    throw 'A signed release already exists here. Choose a new -OutputDir to preserve the tested installer.'
}

function Test-X64Pe([string] $Path) {
    $stream = [IO.File]::OpenRead($Path)
    try {
        if ($stream.Length -lt 0x40) { return $false }
        $reader = [IO.BinaryReader]::new($stream)
        if ($reader.ReadUInt16() -ne 0x5A4D) { return $false }
        $stream.Position = 0x3C
        $offset = $reader.ReadInt32()
        if ($offset -lt 0x40 -or $offset -gt ($stream.Length - 6)) { return $false }
        $stream.Position = $offset
        return $reader.ReadUInt32() -eq 0x00004550 -and $reader.ReadUInt16() -eq 0x8664
    }
    finally { $stream.Dispose() }
}

function Add-WindWakerPatcher([string] $ArchivePath, [string] $PayloadPath) {
    $patcherName = 'The Wind Waker Archipelago Randomizer.exe'
    # Keep the executable hash in sync with _PATCHER_SHA256 in LauncherWindWaker.py.
    $patcherHash = '71ed5bc599b8ee71b55f770abf445acb79402e94125ddf454c0cb99578d27776'
    $archiveHash = '6f697fd0f62e51f21605f03c14cb4a206a5540cdd4b5756b61726a6b6b3945fe'
    $toolPath = Join-Path $PayloadPath 'tools/WindWaker'
    if (-not (Test-Path -LiteralPath $ArchivePath -PathType Leaf)) { throw 'The Wind Waker 2.6.0 ZIP is missing. Pass -WindWakerArchive.' }
    $noticePath = Join-Path $PSScriptRoot 'windwaker'
    $notices = @('LICENSE.txt', 'NOTICE.txt', 'GPL-3.txt', 'LGPL-3.txt')
    foreach ($notice in $notices) {
        $file = Get-Item -LiteralPath (Join-Path $noticePath $notice)
        if ($file.PSIsContainer -or $file.Length -eq 0 -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Invalid Wind Waker notice: $notice"
        }
    }

    $stream = [IO.File]::Open((Resolve-Path -LiteralPath $ArchivePath).Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    try {
        if ($stream.Length -ne 76168411) { throw 'Unexpected Wind Waker ZIP size.' }
        $actualHash = (Get-FileHash -InputStream $stream -Algorithm SHA256).Hash
        if ($actualHash -ne $archiveHash) { throw 'Unexpected Wind Waker ZIP SHA256.' }
        $stream.Position = 0
        $zip = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Read, $true)
        try {
            $entry = $zip.GetEntry($patcherName)
            if (-not $entry -or $entry.Length -ne 76672731) { throw 'The verified ZIP is missing the expected Wind Waker executable.' }
            New-Item -ItemType Directory -Path $toolPath -Force | Out-Null
            $patcher = Join-Path $toolPath $patcherName
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $patcher, $false)
            if ((Get-FileHash -LiteralPath $patcher -Algorithm SHA256).Hash -ne $patcherHash -or
                -not (Test-X64Pe $patcher)) { throw 'Wind Waker executable failed SHA256 or x64 validation.' }
        }
        finally { $zip.Dispose() }
    }
    finally { $stream.Dispose() }
    foreach ($notice in $notices) {
        [IO.File]::Copy((Join-Path $noticePath $notice), (Join-Path $toolPath $notice), $false)
    }
}

$tempRoot = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path.TrimEnd([char[]]@('\', '/'))
$buildRoot = Join-Path $tempRoot ("Randopolis Installer Build-{0}" -f [guid]::NewGuid().ToString('N'))
$ownsBuildRoot = $false
try {
    New-Item -ItemType Directory -Path $buildRoot | Out-Null
    $ownsBuildRoot = $true
    $buildRoot = (Resolve-Path -LiteralPath $buildRoot).Path
    if (-not [string]::Equals([IO.Path]::GetDirectoryName($buildRoot), $tempRoot, [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path -Leaf $buildRoot) -notmatch '^Randopolis Installer Build-[0-9a-f]{32}$') {
        throw "Unexpected temporary build directory: $buildRoot"
    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $payload = Join-Path $buildRoot 'payload'
    $payloadPrefix = [IO.Path]::GetFullPath($payload).TrimEnd([char[]]@('\', '/')) + [IO.Path]::DirectorySeparatorChar
    $zip = [IO.Compression.ZipFile]::OpenRead($archivePath)
    try {
        $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        $files = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        $entries = foreach ($entry in $zip.Entries) {
            $path = $entry.FullName.Replace('\', '/')
            $isDirectory = $path.EndsWith('/') -or ($entry.ExternalAttributes -band 0x10) -ne 0 -or
                ((($entry.ExternalAttributes -shr 16) -band 0xF000) -eq 0x4000)
            $path = $path.TrimEnd('/')
            $parts = $path.Split('/')
            if (-not $path -or $path.StartsWith('/') -or [IO.Path]::IsPathRooted($path.Replace('/', '\')) -or
                ($parts | Where-Object { -not $_ -or $_ -in @('.', '..') -or $_ -match '[<>:"|?*\x00-\x1F]' -or $_.EndsWith('.') -or $_.EndsWith(' ') -or $_ -match '^(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$' })) {
                throw "Unsafe ZIP entry path: $($entry.FullName)"
            }
            if (-not $seen.Add($path)) { throw "Duplicate ZIP entry path: $path" }
            if ((($entry.ExternalAttributes -shr 16) -band 0xF000) -eq 0xA000) { throw "ZIP symbolic links are not allowed: $path" }
            $destination = [IO.Path]::GetFullPath((Join-Path $payload ($parts -join [IO.Path]::DirectorySeparatorChar)))
            if (-not $destination.StartsWith($payloadPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw "ZIP path escapes payload: $path" }
            if (-not $isDirectory) { [void]$files.Add($path) }
            $path
        }
        if (-not $entries) { throw 'The ZIP archive is empty.' }
        foreach ($path in $entries) {
            $parent = [IO.Path]::GetDirectoryName($path.Replace('/', [IO.Path]::DirectorySeparatorChar))
            while ($parent) {
                $parent = $parent.Replace('\', '/')
                if ($files.Contains($parent)) { throw "ZIP file is also used as a parent directory: $parent" }
                $parent = [IO.Path]::GetDirectoryName($parent.Replace('/', [IO.Path]::DirectorySeparatorChar))
            }

            $name = [IO.Path]::GetFileName($path)
            $ext = [IO.Path]::GetExtension($name).ToLowerInvariant()
            if ($ext -in @('.rpkey', '.pfx', '.p12', '.key')) {
                throw "Signing keys do not belong in the Windows distribution: $path"
            }
            $parts = $path.Split('/')
            if ($files.Contains($path) -and ($name -like 'Archipelago*.exe' -or $path -eq 'RandopolisLauncher.exe')) {
                throw "Portable archive still contains a retired executable: $path"
            }
            if ($parts[0] -in @('output', 'uploads', 'WindWaker') -or $parts -contains 'custom_worlds' -or
                $parts -contains 'logs' -or $parts -contains '.archipelago' -or
                $ext -in @('.log', '.archipelago', '.apsave', '.aptww', '.db3', '.sqlite', '.sqlite3')) {
                throw "Portable archive contains local user data: $path"
            }
            if ($name -match '^(?i:host)\.(?:ya?ml)$' -or
                ($name -match '^(?i:settings)(?:[_-].*)?\.(?:json|ya?ml|toml|ini)$' -and $path -ine 'data/settings_kivy.json')) {
                throw "Portable archive contains user configuration: $path"
            }
            if ($ext -in @('.yaml', '.yml') -and
                $path -ine 'data/options.yaml' -and $path -ine 'SNI/apps.yaml' -and $path -ine 'SNI/snfm_config_example.yaml' -and
                -not $path.StartsWith('Players/Templates/', [StringComparison]::OrdinalIgnoreCase)) {
                throw "User YAML is only allowed in Players/Templates: $path"
            }
            if ($ext -in @('.rom', '.nes', '.gb', '.gbc', '.gba', '.sfc', '.smc', '.n64', '.z64', '.v64', '.nds', '.3ds', '.cia', '.iso', '.wbfs', '.wud', '.wux', '.chd')) {
                throw "Portable archive contains a ROM: $path"
            }
            if ($ext -in @('.sav', '.srm', '.state', '.mss', '.dsv', '.sra', '.fla', '.eep', '.rtc', '.nv', '.bsv')) {
                throw "Portable archive contains a game save: $path"
            }
        }
    }
    finally { $zip.Dispose() }

    [IO.Compression.ZipFile]::ExtractToDirectory($archivePath, $payload)
    $binaries = @(
        'Randopolis.exe', 'RandopolisLauncherDebug.exe', 'python3.dll',
        'RandopolisServer.exe', 'RandopolisGenerate.exe', 'RandopolisOptionsCreator.exe',
        'RandopolisLttPAdjuster.exe', 'RandopolisOoTAdjuster.exe',
        'RandopolisAdventureClient.exe', 'RandopolisAHITClient.exe', 'RandopolisBizHawkClient.exe',
        'RandopolisChecksFinderClient.exe', 'RandopolisMMBN3Client.exe', 'RandopolisOoTClient.exe',
        'RandopolisSNIClient.exe', 'RandopolisTextClient.exe', 'RandopolisUndertaleClient.exe',
        'RandopolisZelda1Client.exe', 'RandopolisZillionClient.exe'
    )
    foreach ($required in $binaries + @(
        'lib/library.zip', 'LICENSE', 'frozen_application_license.txt', 'manifest.json', 'data/settings_kivy.json',
        'data/randopolis/mark.ico', 'data/randopolis/mark.png', 'data/randopolis/welcome.jpg'
    )) {
        $requiredPath = Join-Path $payload $required
        if (-not (Test-Path -LiteralPath $requiredPath -PathType Leaf) -or (Get-Item -LiteralPath $requiredPath).Length -eq 0) {
            throw "Portable archive is missing a required payload file: $required"
        }
        if ($required -in $binaries -and -not (Test-X64Pe $requiredPath)) {
            throw "$required must be a valid x64 Windows binary."
        }
    }
    try { $manifest = Get-Content -LiteralPath (Join-Path $payload 'manifest.json') -Raw | ConvertFrom-Json }
    catch { throw "Portable archive has an invalid manifest.json: $($_.Exception.Message)" }
    if (-not $manifest.version) { throw 'Portable archive manifest.json has no version.' }
    # Older portable distributions have no patcher marker and remain buildable.
    if (Test-Path -LiteralPath (Join-Path $payload 'tools/WindWaker')) {
        throw 'Portable archive must not contain files or user data in tools/WindWaker.'
    }
    if ($manifest.PSObject.Properties['wind_waker_patcher']) {
        $marker = $manifest.wind_waker_patcher
        if ($marker -isnot [string] -or $marker -cne '2.6.0') { throw 'Unsupported Wind Waker patcher version in manifest.json.' }
        if (-not $WindWakerArchive) {
            $WindWakerArchive = Join-Path ([IO.Path]::GetDirectoryName($archivePath)) 'wwrando_ap-2.6.0-windows.zip'
        }
    }
    if ($WindWakerArchive) { Add-WindWakerPatcher $WindWakerArchive $payload }
    $buildOutput = Join-Path $buildRoot 'out'
    New-Item -ItemType Directory -Path $buildOutput | Out-Null
    $compilerArgs = @("/DPayloadDir=$payload", "/O$buildOutput")
    # Pre-updater portable archives can still be packaged for a manual installation.
    # Their engine-only version cannot be signed as a Randopolis release.
    if ($manifest.PSObject.Properties['randopolis_tag']) {
        $tag = $manifest.randopolis_tag
        if ($tag -isnot [string] -or $tag -cnotmatch '\AV(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2}(-beta\.[1-9][0-9]{0,8})?\z') {
            throw 'Invalid Randopolis release tag in manifest.json. Expected e.g. V1.1.0 or V1.1.0-beta.1.'
        }
        $compilerArgs += "/DRandopolisTag=$tag"
    }
    $compilerArgs += $installerSource
    & $compilerPath @compilerArgs
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup compiler failed with exit code $LASTEXITCODE." }
    # Let the installer source define both the display name and the filename.
    $installers = @(Get-ChildItem -LiteralPath $buildOutput -File -Filter 'Randopolis-Setup-win-x64.exe')
    if ($installers.Count -ne 1 -or $installers[0].Length -eq 0) {
        throw "Expected Randopolis-Setup-win-x64.exe in $buildOutput."
    }

    $installer = $installers[0]
    $outputExe = Join-Path $outputPath $installer.Name
    if (Test-Path -LiteralPath "$outputExe.sig") {
        throw 'A signed release already exists here. Choose a new -OutputDir to preserve the tested installer.'
    }
    Copy-Item -LiteralPath $installer.FullName -Destination $outputExe -Force
    $hash = (Get-FileHash -LiteralPath $outputExe -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText("$outputExe.sha256", "$hash  $($installer.Name)`n", [Text.UTF8Encoding]::new($false))
    Write-Output $outputExe
    Write-Output "$outputExe.sha256"
}
finally {
    if ($ownsBuildRoot -and (Test-Path -LiteralPath $buildRoot -PathType Container)) {
        $root = [IO.Path]::GetFullPath((Resolve-Path -LiteralPath $buildRoot).Path).TrimEnd([char[]]@('\', '/'))
        if ([string]::Equals([IO.Path]::GetDirectoryName($root), $tempRoot, [StringComparison]::OrdinalIgnoreCase) -and
            [IO.Path]::GetFileName($root) -match '^Randopolis Installer Build-[0-9a-f]{32}$' -and
            ((Get-Item -LiteralPath $root -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) {
            Remove-Item -LiteralPath $root -Recurse -Force
        }
        else { Write-Warning "Temporary build cleanup skipped after a path guard failed: $root" }
    }
}
