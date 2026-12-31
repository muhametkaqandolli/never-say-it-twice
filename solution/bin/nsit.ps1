# nsit for Claude Code's PowerShell tool on Windows: the never-say-it-twice CLI, as the sh script next to it is
# for Bash. PowerShell picks this file for `nsit`; without it, it opened the sh script as a document and nothing
# ran. A script, not a .cmd: cmd reads the arguments again, so a pattern with | or & would break or run a command.
# Each argument reaches Python as it was given. Python 3.8 or newer: python3, python or py -3, each only once it
# has really run (Windows' python3 can be the Microsoft Store's stand-in, which only prints how to install it).
$main = Join-Path (Split-Path -Parent $PSScriptRoot) 'nsit\__main__.py'
$check = 'import sys; sys.exit(sys.version_info < (3, 8))'
# Windows PowerShell 5.1 (and 7 before 7.3) passes a quote in a value on as it is, so the value fell apart, and
# drops an empty one. There, each value is written out as Python reads a command line (a quote is doubled, not
# written \", because 5.1 counts the quotes to decide whether to add its own).
$given = $args
if ("$(Get-Variable PSNativeCommandArgumentPassing -ValueOnly -ErrorAction SilentlyContinue)" -in '', 'Legacy') {
    $given = @(foreach ($value in $args) { foreach ($one in $value) {
        if ($one -isnot [string]) { $one; continue }  # a number: PowerShell itself passes it as it was typed
        '"' + ($one -replace '(\\*)"', '$1$1""' -replace '(\\+)$', '$1$1') + '"'
    } })
}
foreach ($try in @(@('python3'), @('python'), @('py', '-3'))) {
    $exe = Get-Command $try[0] -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $exe) { continue }
    $pre = @($try | Select-Object -Skip 1)
    & $exe.Source @pre -I -S -c $check *> $null
    if ($LASTEXITCODE -eq 0) {
        & $exe.Source @pre -I $main @given
        exit $LASTEXITCODE
    }
}
[Console]::Error.WriteLine('never-say-it-twice: no Python 3.8 or newer was found (python3, python or py -3), so rules cannot be kept. Install Python 3.8 or newer.')
exit 127
