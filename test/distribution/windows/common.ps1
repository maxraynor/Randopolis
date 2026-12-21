Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Assert-IsolatedWindowsRunner {
    if ($env:GITHUB_ACTIONS -ne 'true' -or
        $env:CI -ne 'true' -or
        $env:RANDOPOLIS_RUNNER_ENVIRONMENT -ne 'github-hosted' -or
        $env:RUNNER_OS -ne 'Windows' -or
        -not [Environment]::Is64BitOperatingSystem -or
        -not [Environment]::Is64BitProcess) {
        throw 'Randopolis Windows packaging and installer execution require an isolated GitHub-hosted Windows x64 runner.'
    }
}

function Invoke-CheckedProcess {
    param(
        [Parameter(Mandatory)] [string] $FilePath,
        [Parameter(Mandatory)] [string] $WorkingDirectory,
        [string[]] $Arguments = @(),
        [int] $TimeoutSeconds = 120
    )

    if (-not (Test-Path -LiteralPath $FilePath -PathType Leaf)) {
        throw "Executable not found: $FilePath"
    }
    $startInfo = [Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = (Resolve-Path -LiteralPath $FilePath).Path
    $startInfo.WorkingDirectory = (Resolve-Path -LiteralPath $WorkingDirectory).Path
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    foreach ($argument in $Arguments) {
        [void] $startInfo.ArgumentList.Add($argument)
    }

    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $startInfo
    try {
        if (-not $process.Start()) { throw "Could not start $FilePath." }
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            try { $process.Kill($true) } catch { }
            try { $process.WaitForExit() } catch { }
            throw "Timed out after $TimeoutSeconds seconds: $FilePath $($Arguments -join ' ')"
        }
        $process.WaitForExit()
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0) {
            throw "Process failed with exit code $($process.ExitCode): $FilePath`n$stdout`n$stderr"
        }
        if ($stdout) { Write-Output $stdout.TrimEnd() }
        if ($stderr) { Write-Output $stderr.TrimEnd() }
    }
    finally { $process.Dispose() }
}
