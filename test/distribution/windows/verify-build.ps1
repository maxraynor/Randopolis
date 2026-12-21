[CmdletBinding()]
param()

. (Join-Path $PSScriptRoot 'common.ps1')
Assert-IsolatedWindowsRunner

function Get-RelativeFiles {
    param([Parameter(Mandatory)] [string] $Root)

    $rootPath = [IO.Path]::GetFullPath($Root)
    @(
        Get-ChildItem -LiteralPath $rootPath -File -Recurse -Force |
            ForEach-Object { [IO.Path]::GetRelativePath($rootPath, $_.FullName).Replace('\', '/') } |
            Sort-Object -CaseSensitive
    )
}

function Assert-SameList {
    param(
        [Parameter(Mandatory)] [string[]] $Expected,
        [Parameter(Mandatory)] [string[]] $Actual,
        [Parameter(Mandatory)] [string] $Description
    )

    $expectedText = $Expected -join "`n"
    $actualText = $Actual -join "`n"
    if (-not [string]::Equals($expectedText, $actualText, [StringComparison]::Ordinal)) {
        $expectedSet = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
        $actualSet = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
        foreach ($entry in $Expected) { [void] $expectedSet.Add($entry) }
        foreach ($entry in $Actual) { [void] $actualSet.Add($entry) }
        $missing = @($Expected | Where-Object { -not $actualSet.Contains($_) })
        $extra = @($Actual | Where-Object { -not $expectedSet.Contains($_) })
        throw "$Description differ. Missing: [$($missing -join ', ')]; unexpected: [$($extra -join ', ')]"
    }
}

function Write-PortableDistribution {
    param(
        [Parameter(Mandatory)] [string] $BuildDirectory,
        [Parameter(Mandatory)] [string] $DistributionDirectory,
        [Parameter(Mandatory)] [string[]] $ExpectedTemplates
    )

    New-Item -ItemType Directory -Path $DistributionDirectory -Force | Out-Null
    $portableName = 'Randopolis-win-x64.zip'
    $portablePath = Join-Path $DistributionDirectory $portableName
    $stagingPath = Join-Path $DistributionDirectory (".$portableName.$([guid]::NewGuid().ToString('N')).tmp")
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::Open($stagingPath, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($directory in Get-ChildItem -LiteralPath $BuildDirectory -Directory -Recurse -Force | Sort-Object FullName) {
            $relative = [IO.Path]::GetRelativePath($BuildDirectory, $directory.FullName).Replace('\', '/') + '/'
            [void] $zip.CreateEntry($relative)
        }
        foreach ($file in Get-ChildItem -LiteralPath $BuildDirectory -File -Recurse -Force | Sort-Object FullName) {
            $relative = [IO.Path]::GetRelativePath($BuildDirectory, $file.FullName).Replace('\', '/')
            $entry = $zip.CreateEntry($relative, [IO.Compression.CompressionLevel]::Optimal)
            $entryStream = $entry.Open()
            $fileStream = [IO.File]::OpenRead($file.FullName)
            try { $fileStream.CopyTo($entryStream) }
            finally {
                $fileStream.Dispose()
                $entryStream.Dispose()
            }
        }
    }
    finally { $zip.Dispose() }

    try {
        Move-Item -LiteralPath $stagingPath -Destination $portablePath -Force
        $actualHash = (Get-FileHash -LiteralPath $portablePath -Algorithm SHA256).Hash.ToLowerInvariant()
        [IO.File]::WriteAllText("$portablePath.sha256", "$actualHash  $portableName`n", [Text.UTF8Encoding]::new($false))
        $checksum = [IO.File]::ReadAllText("$portablePath.sha256").Trim()
        if ($checksum -cne "$actualHash  $portableName") { throw 'Portable ZIP checksum did not round-trip.' }

        $archive = [IO.Compression.ZipFile]::OpenRead($portablePath)
        try {
            $archiveTemplates = @(
                $archive.Entries |
                    Where-Object { -not $_.FullName.EndsWith('/') -and $_.FullName.StartsWith('Players/Templates/', [StringComparison]::OrdinalIgnoreCase) } |
                    ForEach-Object { $_.FullName.Substring('Players/Templates/'.Length) } |
                    Sort-Object -CaseSensitive
            )
        }
        finally { $archive.Dispose() }
        Assert-SameList -Expected $ExpectedTemplates -Actual $archiveTemplates -Description 'Portable ZIP player template list'
        Write-Host "Portable distribution: $portablePath"
        Write-Host "Portable SHA-256: $actualHash"
    }
    finally {
        if (Test-Path -LiteralPath $stagingPath) { Remove-Item -LiteralPath $stagingPath -Force }
    }
}

$workspace = (Resolve-Path -LiteralPath $env:GITHUB_WORKSPACE).Path
$buildRoot = Join-Path $workspace 'build'
if (-not (Test-Path -LiteralPath $buildRoot -PathType Container)) {
    throw "Expected setup.py output directory is missing: $buildRoot"
}
$buildDirs = @(Get-ChildItem -LiteralPath $buildRoot -Directory -Filter 'exe.*')
if ($buildDirs.Count -ne 1) {
    throw "Expected exactly one build/exe.* directory; found $($buildDirs.Count)."
}
$buildDir = $buildDirs[0].FullName
$templateDir = Join-Path $buildDir 'Players/Templates'
foreach ($required in @(
    $templateDir,
    (Join-Path $buildDir 'msvcp140.dll'),
    (Join-Path $buildDir 'vcruntime140.dll'),
    (Join-Path $buildDir 'vcruntime140_1.dll'),
    (Join-Path $buildDir 'RandopolisLauncherDebug.exe'),
    (Join-Path $buildDir 'RandopolisGenerate.exe')
)) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Built distribution is missing: $required" }
}

$expectedPackagedTemplates = Get-RelativeFiles -Root $templateDir
if ($expectedPackagedTemplates.Count -eq 0 -or
    $expectedPackagedTemplates -notcontains 'meta.yaml' -or
    $expectedPackagedTemplates -notcontains 'VVVVVV.yaml') {
    throw 'Built distribution templates must include meta.yaml and VVVVVV.yaml.'
}
$expectedGeneratedTemplates = @($expectedPackagedTemplates | Where-Object { $_ -cne 'meta.yaml' })

# Capture the clean built payload before running any smoke executable.
$distDir = Join-Path $workspace 'dist'
Write-PortableDistribution -BuildDirectory $buildDir -DistributionDirectory $distDir `
    -ExpectedTemplates $expectedPackagedTemplates

$runnerTemp = (Resolve-Path -LiteralPath $env:RUNNER_TEMP).Path.TrimEnd([char[]]@('\', '/'))
$smokeRoot = Join-Path $runnerTemp ("Randopolis Windows Smoke Copy-{0}" -f [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $smokeRoot | Out-Null
try {
    $smokeContainer = Join-Path $smokeRoot 'payload'
    New-Item -ItemType Directory -Path $smokeContainer | Out-Null
    Copy-Item -LiteralPath $buildDir -Destination $smokeContainer -Recurse -Force
    $smokeDir = Join-Path $smokeContainer (Split-Path -Leaf $buildDir)
    if (-not (Test-Path -LiteralPath $smokeDir -PathType Container)) {
        throw "Could not create the isolated smoke-test copy of $buildDir."
    }
    $smokeTemplates = Join-Path $smokeDir 'Players/Templates'
    $smokeLauncher = Join-Path $smokeDir 'RandopolisLauncherDebug.exe'
    $smokeGenerator = Join-Path $smokeDir 'RandopolisGenerate.exe'

    $metadataAtBuildRoot = Join-Path $smokeDir 'meta.yaml'
    if (Test-Path -LiteralPath $metadataAtBuildRoot) {
        throw "Unexpected metadata already exists in smoke copy: $metadataAtBuildRoot"
    }
    Copy-Item -LiteralPath (Join-Path $smokeTemplates 'meta.yaml') -Destination $metadataAtBuildRoot
    Remove-Item -LiteralPath $smokeTemplates -Recurse -Force
    Invoke-CheckedProcess -FilePath $smokeLauncher -WorkingDirectory $smokeDir `
        -Arguments @('Generate Template Options', '--', '--skip_open_folder') -TimeoutSeconds 120
    $generatedTemplates = Get-RelativeFiles -Root $smokeTemplates
    Assert-SameList -Expected $expectedGeneratedTemplates -Actual $generatedTemplates -Description 'Generated player template list'
    Remove-Item -LiteralPath $metadataAtBuildRoot -Force
    Copy-Item -LiteralPath (Join-Path $templateDir 'meta.yaml') -Destination $smokeTemplates
    $restoredTemplates = Get-RelativeFiles -Root $smokeTemplates
    Assert-SameList -Expected $expectedPackagedTemplates -Actual $restoredTemplates -Description 'Restored smoke-copy player template list'

    $generationRoot = Join-Path $smokeRoot 'generation'
    $generationPlayers = Join-Path $generationRoot 'Players'
    $generationOutput = Join-Path $generationRoot 'output'
    New-Item -ItemType Directory -Path $generationPlayers -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $smokeTemplates 'VVVVVV.yaml') -Destination $generationPlayers
    Copy-Item -LiteralPath (Join-Path $smokeTemplates 'meta.yaml') -Destination (Join-Path $generationPlayers 'meta.yaml')
    Invoke-CheckedProcess -FilePath $smokeGenerator -WorkingDirectory $smokeDir -TimeoutSeconds 300 -Arguments @(
        '--player_files_path', $generationPlayers,
        '--meta_file_path', (Join-Path $generationPlayers 'meta.yaml'),
        '--outputpath', $generationOutput,
        '--seed', '20261221'
    )
    $generatedArchives = @(Get-ChildItem -LiteralPath $generationOutput -File -Filter '*.zip')
    if ($generatedArchives.Count -ne 1 -or $generatedArchives[0].Length -le 0) {
        throw "VVVVVV generation did not produce exactly one non-empty seed archive (found $($generatedArchives.Count))."
    }
    Write-Host "VVVVVV generation produced $($generatedArchives[0].Name) ($($generatedArchives[0].Length) bytes)."
}
finally {
    $resolvedSmokeRoot = [IO.Path]::GetFullPath((Resolve-Path -LiteralPath $smokeRoot).Path).TrimEnd([char[]]@('\', '/'))
    if ([string]::Equals([IO.Path]::GetDirectoryName($resolvedSmokeRoot), $runnerTemp, [StringComparison]::OrdinalIgnoreCase) -and
        [IO.Path]::GetFileName($resolvedSmokeRoot) -match '^Randopolis Windows Smoke Copy-[0-9a-f]{32}$' -and
        ((Get-Item -LiteralPath $resolvedSmokeRoot -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) {
        Remove-Item -LiteralPath $resolvedSmokeRoot -Recurse -Force
    }
    else {
        Write-Warning "Smoke-copy cleanup skipped after a path guard failed: $resolvedSmokeRoot"
    }
}
