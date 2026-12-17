# Reads free physical RAM and the commit-charge headroom straight off the Win32 API, and cross-checks the
# physical number against the CIM read that tools/assistant-ram-sensitivity.sh uses as its grant source.
#
# This is a read-out only. It deliberately contains no floor, no streak and no grant decision: the RAM floors that
# other units calibrated (the 2.66 GB floor in line2/sch006's stage-and-serve.py, the 2.2 GB escalated commit in
# line3/tools003's witness) belong to those instruments and are not restated here, because a second copy of a
# threshold is a second place for it to drift. What this proves off the owner's machine is that the OS-dependent
# half of the sensitivity instrument works at all: GlobalMemoryStatusEx().ullAvailPhys for free RAM, its
# ullAvailPageFile for the commit limit headroom (which is what an allocation actually fails against), and
# Win32_OperatingSystem.FreePhysicalMemory for the cross-check.
param([double]$MaxCimDeltaGB = 1.0)

$ErrorActionPreference = "Stop"
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class CubiRamStatus {
  [StructLayout(LayoutKind.Sequential)]
  public class MEMORYSTATUSEX {
    public uint dwLength;
    public uint dwMemoryLoad;
    public ulong ullTotalPhys;
    public ulong ullAvailPhys;
    public ulong ullTotalPageFile;
    public ulong ullAvailPageFile;
    public ulong ullTotalVirtual;
    public ulong ullAvailVirtual;
    public ulong ullAvailExtendedVirtual;
  }
  [DllImport("kernel32.dll", SetLastError = true)]
  [return: MarshalAs(UnmanagedType.Bool)]
  public static extern bool GlobalMemoryStatusEx(MEMORYSTATUSEX lpBuffer);
  public static MEMORYSTATUSEX Read() {
    MEMORYSTATUSEX m = new MEMORYSTATUSEX();
    m.dwLength = (uint)Marshal.SizeOf(typeof(MEMORYSTATUSEX));
    if (!GlobalMemoryStatusEx(m)) {
      throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
    }
    return m;
  }
}
"@

try {
  $m = [CubiRamStatus]::Read()
  $os = Get-CimInstance Win32_OperatingSystem
} catch {
  Write-Output "readout_error=$($_.Exception.GetType().Name) message=$($_.Exception.Message)"
  exit 1
}

$freePhys = [math]::Round($m.ullAvailPhys / 1GB, 2)
$commit = [math]::Round($m.ullAvailPageFile / 1GB, 2)
$totalPhys = [math]::Round($m.ullTotalPhys / 1GB, 2)
$cim = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
$delta = [math]::Round([math]::Abs($freePhys - $cim), 2)
$bad = @()
if ($freePhys -le 0) { $bad += "free_phys_gb_not_positive" }
if ($commit -le 0) { $bad += "commit_gb_not_positive" }
if ($cim -le 0) { $bad += "cim_free_gb_not_positive" }
if ($delta -gt $MaxCimDeltaGB) { $bad += "cim_disagreement_gt_${MaxCimDeltaGB}GB" }

Write-Output ("readout_utc={0} api=GlobalMemoryStatusEx total_phys_gb={1:N2} mem_load_pct={2} free_phys_gb={3:N2} commit_gb={4:N2} cim_free_gb={5:N2} delta_gb={6:N2} max_cim_delta_gb={7:N2} readout_verdict={8}" -f `
  ([DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")), $totalPhys, $m.dwMemoryLoad, $freePhys, $commit, $cim, $delta, $MaxCimDeltaGB, $(if ($bad.Count -eq 0) { "PASS" } else { "REFUSED:" + ($bad -join ",") }))

if ($bad.Count -gt 0) { exit 1 }
exit 0
