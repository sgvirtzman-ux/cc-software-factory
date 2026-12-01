<#
.SYNOPSIS
    Runs a .sql file against one SQL Server database without ever printing the credentials.

.DESCRIPTION
    Reads env-config.<Environment>.json (outside any git repo),
    hands the password to sqlcmd through the SQLCMDPASSWORD environment variable for the
    lifetime of this process only, and writes pipe-delimited output to -OutFile.
    Each environment has its own config file with the same layout:
    user, password, encrypt, trustServerCertificate, databases.{orders,products}.{server,database}.
    Prints one line naming the environment and database before running the query.

.EXAMPLE
    .\safe-sqlcmd.ps1 -Environment prod -Target orders -SqlFile .\q1.sql -OutFile .\q1.txt
#>
param(
    [Parameter(Mandatory)][ValidateSet('dev', 'prod')][string]$Environment,
    [Parameter(Mandatory)][ValidateSet('orders', 'products')][string]$Target,
    [Parameter(Mandatory)][string]$SqlFile,
    [string]$OutFile,
    [string]$ConfigDir = (Join-Path $env:USERPROFILE '.nna'),
    [int]$QueryTimeoutSeconds = 900
)

$ErrorActionPreference = 'Stop'

$ConfigPath = Join-Path $ConfigDir "env-config.$Environment.json"
if (-not (Test-Path $ConfigPath))
{
    # list available environments from file names only, never file contents
    $available = Get-ChildItem -Path $ConfigDir -Filter 'env-config.*.json' -File -ErrorAction SilentlyContinue |
        ForEach-Object { $_.BaseName -replace '^env-config\.', '' }
    $list = if ($available) { $available -join ', ' } else { '(none)' }
    throw "No config for environment '$Environment' at $ConfigPath. Available environments: $list"
}
if (-not (Test-Path $SqlFile)) { throw "SQL file not found at $SqlFile" }

$cfg = Get-Content $ConfigPath -Raw | ConvertFrom-Json
$db  = $cfg.databases.$Target
if (-not $db) { throw "No '$Target' entry under 'databases' in $ConfigPath" }

# say where this result comes from (database name only; no server, user or password)
"env=$Environment db=$($db.database)"

# password lives only in this process's environment while sqlcmd runs
$env:SQLCMDPASSWORD = $cfg.password

$sqlArgs = @(
    '-S', $db.server,
    '-d', $db.database,
    '-U', $cfg.user,
    '-i', $SqlFile,
    '-W',                 # trim trailing spaces
    '-s', '|',            # column separator
    '-w', '65535',        # no line wrapping
    '-f', '65001',        # UTF-8 output
    '-l', '60',           # login timeout
    '-t', "$QueryTimeoutSeconds",
    '-b'                  # non-zero exit on SQL error
)
if ($cfg.encrypt -eq $true)                { $sqlArgs += '-N' }
if ($cfg.trustServerCertificate -eq $true) { $sqlArgs += '-C' }
if ($OutFile)                              { $sqlArgs += @('-o', $OutFile) }

try {
    & sqlcmd @sqlArgs
    $exit = $LASTEXITCODE
}
finally {
    Remove-Item env:SQLCMDPASSWORD -ErrorAction SilentlyContinue
}

if ($exit -ne 0) { throw "sqlcmd exited with code $exit" }

if ($OutFile) {
    # drop the dashed separator line sqlcmd prints under the header row
    $lines = Get-Content $OutFile
    $clean = $lines | Where-Object { $_ -notmatch '^-+(\|-+)*$' -and $_.Trim() -ne '' }
    Set-Content -Path $OutFile -Value $clean -Encoding utf8
    "Wrote $([Math]::Max($clean.Count - 1, 0)) data rows to $OutFile"
}
