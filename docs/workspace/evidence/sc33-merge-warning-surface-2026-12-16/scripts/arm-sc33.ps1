param([Parameter(Mandatory = $true)][string]$Pin)
$ErrorActionPreference = "Stop"
# Arm the SC-33 page-witness queue on the head the PR proposes.
#
# What the window is for: apps/web/e2e/projects-scenario-e2e.mjs, whose S15 scenario witnesses this unit's warning
# surface — one <li data-scenario-warning> per served note, the service's own sentences in the service's order on the
# English screen, and a second preview after the locale pin whose Persian lines keep the count, the tense and the field
# list. The leg is written and its in-page bodies are parsed, but CI skips the e2e probes, so nothing has run it on a
# rendered page.
#
# $Pin is mandatory rather than a constant in the file: a pinned SHA goes stale the moment main is carried in, and a
# stale pin either aborts a good window or gets deleted to make the arm pass. What the pin has to be is the head this
# worktree is sitting on when the window opens, pushed to origin — not a head reached after the splice, because the
# splice needs the witness log and the witness needs this window, so that order cannot close. What makes the later
# commits honest is that they are docs-only: sc33-fixlog-fill.py compares the head the legs recorded with the head the
# evidence JSON records and refuses the entry if any path outside docs/ and the e2e artifact folder differs between them.
#
# The shape is the previous lanes', because their logs are a list of ways an arm is lost silently: a handoff via
# os.execv that produced no watcher, a census call outliving its powershell budget, a Start-Process child killed with
# the shell's tree. So: the cheap validation legs run first and each must not have entered the wait loop; the spawn
# goes through the WMI provider so the child is outside this shell; and the arm counts as live only once the prebuild
# log actually grew.
#
# Nothing here lowers the floor (2.66 GB), touches a sibling lane's processes, or takes a queue lock before the build.
$d  = "C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build"
$py = "C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe"
$wt = "C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33"

# --- preconditions, all cheap ---
$head = (& git -C "$wt" rev-parse --short HEAD)
$dirty = @(& git -C "$wt" status --porcelain=v1)
Write-Output "worktree $wt head=$head dirty=$($dirty.Count)"
if ($head -ne $Pin) { Write-Output "ABORT the witness must measure the head the PR proposes ($Pin), not $head"; exit 1 }
if ($dirty.Count -ne 0) { Write-Output "ABORT worktree not clean - the witness must measure a committed tree"; exit 1 }
$remote = (& git -C "$wt" rev-parse --short "origin/line2/sc33-merge-warning-surface-2026-12-16" 2>$null)
Write-Output "origin head=$remote (the witness must run on a head that is pushed, or its record cannot be cited)"
if ($remote -ne $head) { Write-Output "ABORT local head $head is not what origin carries ($remote)"; exit 1 }

$running = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and
              $_.CommandLine -like "*sc33-prebuild.py*" })
if ($running.Count -gt 0) { Write-Output "ABORT this lane is already waiting (pid $($running[0].ProcessId))"; exit 1 }
$watching = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and
                $_.CommandLine -like "*sc33-watch.py*" })
if ($watching.Count -gt 0) { Write-Output "ABORT a watcher is already running (pid $($watching[0].ProcessId))"; exit 1 }
Write-Output "single-instance ok: no prebuild, no watcher on this lane"
$lockPath = "$d\sc33-watch.lock"
if (Test-Path $lockPath) { Write-Output "ABORT stale queue lock: $(Get-Content $lockPath) - confirm the holder is gone first"; exit 1 }
$sibling = @(Get-ChildItem "C:\Users\SAAM FF\AppData\Local\cubi-gates\*-build\*-watch.lock" -ErrorAction SilentlyContinue)
Write-Output ("sibling lane locks present: " + $sibling.Count)

# The order guard: #2480's carried-gates queue owns the next window on this host until it reports.
# Not a pinned filename. The queue relaunches as carried4, carried5… whenever a ceiling passes without a window, so a
# pin reads a superseded lane's verdict — and a CEILING line is not a verdict at all, it is the same lane still
# unfinished. Both ways the arm would release onto a stolen window and manufacture a red.
$seqDir = "C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq"
$prior = @(Get-ChildItem "$seqDir\gates-2480-carried*.log" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
if ($prior.Count -eq 0) { Write-Output "ABORT no #2480 carried-gates log to read in $seqDir"; exit 1 }
# Newest-by-mtime is not the live lane once a dead lane is annotated: superseding is how a run that measured the wrong
# tree is kept as history instead of deleted, and the write that annotates it refreshes its mtime. A PASS in such a file
# describes a tree nobody is landing, so it cannot release this arm. Candidates that carry a `NOTE … superseded` line are
# skipped while any other lane exists; when every file is history the guard stops rather than inventing a verdict.
$live = @($prior | Where-Object { -not (Select-String -Path $_.FullName -Pattern '^NOTE\b.*\bsuperseded\b' -Quiet) })
if ($live.Count -eq 0) { Write-Output "ABORT every #2480 carried log is annotated superseded; that gate has no live lane, so re-arm it rather than stealing its window"; exit 1 }
$priorLog = $live[0].FullName
if ($live.Count -lt $prior.Count) { Write-Output ("order guard skipped " + ($prior.Count - $live.Count) + " superseded log(s): " + (($prior | Where-Object { $live.FullName -notcontains $_.FullName } | ForEach-Object { $_.Name }) -join ",")) }
Write-Output ("order guard reading the newest carried log: " + [io.path]::GetFileName($priorLog))
# An inner gate prints its own `VERDICT: FINAL GATES PASS` into the middle of the chain log while four legs are still to
# come, so "the last line starting with VERDICT:" released this arm onto a queue that was live. A release needs the
# chain's own verdict line and all seven leg exit markers — the same rule classify() applies in run-gates-sc33.py.
$chain = @(Select-String -Path $priorLog -Pattern "^(VERDICT: (CARRIED GATES|SC33 HEAVY GATES)|CEILING)")
$legs = @((Select-String -Path $priorLog -Pattern "^leg([A-G])_exit=" | ForEach-Object { $_.Matches.Groups[0].Groups[1].Value }) | Sort-Object -Unique)
if ($chain.Count -eq 0) { Write-Output "ABORT #2480's queue has no chain verdict yet, only an inner gate line at most; two armed RAM gates manufacture fake reds"; exit 1 }
$lastLine = $chain[-1].Line
Write-Output ("prior lane reported: " + $lastLine + " after " + $legs.Count + " of 7 legs")
if ($lastLine -notmatch "^VERDICT:" -or $lastLine -notmatch "PASS" -or $legs.Count -lt 7) {
    Write-Output "ABORT the prior lane did not finish seven legs under a passing chain verdict; the window is still owed to it"
    exit 1
}

$preLog = "$d\sc33-prebuild.log"
$logBefore = if (Test-Path $preLog) { (Get-Item $preLog).Length } else { 0 }

$self = & $py -u "$d\sc33-prebuild.py" --selftest 2>&1
Write-Output "selftest rc=$LASTEXITCODE"; $self | ForEach-Object { Write-Output ("  " + $_) }
if ($LASTEXITCODE -ne 0) { Write-Output "ABORT selftest"; exit 1 }

$cen = & $py -u "$d\sc33-prebuild.py" --census-probe 2>&1
Write-Output "census-probe rc=$LASTEXITCODE"; $cen | ForEach-Object { Write-Output ("  " + $_) }
if ($LASTEXITCODE -ne 0) { Write-Output "ABORT census probe - the hang path is not fixed"; exit 1 }
if ((Test-Path $preLog) -and ((Get-Item $preLog).Length -ne $logBefore)) { Write-Output "ABORT a validation leg entered the wait loop"; exit 1 }

$dry = & $py -u "$d\sc33-prebuild.py" --dryrun 2>&1
if ($LASTEXITCODE -ne 0) { Write-Output "ABORT dryrun rc=$LASTEXITCODE"; $dry | ForEach-Object { Write-Output ("  " + $_) }; exit 1 }
if ((Test-Path $preLog) -and ((Get-Item $preLog).Length -ne $logBefore)) { Write-Output "ABORT dryrun entered the wait loop"; exit 1 }
Write-Output "three legs ok, prebuild log still at $logBefore B"

# --- spawn ---
# Why a batch file: Win32_Process Create is CreateProcess, which has no shell, so a `> file 2>&1` written on the command
# line below would arrive at python as two extra argv strings and capture nothing. That is how #2480's carried7 queued for
# 166 minutes, died between two WAIT lines, and left no trace of the reason. The lane log is still the authority — the
# script writes its own DIED/traceback there now — but stdout is captured too, and a lane whose stdout file never appears
# is refused here rather than launched blind.
$q = [string][char]34
$preOut = "$d\sc33-prebuild.out"
$preBat = "$d\arm-sc33-spawn.cmd"
if (Test-Path $preOut) { Write-Output "ABORT $preOut already exists - a prebuild lane is or was writing there"; exit 1 }
if (Test-Path $preBat) { Remove-Item $preBat -Force }
Set-Content -Path $preBat -Encoding ascii -Value ("@echo off`r`n" + $q + $py + $q + " -u " + $q + $d + "\sc33-prebuild.py" +
                                                  $q + " > " + $q + $preOut + $q + " 2>&1")
Write-Output ("batch: " + (Get-Content $preBat -Raw).Trim())
$cl = "cmd.exe /c " + $q + $q + $preBat + $q + $q
Write-Output ("command line: " + $cl)
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cl }
Write-Output ("CREATE rc=" + $r.ReturnValue + " pid=" + $r.ProcessId)
if ($r.ReturnValue -ne 0) { Write-Output "ABORT WMI spawn refused"; exit 1 }
Start-Sleep -Seconds 25
if (-not (Test-Path $preOut)) { Write-Output "ABORT no stdout file at $preOut, so the redirect is not honoured"; exit 1 }
Write-Output ("stdout captured at $preOut (" + (Get-Item $preOut).Length + " B after 25 s)")
$python = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and
              $_.CommandLine -like "*sc33-prebuild.py*" })
if ($python.Count -eq 0) { Write-Output "ABORT no prebuild python after 25 s - the arm died on start"; exit 1 }
$ppid = $python[0].ParentProcessId
$parent = (Get-CimInstance Win32_Process -Filter "ProcessId=$ppid" -ErrorAction SilentlyContinue).Name
Write-Output ("prebuild python pid=" + $python[0].ProcessId + " parent=" + $parent +
              " (cmd.exe is expected now: the lane " +
              "runs inside the WMI-spawned batch, and that batch's parent is wmiprvse, which is what keeps the queue " +
              "alive after this shell closes)")
Write-Output "--- prebuild log tail"
if (Test-Path $preLog) { Get-Content $preLog -Tail 4 } else { Write-Output "ABORT no prebuild log after 25 s"; exit 1 }
