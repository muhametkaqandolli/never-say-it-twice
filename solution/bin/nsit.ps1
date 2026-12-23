# nsit for Claude Code's PowerShell tool on Windows: the never-say-it-twice CLI, as the sh script next to it is
# for Bash. PowerShell picks this file for `nsit`; without it, it opened the sh script as a document and nothing
# ran. A script, not a .cmd: cmd reads the arguments again, so a pattern with | or & would break or run a command.
# Each argument reaches Python as it was given. Python 3.8 or newer: python3, python or py -3, each only once it
# has really run (Windows' python3 can be the Microsoft Store's stand-in, which only prints how to install it).
$main = Join-Path (Split-Path -Parent $PSScriptRoot) 'nsit\__main__.py'
$check = 'import sys; sys.exit(sys.version_info < (3, 8))'
foreach ($try in @(@('python3'), @('python'), @('py', '-3'))) {
    $exe = Get-Command $try[0] -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $exe) { continue }
    $pre = @($try | Select-Object -Skip 1)
    & $exe.Source @pre -I -S -c $check *> $null
    if ($LASTEXITCODE -eq 0) {
        & $exe.Source @pre -I $main @args
        exit $LASTEXITCODE
    }
}
[Console]::Error.WriteLine('never-say-it-twice: no Python 3.8 or newer was found (python3, python or py -3), so rules cannot be kept. Install Python 3.8 or newer.')
exit 127
