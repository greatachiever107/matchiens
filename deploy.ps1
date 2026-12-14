<#
.SYNOPSIS
  Applies a new matchiens.zip to this project, tests it, and pushes it to GitHub
  (Render and Vercel then redeploy automatically).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\deploy.ps1            # newest matchiens*.zip in Downloads
  powershell -ExecutionPolicy Bypass -File .\deploy.ps1 -NoPush    # merge and test only, no commit or push
  powershell -ExecutionPolicy Bypass -File .\deploy.ps1 -Zip "D:\x\matchiens.zip" -Message "Fix top leagues"

  Your .env, .venv, node_modules, data folders and .git are never touched or committed.
  Files that no longer exist in a newer zip are NOT deleted (the script only adds and overwrites).
  deploy.ps1 itself is not overwritten by the zip; replace it by hand if you are told it changed.
#>
param(
  [string]$Zip,
  [string]$Message,
  [switch]$SkipTests,
  [switch]$NoPush,
  [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "ERROR: $text" -ForegroundColor Red; exit 1 }
function Run($label, [scriptblock]$cmd) {
  & $cmd
  if ($LASTEXITCODE -ne 0) { Fail "$label failed (exit code $LASTEXITCODE)." }
}

# Files that must never be committed, whatever happens.
$forbidden = '(^|/)\.env$|(^|/)\.venv/|(^|/)node_modules/|^python-engine/(data|reports|var)/|\.zip$|\.pem$|\.key$'

Step "Checking setup"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Fail "git is not installed." }
if (-not (Test-Path (Join-Path $root ".git"))) { Fail "This folder is not a git repository." }
$dirty = (& git status --porcelain) -join "`n"
if ($dirty -and -not $Force) {
  Write-Host $dirty
  Fail "You have uncommitted changes (listed above). Commit or discard them first, or use -Force. A clean start lets you undo a bad update with: git restore . ; git clean -fd"
}

Step "Finding the zip"
if (-not $Zip) {
  $latest = Get-ChildItem (Join-Path $HOME "Downloads") -Filter "matchiens*.zip" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if (-not $latest) { Fail "No matchiens*.zip found in Downloads. Pass -Zip <path>." }
  $Zip = $latest.FullName
}
if (-not (Test-Path $Zip)) { Fail "Zip not found: $Zip" }
$zipInfo = Get-Item $Zip
Write-Host ("Using {0} (saved {1})" -f $zipInfo.FullName, $zipInfo.LastWriteTime)
if (-not $Force) {
  $answer = Read-Host "Is that the right file? (y/N)"
  if ($answer -notmatch '^[yY]') { Fail "Cancelled." }
}

$tmp = Join-Path $env:TEMP ("matchiens_" + [guid]::NewGuid().ToString("N"))
try {
  Step "Unpacking"
  Expand-Archive -Path $Zip -DestinationPath $tmp -Force
  $pkg = Get-ChildItem $tmp -Recurse -Depth 3 -Filter package.json |
    Where-Object { $_.FullName -notmatch 'node_modules' } |
    Sort-Object { $_.FullName.Length } | Select-Object -First 1
  if (-not $pkg) { Fail "The zip does not look like a Matchiens project (no package.json)." }
  $src = $pkg.DirectoryName

  Step "Merging files into the project"
  # Skip generic folders anywhere, but the data/reports/var folders only at python-engine level: python-engine\app\data is CODE.
  $skipDirs = @("node_modules", ".venv", ".git", "dist", "__pycache__", ".cache")
  foreach ($base in @($root, $src)) {
    foreach ($d in @("data", "reports", "var")) { $skipDirs += (Join-Path $base (Join-Path "python-engine" $d)) }
  }
  & robocopy $src $root /E /XD $skipDirs /XF .env *.zip deploy.ps1 /NFL /NDL /NJH /NJS /NP | Out-Null
  if ($LASTEXITCODE -ge 8) { Fail "File copy failed (robocopy exit code $LASTEXITCODE)." }
  $global:LASTEXITCODE = 0
  $newScript = Join-Path $src "deploy.ps1"
  if ((Test-Path $newScript) -and ((Get-FileHash $newScript).Hash -ne (Get-FileHash (Join-Path $root "deploy.ps1")).Hash)) {
    Write-Host "NOTE: this zip contains a newer deploy.ps1 (not applied automatically). After this run: Copy-Item `"$newScript`" .\deploy.ps1" -ForegroundColor Yellow
  }

  if (-not $SkipTests) {
    Step "Installing packages and building the website"
    Run "npm install" { & npm install --no-audit --no-fund }
    Run "npm run build" { & npm run build }

    Step "Running the Node tests"
    Run "npm test" { & npm test }

    $py = Join-Path $root "python-engine\.venv\Scripts\python.exe"
    if (Test-Path $py) {
      Step "Running the Python tests"
      Push-Location (Join-Path $root "python-engine")
      try { Run "Python tests" { & $py -m unittest discover -s tests } } finally { Pop-Location }
    } else {
      Write-Host "Skipping Python tests (python-engine\.venv not found)." -ForegroundColor Yellow
    }
  }

  Step "Staging changes"
  Run "git add" { & git add -A }
  $staged = @(& git diff --cached --name-only)
  if ($staged.Count -eq 0) { Write-Host "Nothing changed. You already have this version."; exit 0 }
  $bad = @($staged | Where-Object { $_ -match $forbidden })
  if ($bad.Count -gt 0) {
    & git reset -q
    Write-Host ($bad -join "`n")
    Fail "Refusing to commit the files listed above (secrets, packages or data). Nothing was committed; check your .gitignore."
  }
  & git diff --cached --stat

  if ($NoPush) {
    Write-Host ""
    Write-Host "Merged and tested. -NoPush was set, so nothing was committed. Changes are staged; review with: git status" -ForegroundColor Green
    exit 0
  }

  Step "Committing and pushing"
  if (-not $Message) { $Message = "Update from {0} ({1})" -f $zipInfo.Name, (Get-Date -Format "yyyy-MM-dd HH:mm") }
  Run "git commit" { & git commit -m $Message }
  Run "git push" { & git push }

  Write-Host ""
  Write-Host "Pushed. Render and Vercel redeploy automatically (about 2 to 4 minutes)." -ForegroundColor Green
  Write-Host "Check progress: https://dashboard.render.com and https://vercel.com/dashboard"
}
finally {
  if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue }
}
