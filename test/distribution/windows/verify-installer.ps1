[CmdletBinding()]
param()

. (Join-Path $PSScriptRoot 'common.ps1')

$baselineUri = 'https://github.com/maxraynor/Randopolis/releases/download/V1.0.0/Randopolis-Setup-win-x64.exe'
$baselineSha256 = 'b3d134dfc26ff410beff4aed99ad0e4acee3f7098ab4401e00fc7fb86df71810'
$installerName = 'Randopolis-Setup-win-x64.exe'
$portableName = 'Randopolis-win-x64.zip'

function Get-RunnerTempRoot {
    if (-not $env:RUNNER_TEMP -or -not (Test-Path -LiteralPath $env:RUNNER_TEMP -PathType Container)) {
        throw 'RUNNER_TEMP is not an existing directory.'
    }
    (Resolve-Path -LiteralPath $env:RUNNER_TEMP).Path.TrimEnd([char[]]@('\', '/'))
}

function New-IsolatedTestRoot {
    param([Parameter(Mandatory)] [string] $RunnerTemp)

    $path = Join-Path $RunnerTemp ("Randopolis Windows Installer Test-{0}" -f [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $path | Out-Null
    $resolved = (Resolve-Path -LiteralPath $path).Path.TrimEnd([char[]]@('\', '/'))
    if (-not [string]::Equals([IO.Path]::GetDirectoryName($resolved), $RunnerTemp, [StringComparison]::OrdinalIgnoreCase) -or
        [IO.Path]::GetFileName($resolved) -notmatch '^Randopolis Windows Installer Test-[0-9a-f]{32}$' -or
        ((Get-Item -LiteralPath $resolved -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Unsafe installer-test root: $resolved"
    }
    $resolved
}

function Get-VerifiedChecksum {
    param(
        [Parameter(Mandatory)] [string] $ArtifactPath,
        [Parameter(Mandatory)] [string] $ArtifactName
    )

    if (-not (Test-Path -LiteralPath $ArtifactPath -PathType Leaf)) {
        throw "Required build artifact is missing: $ArtifactPath"
    }
    $checksumPath = "$ArtifactPath.sha256"
    if (-not (Test-Path -LiteralPath $checksumPath -PathType Leaf)) {
        throw "Required checksum file is missing: $checksumPath"
    }
    $line = [IO.File]::ReadAllText($checksumPath).Trim()
    if ($line -notmatch '^(?<hash>[0-9a-fA-F]{64})\s{2}(?<name>[^\r\n]+)$' -or
        $Matches.name -cne $ArtifactName) {
        throw "Checksum file is malformed or names a different artifact: $checksumPath"
    }
    $expectedHash = $Matches.hash.ToLowerInvariant()
    $actualHash = (Get-FileHash -LiteralPath $ArtifactPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -cne $expectedHash) {
        throw "SHA-256 mismatch for $ArtifactName. Expected $expectedHash, got $actualHash."
    }
    $actualHash
}

function Get-RegistryProtocolState {
    param([Parameter(Mandatory)] [ValidateSet('randopolis', 'archipelago')] [string] $Scheme)

    $keyPath = "Software\Classes\$Scheme"
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($keyPath, $false)
    if (-not $key) { return $null }
    try {
        $commandKey = $key.OpenSubKey('shell\open\command', $false)
        $command = $null
        if ($commandKey) {
            try { $command = [string] $commandKey.GetValue('', $null) }
            finally { $commandKey.Dispose() }
        }
        [pscustomobject]@{
            Description = [string] $key.GetValue('', $null)
            HasProtocolMarker = $key.GetValueNames() -contains 'URL Protocol'
            Command = $command
        }
    }
    finally { $key.Dispose() }
}

function Assert-RandopolisProtocol {
    param([Parameter(Mandatory)] [string] $InstallDirectory)

    $state = Get-RegistryProtocolState -Scheme 'randopolis'
    if (-not $state) { throw 'The mandatory randopolis:// protocol was not registered under the CI user.' }
    $expectedCommand = '"' + (Join-Path $InstallDirectory 'Randopolis.exe') + '" --open-uri "%1"'
    if ($state.Description -cne 'URL:Randopolis' -or
        -not $state.HasProtocolMarker -or
        -not [string]::Equals($state.Command, $expectedCommand, [StringComparison]::OrdinalIgnoreCase)) {
        throw "randopolis:// registration does not point to the tested install. Description='$($state.Description)'; command='$($state.Command)'"
    }
    Write-Host 'Verified mandatory randopolis:// registration.'
}

function Assert-OptionalArchipelagoProtocol {
    param(
        [Parameter(Mandatory)] [string] $InstallDirectory,
        [Parameter(Mandatory)] [bool] $WasInitiallyFree
    )

    $state = Get-RegistryProtocolState -Scheme 'archipelago'
    if (-not $state) {
        if ($WasInitiallyFree) {
            throw 'The archipelago:// task was selected on a clean runner, but its optional registration was not created.'
        }
        Write-Host 'archipelago:// was already claimed before this test and remains optional.'
        return
    }
    $expectedCommand = '"' + (Join-Path $InstallDirectory 'Randopolis.exe') + '" --open-uri "%1"'
    if ([string]::Equals($state.Command, $expectedCommand, [StringComparison]::OrdinalIgnoreCase)) {
        Write-Host 'Verified optional archipelago:// registration.'
        return
    }
    if ($WasInitiallyFree) {
        throw "archipelago:// was free before the test but now points elsewhere: '$($state.Command)'"
    }
    Write-Host 'archipelago:// remains assigned to its pre-existing handler.'
}

function Assert-InstalledPayload {
    param([Parameter(Mandatory)] [string] $InstallDirectory)

    foreach ($relative in @(
        'Randopolis.exe',
        'RandopolisLauncherDebug.exe',
        'RandopolisGenerate.exe',
        'msvcp140.dll',
        'vcruntime140.dll',
        'vcruntime140_1.dll',
        'Players\Templates\VVVVVV.yaml'
    )) {
        $path = Join-Path $InstallDirectory $relative
        if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Item -LiteralPath $path).Length -le 0) {
            throw "Installed payload is missing or empty: $path"
        }
    }
}

function Get-Uninstaller {
    param([Parameter(Mandatory)] [string] $InstallDirectory)

    $uninstallers = @(Get-ChildItem -LiteralPath $InstallDirectory -File -Filter 'unins*.exe' -ErrorAction SilentlyContinue)
    if ($uninstallers.Count -ne 1) {
        throw "Expected one Inno Setup uninstaller under $InstallDirectory; found $($uninstallers.Count)."
    }
    $uninstallers[0].FullName
}

function Assert-ShortcutTarget {
    param(
        [Parameter(Mandatory)] [string] $ShortcutPath,
        [Parameter(Mandatory)] [string] $ExpectedTarget,
        [switch] $DirectoryTarget
    )

    if (-not (Test-Path -LiteralPath $ShortcutPath -PathType Leaf)) {
        throw "Expected shortcut is missing: $ShortcutPath"
    }
    $shell = New-Object -ComObject WScript.Shell
    try { $shortcut = $shell.CreateShortcut($ShortcutPath) }
    finally { [void] [Runtime.InteropServices.Marshal]::ReleaseComObject($shell) }
    $expected = [IO.Path]::GetFullPath($ExpectedTarget)
    try {
        $actual = [IO.Path]::GetFullPath([string] $shortcut.TargetPath)
        if (-not [string]::Equals($actual, $expected, [StringComparison]::OrdinalIgnoreCase)) {
            throw "Shortcut target mismatch at $ShortcutPath. Expected '$expected', got '$actual'."
        }
        if (-not $DirectoryTarget) {
            $expectedWorking = [IO.Path]::GetFullPath((Split-Path -Parent $ExpectedTarget))
            $actualWorking = [IO.Path]::GetFullPath([string] $shortcut.WorkingDirectory)
            if (-not [string]::Equals($actualWorking, $expectedWorking, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Shortcut working directory mismatch at $ShortcutPath. Expected '$expectedWorking', got '$actualWorking'."
            }
        }
    }
    finally { [void] [Runtime.InteropServices.Marshal]::ReleaseComObject($shortcut) }
}

function Add-PreservationSentinels {
    param([Parameter(Mandatory)] [string] $InstallDirectory)

    $token = [guid]::NewGuid().ToString('N')
    $sentinels = @(
        [pscustomobject]@{ RelativePath = "Players\CI-Preserved-$token.yaml"; Content = "# Randopolis installer CI sentinel $token`n" },
        [pscustomobject]@{ RelativePath = "output\CI-Preserved-$token.txt"; Content = "Randopolis installer CI sentinel $token`n" },
        [pscustomobject]@{ RelativePath = "custom_worlds\CI-Preserved-$token.apworld"; Content = "Not a real APWorld; CI preservation sentinel $token`n" }
    )
    foreach ($sentinel in $sentinels) {
        $path = Join-Path $InstallDirectory $sentinel.RelativePath
        if (Test-Path -LiteralPath $path) { throw "Sentinel path already exists before the test: $path" }
        New-Item -ItemType Directory -Path (Split-Path -Parent $path) -Force | Out-Null
        [IO.File]::WriteAllText($path, $sentinel.Content, [Text.UTF8Encoding]::new($false))
        $sentinel | Add-Member -NotePropertyName FullPath -NotePropertyValue $path
        $sentinel | Add-Member -NotePropertyName Hash -NotePropertyValue (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    @($sentinels)
}

function Assert-PreservationSentinels {
    param(
        [Parameter(Mandatory)] [object[]] $Sentinels,
        [Parameter(Mandatory)] [string] $Phase
    )

    foreach ($sentinel in $Sentinels) {
        if (-not (Test-Path -LiteralPath $sentinel.FullPath -PathType Leaf)) {
            throw "User file was lost during ${Phase}: $($sentinel.RelativePath)"
        }
        $actualHash = (Get-FileHash -LiteralPath $sentinel.FullPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -cne $sentinel.Hash) {
            throw "User file content changed during ${Phase}: $($sentinel.RelativePath)"
        }
    }
    Write-Host "Verified user files in Players, output, and custom_worlds after $Phase."
}

function Install-Silently {
    param(
        [Parameter(Mandatory)] [string] $InstallerPath,
        [Parameter(Mandatory)] [string] $TestRoot,
        [Parameter(Mandatory)] [string] $InstallDirectory,
        [string[]] $Tasks = @()
    )

    $arguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/DIR=$InstallDirectory")
    if ($Tasks.Count -gt 0) { $arguments += "/TASKS=$($Tasks -join ',')" }
    $logLabel = (([IO.Path]::GetFileNameWithoutExtension($InstallerPath) + '-' + [IO.Path]::GetFileName($InstallDirectory)) -replace '[^A-Za-z0-9._-]', '-')
    $logPath = Join-Path $TestRoot "inno-install-$logLabel.log"
    $arguments += "/LOG=$logPath"
    try {
        Invoke-CheckedProcess -FilePath $InstallerPath -WorkingDirectory $TestRoot -Arguments $arguments -TimeoutSeconds 900
    }
    catch {
        if (Test-Path -LiteralPath $logPath -PathType Leaf) {
            Write-Host "Last lines from Inno Setup log ${logPath}:"
            Get-Content -LiteralPath $logPath -Tail 100 | ForEach-Object { Write-Host $_ }
        }
        throw
    }
}

function Uninstall-Silently {
    param([Parameter(Mandatory)] [string] $InstallDirectory)

    $uninstaller = Get-Uninstaller -InstallDirectory $InstallDirectory
    Invoke-CheckedProcess -FilePath $uninstaller -WorkingDirectory $InstallDirectory `
        -Arguments @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -TimeoutSeconds 600
}

function Assert-ProgramFilesRemoved {
    param([Parameter(Mandatory)] [string] $InstallDirectory)

    foreach ($relative in @(
        'Randopolis.exe',
        'RandopolisLauncherDebug.exe',
        'RandopolisGenerate.exe',
        'msvcp140.dll',
        'vcruntime140.dll',
        'vcruntime140_1.dll',
        'Players\Templates\VVVVVV.yaml'
    )) {
        if (Test-Path -LiteralPath (Join-Path $InstallDirectory $relative)) {
            throw "Installed program file remains after uninstall: $(Join-Path $InstallDirectory $relative)"
        }
    }
}

function Assert-RandopolisProtocolRemoved {
    if (Get-RegistryProtocolState -Scheme 'randopolis') {
        throw 'randopolis:// registration remains after uninstall.'
    }
}

function Assert-ArchipelagoStateUnchanged {
    param(
        [AllowNull()] [object] $InitialState,
        [Parameter(Mandatory)] [bool] $WasInitiallyFree
    )

    $currentState = Get-RegistryProtocolState -Scheme 'archipelago'
    if ($WasInitiallyFree) {
        if ($currentState) { throw 'An unexpected archipelago:// registration remains.' }
        return
    }
    if (-not $currentState -or
        $currentState.Description -cne $InitialState.Description -or
        $currentState.HasProtocolMarker -ne $InitialState.HasProtocolMarker -or
        -not [string]::Equals($currentState.Command, $InitialState.Command, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'The pre-existing archipelago:// handler was changed or removed.'
    }
}

function Assert-ShortcutsRemoved {
    param(
        [Parameter(Mandatory)] [string] $StartMenuDirectory,
        [Parameter(Mandatory)] [string] $DesktopDirectory
    )

    foreach ($shortcut in @(
        (Join-Path $StartMenuDirectory 'Randopolis.lnk'),
        (Join-Path $StartMenuDirectory 'Fichiers de Randopolis.lnk'),
        (Join-Path $DesktopDirectory 'Randopolis.lnk')
    )) {
        if (Test-Path -LiteralPath $shortcut) {
            throw "Shortcut remains after uninstall: $shortcut"
        }
    }
}

function Assert-InstallerFilesAndChecksums {
    param([Parameter(Mandatory)] [string] $Workspace)

    $setupPath = Join-Path $Workspace "setups\$installerName"
    $portablePath = Join-Path $Workspace "dist\$portableName"
    $setupHash = Get-VerifiedChecksum -ArtifactPath $setupPath -ArtifactName $installerName
    $portableHash = Get-VerifiedChecksum -ArtifactPath $portablePath -ArtifactName $portableName
    Write-Host "Installer SHA-256: $setupHash"
    Write-Host "Portable ZIP SHA-256: $portableHash"
    $setupPath
}

Assert-IsolatedWindowsRunner
$workspace = (Resolve-Path -LiteralPath $env:GITHUB_WORKSPACE).Path
$installerPath = Assert-InstallerFilesAndChecksums -Workspace $workspace
$initialRandopolis = Get-RegistryProtocolState -Scheme 'randopolis'
if ($initialRandopolis) {
    throw "The hosted runner already has randopolis:// registered ('$($initialRandopolis.Command)'). Refusing to modify pre-existing protocol state."
}
$initialArchipelago = Get-RegistryProtocolState -Scheme 'archipelago'
$archipelagoWasFree = -not [bool] $initialArchipelago
$runnerTemp = Get-RunnerTempRoot
$testRoot = New-IsolatedTestRoot -RunnerTemp $runnerTemp
$upgradeDirectory = Join-Path $testRoot 'upgrade-install'
$cleanDirectory = Join-Path $testRoot 'clean-install'
$baselinePath = Join-Path $testRoot 'Randopolis-V1.0.0-Setup-win-x64.exe'

try {
    Write-Host 'Downloading the pinned official Randopolis V1.0.0 installer baseline.'
    Invoke-WebRequest -Uri $baselineUri -OutFile $baselinePath
    if (-not (Test-Path -LiteralPath $baselinePath -PathType Leaf)) { throw 'V1.0.0 installer download did not create its file.' }
    $downloadedBaselineHash = (Get-FileHash -LiteralPath $baselinePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($downloadedBaselineHash -cne $baselineSha256) {
        throw "Pinned V1.0.0 installer SHA-256 mismatch. Expected $baselineSha256, got $downloadedBaselineHash. The baseline was not executed."
    }
    Write-Host "Verified official V1.0.0 baseline SHA-256: $downloadedBaselineHash"

    New-Item -ItemType Directory -Path $upgradeDirectory | Out-Null
    Install-Silently -InstallerPath $baselinePath -TestRoot $testRoot -InstallDirectory $upgradeDirectory
    Assert-InstalledPayload -InstallDirectory $upgradeDirectory
    [void] (Get-Uninstaller -InstallDirectory $upgradeDirectory)
    $upgradeSentinels = Add-PreservationSentinels -InstallDirectory $upgradeDirectory

    Write-Host 'Installing the current build over official V1.0.0 in the same isolated directory.'
    Install-Silently -InstallerPath $installerPath -TestRoot $testRoot -InstallDirectory $upgradeDirectory `
        -Tasks @('protocol', 'desktopicon')
    Assert-InstalledPayload -InstallDirectory $upgradeDirectory
    Assert-RandopolisProtocol -InstallDirectory $upgradeDirectory
    Assert-OptionalArchipelagoProtocol -InstallDirectory $upgradeDirectory -WasInitiallyFree $archipelagoWasFree
    Assert-PreservationSentinels -Sentinels $upgradeSentinels -Phase 'V1.0.0 upgrade'
    $startMenu = Join-Path ([Environment]::GetFolderPath([Environment+SpecialFolder]::Programs)) 'Randopolis'
    $desktop = [Environment]::GetFolderPath([Environment+SpecialFolder]::Desktop)
    Assert-ShortcutTarget -ShortcutPath (Join-Path $startMenu 'Randopolis.lnk') `
        -ExpectedTarget (Join-Path $upgradeDirectory 'Randopolis.exe')
    Assert-ShortcutTarget -ShortcutPath (Join-Path $startMenu 'Fichiers de Randopolis.lnk') `
        -ExpectedTarget $upgradeDirectory -DirectoryTarget
    Assert-ShortcutTarget -ShortcutPath (Join-Path $desktop 'Randopolis.lnk') `
        -ExpectedTarget (Join-Path $upgradeDirectory 'Randopolis.exe')

    Uninstall-Silently -InstallDirectory $upgradeDirectory
    Assert-ProgramFilesRemoved -InstallDirectory $upgradeDirectory
    Assert-PreservationSentinels -Sentinels $upgradeSentinels -Phase 'V1.0.0 upgrade uninstall'
    Assert-RandopolisProtocolRemoved
    Assert-ArchipelagoStateUnchanged -InitialState $initialArchipelago -WasInitiallyFree $archipelagoWasFree
    Assert-ShortcutsRemoved -StartMenuDirectory $startMenu -DesktopDirectory $desktop

    New-Item -ItemType Directory -Path $cleanDirectory | Out-Null
    Write-Host 'Installing the current build into a separate clean CI-only directory.'
    Install-Silently -InstallerPath $installerPath -TestRoot $testRoot -InstallDirectory $cleanDirectory `
        -Tasks @('desktopicon')
    Assert-InstalledPayload -InstallDirectory $cleanDirectory
    Assert-RandopolisProtocol -InstallDirectory $cleanDirectory
    # A clean install with the optional task disabled must leave archipelago:// untouched.
    Assert-ArchipelagoStateUnchanged -InitialState $initialArchipelago -WasInitiallyFree $archipelagoWasFree
    & python (Join-Path $PSScriptRoot 'verify_kiosk.py') $cleanDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Installed kiosk or room-link handoff failed.' }
    $cleanSentinels = Add-PreservationSentinels -InstallDirectory $cleanDirectory
    Assert-ShortcutTarget -ShortcutPath (Join-Path $startMenu 'Randopolis.lnk') `
        -ExpectedTarget (Join-Path $cleanDirectory 'Randopolis.exe')
    Assert-ShortcutTarget -ShortcutPath (Join-Path $startMenu 'Fichiers de Randopolis.lnk') `
        -ExpectedTarget $cleanDirectory -DirectoryTarget
    Assert-ShortcutTarget -ShortcutPath (Join-Path $desktop 'Randopolis.lnk') `
        -ExpectedTarget (Join-Path $cleanDirectory 'Randopolis.exe')
    Uninstall-Silently -InstallDirectory $cleanDirectory
    Assert-ProgramFilesRemoved -InstallDirectory $cleanDirectory
    Assert-PreservationSentinels -Sentinels $cleanSentinels -Phase 'clean install uninstall'
    Assert-RandopolisProtocolRemoved
    Assert-ArchipelagoStateUnchanged -InitialState $initialArchipelago -WasInitiallyFree $archipelagoWasFree
    Assert-ShortcutsRemoved -StartMenuDirectory $startMenu -DesktopDirectory $desktop
    Write-Host 'Verified V1.0.0 migration, current clean install, shortcuts, URI registration, and user-file preservation.'
}
finally {
    foreach ($installDirectory in @($cleanDirectory, $upgradeDirectory)) {
        if (Test-Path -LiteralPath $installDirectory -PathType Container) {
            $uninstallers = @(Get-ChildItem -LiteralPath $installDirectory -File -Filter 'unins*.exe' -ErrorAction SilentlyContinue)
            if ($uninstallers.Count -eq 1) {
                try {
                    Invoke-CheckedProcess -FilePath $uninstallers[0].FullName -WorkingDirectory $installDirectory `
                        -Arguments @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -TimeoutSeconds 600
                }
                catch { Write-Warning "Best-effort CI cleanup of $installDirectory failed: $($_.Exception.Message)" }
            }
        }
    }
    $resolvedTestRoot = [IO.Path]::GetFullPath((Resolve-Path -LiteralPath $testRoot).Path).TrimEnd([char[]]@('\', '/'))
    if ([string]::Equals([IO.Path]::GetDirectoryName($resolvedTestRoot), $runnerTemp, [StringComparison]::OrdinalIgnoreCase) -and
        [IO.Path]::GetFileName($resolvedTestRoot) -match '^Randopolis Windows Installer Test-[0-9a-f]{32}$' -and
        ((Get-Item -LiteralPath $resolvedTestRoot -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) {
        Remove-Item -LiteralPath $resolvedTestRoot -Recurse -Force
    }
    else {
        Write-Warning "Installer test cleanup skipped after a path guard failed: $resolvedTestRoot"
    }
}
