# Auto git archive: commit + push after daily pipeline (Stage 5)
# Runs sanity checks FIRST; aborts push on any failure. All ASCII (encoding-safe).
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Set-Location D:\SFI

# --- Check 1: JSON validity (performance.json + registry.json) ---
node -e "const fs=require('fs');try{JSON.parse(fs.readFileSync('D:/SFI/glass/performance.json','utf8'));JSON.parse(fs.readFileSync('D:/SFI/genesis/registry.json','utf8'));console.log('JSON_OK')}catch(e){console.log('JSON_FAIL: '+e.message);process.exit(1)}"
if ($LASTEXITCODE -ne 0) { Write-Output "ABORT push: JSON invalid"; exit 1 }
Write-Output "check1 JSON: OK"

# --- Check 2: sensitive scan ---
node D:/SFI/genesis/scripts/sensitive-scan.js
if ($LASTEXITCODE -ne 0) { Write-Output "ABORT push: sensitive content found"; exit 1 }
Write-Output "check2 sensitive scan: OK"

# --- Check 3: changes present? ---
# -uall expands untracked directories; default status collapses them and undercounts files
$status = git status --porcelain -uall 2>&1
if (-not $status) { Write-Output "no changes to commit; push skipped"; exit 0 }
$n = ($status | Measure-Object -Line).Lines
Write-Output "check3 changes: $n file(s)"

# --- Commit + push ---
$date = Get-Date -Format "yyyy-MM-dd"
$oldHead = git rev-parse --short HEAD 2>&1
# git add retry: pipeline writes the active log file while we add it (transient file lock on Windows)
$added = $false
for ($i = 1; $i -le 4; $i++) {
  git add -A 2>&1 | Out-Null
  if ($LASTEXITCODE -eq 0) { $added = $true; break }
  Write-Output "git add attempt $i failed (likely log-file lock); retrying in 3s..."
  Start-Sleep -Seconds 3
}
if (-not $added) { Write-Output "ABORT: git add failed after 4 attempts"; exit 1 }
$commitOut = git commit -m "auto: daily evolution $date ($n files: settle/evolve/research/push)" 2>&1
if ($LASTEXITCODE -ne 0) {
  Write-Output "COMMIT_FAILED (old head $oldHead): $commitOut"
  exit 1
}
$head = git rev-parse --short HEAD 2>&1
if ($head -eq $oldHead) { Write-Output "COMMIT_FAILED: HEAD unchanged at $head"; exit 1 }
# NOTE: git progress goes to stderr (PowerShell treats as error); use exit code instead of $?
# Retry transient network failures (observed: Recv failure: Connection was aborted)
$pushed = $false
for ($i = 1; $i -le 3; $i++) {
  git push 2>&1 | Out-Null
  if ($LASTEXITCODE -eq 0) { $pushed = $true; break }
  Write-Output "push attempt $i failed; retrying..."
  Start-Sleep -Seconds 5
}
if (-not $pushed) { Write-Output "git commit $head OK but PUSH FAILED after 3 attempts - check network/credentials"; exit 1 }
Write-Output "git archived: $head pushed ($n files)"
