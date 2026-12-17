# Launch the #2480 carried-gates chain detached from this shell, under a name given on the command line.
#
# Why the name is a parameter rather than a copy: every ceiling or stale-head relaunch produced a new log (carried3 ->
# carried6), and each time the launcher was cloned by hand an identity string stayed behind. Here the log, the stdout
# file, and the census pattern all derive from -Name, so a relaunch cannot print a tail for another lane's log.
#
# Why WMI: carried5 died at leg E because it was started as a background Bash task with nohup. Windows gives nohup no
# real detachment, so when the harness stopped that task it killed the whole process tree. A child created through the
# WMI provider has wmiprvse as its parent and lives outside the shell's tree.
param([Parameter(Mandatory = $true)][string]$Name,
      [string]$Script = "run-gates-2480-carried3.py",
      [switch]$AllowDocsLag)
$ErrorActionPreference = "Stop"
$dir = "C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq"
$py = "C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe"
# The runner is a parameter for the same reason the log name is one: carried4 exists because the queue's staleness
# guard had been reading a ref nobody fetched, and a relaunch that silently re-spawned carried3 would silently put
# that blindness back. The default is carried3 so an arm written before 2026-12-17 still means the same thing.
$runner = Join-Path $dir $Script
if (-not (Test-Path -LiteralPath $runner)) { Write-Output "ABORT no runner at $runner"; exit 1 }
$log = Join-Path $dir ("gates-2480-" + $Name + ".log")
$out = Join-Path $dir ("nohup-" + $Name + ".out")
$wt = Join-Path $dir "wt-2480"

if (Test-Path $log) { Write-Output "ABORT $log already exists - a chain on this name is or was running"; exit 1 }
$rival = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and
            $_.CommandLine -match "run-gates-2480-carried|run-gates-sc33|sc33-prebuild" })
if ($rival.Count -gt 0) {
    $pids = ($rival | ForEach-Object { [string]$_.ProcessId }) -join ","
    Write-Output "ABORT another chain is live: $pids"
    exit 1
}
$head = [string](& git -C $wt rev-parse HEAD)
$dirty = @(& git -C $wt status --porcelain=v1)
$lacks = [int](([string](& git -C $wt rev-list --count "$head..origin/main")).Trim())
$short = $head.Substring(0, 9)
Write-Output "launching on wt-2480 head=$short dirty=$($dirty.Count) main commits this head lacks=$lacks"
if ($dirty.Count -ne 0) { Write-Output "ABORT the carried worktree is not clean"; exit 1 }
if ($lacks -ne 0) {
    # Main lands documentation on this repository several times an hour, and a docs-only commit above a gated head is the
    # tier render-2480-carry-comment.py already allows: the legs still measure a tree that will land. A product commit
    # above the head is different, so the lag is classified rather than counted, and the runner repeats the same check
    # on every queue poll. -AllowDocsLag is an explicit operator decision, not a default.
    $mb = [string](& git -C $wt merge-base $head origin/main)
    $above = @(& git -C $wt diff --name-only $mb origin/main | Where-Object { $_ -and $_.Trim().Length -gt 0 })
    $prod = @($above | Where-Object { $_ -notmatch "^docs/" })
    Write-Output ("lag classification: " + $lacks + " main commit(s), " + $above.Count + " path(s) above the head, " +
                  $prod.Count + " of them not under docs/")
    if ($prod.Count -gt 0) {
        Write-Output ("ABORT main moved with product paths: " + (($prod | Select-Object -First 4) -join ", ") +
                      " - carry it in before spending a window")
        exit 1
    }
    if (-not $AllowDocsLag) {
        Write-Output "ABORT main sits above this head with documentation only; re-launch with -AllowDocsLag, or carry it in"
        exit 1
    }
    Write-Output "NOTE docs-only lag accepted by explicit switch; the chain will end itself if main brings a product path"
}
# Why a batch file rather than a redirect on the command line: Win32_Process Create *is* CreateProcess, which has no
# shell, so the `> file 2>&1` that used to sit here was handed to python as two extra argv strings instead of being
# honoured. That is why carried7 died at 08:18Z with its traceback discarded and its log ending on a bare WAIT line:
# nothing could have recorded how it stopped. A cmd.exe child honours the redirect, and the stdout file existing inside
# the probe window below is the proof that it did, so the launcher now refuses a lane that would go blind again.
$bat = Join-Path $dir ("launch-" + $Name + ".cmd")
if (Test-Path $out) { Write-Output "ABORT $out already exists"; exit 1 }
if (Test-Path $bat) { Write-Output "ABORT $bat already exists"; exit 1 }
# [char]34 rather than an escaped quote: a backtick-quote inside a double-quoted string does not terminate it, so the
# line below had to be built from pieces.
$q = [string][char]34
Set-Content -Path $bat -Encoding ascii -Value ("@echo off`r`n" + $q + $py + $q + " -u " + $q + $runner + $q + " " +
                                                $q + $log + $q + " > " + $q + $out + $q + " 2>&1")
Write-Output ("batch: " + (Get-Content $bat -Raw).Trim())
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = "cmd.exe /c " + $q + $q + $bat + $q + $q }
Write-Output ("CREATE rc=" + $r.ReturnValue + " pid=" + $r.ProcessId)
if ($r.ReturnValue -ne 0) { Write-Output "ABORT WMI spawn refused"; exit 1 }
Start-Sleep -Seconds 8
# Poll rather than assert once. The chain's first write comes after its own powershell process census, which has been
# measured at over twelve seconds on a loaded host: carried10 was alive and queueing correctly while this launcher
# printed "ABORT no chain log after 12 s". A false abort is dangerous here, not merely untidy, because the natural next
# move for a reader is to launch again — and two armed RAM gates on this host manufacture fake reds. So the loop waits
# for both files, and a timeout that finds the chain python alive says so explicitly and refuses to invite a relaunch.
$seen = $false
for ($i = 0; $i -lt 14; $i++) {
    if ((Test-Path $out) -and (Test-Path $log)) { $seen = $true; break }
    Start-Sleep -Seconds 5
}
$live = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and
            $_.CommandLine -match ("gates-2480-" + $Name + "\.log") })
if (-not $seen -and $live.Count -gt 0) {
    Write-Output ("ABORT-INCONCLUSIVE: no log within 78 s, but the chain python IS alive (pid " +
                  (($live | ForEach-Object { [string]$_.ProcessId }) -join ",") +
                  "). Do NOT launch another name: the rival census above would refuse it anyway, and killing this one " +
                  "costs the queue position it already holds. Read the log later instead.")
    exit 3
}
if (-not (Test-Path $out)) { Write-Output "ABORT no stdout file at $out, so the redirect is still not honoured"; exit 1 }
Write-Output ("stdout captured at " + $out + " (" + (Get-Item $out).Length + " B)")
if ($live.Count -eq 0) { Write-Output "ABORT the chain python is not alive"; exit 1 }
$pp = (Get-CimInstance Win32_Process -Filter "ProcessId=$($live[0].ParentProcessId)" -ErrorAction SilentlyContinue).Name
Write-Output ("chain python pid=" + $live[0].ProcessId + " parent=" + $pp + " (wmiprvse means it is outside this shell)")
if (Test-Path $log) { Get-Content $log -Tail 4 } else { Write-Output "ABORT no chain log"; exit 1 }
Write-Output "LAUNCHED $Name"
