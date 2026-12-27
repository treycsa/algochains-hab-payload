# Usage: powershell -File run_sim.ps1 [-Python <path>] [-Rtl <path>] [-SkipBoards] [-Netlist]
# -Netlist runs the flight board as synthesised by boards/icebreaker/build.sh. Copy yosys'
# share/yosys/ice40/cells_sim.v into boards/icebreaker/build first.
param([string]$Python = "python", [string]$Rtl = "$PSScriptRoot\..\rtl\timestamp_core.v",
      [string]$Vivado = "C:\AMDDesignTools\2026.2\Vivado", [switch]$SkipBoards, [switch]$Netlist)
$Rtl = (Resolve-Path $Rtl).Path
$boards = "$PSScriptRoot\..\..\boards"
$sky = if ($Netlist) { "-sv", "$boards\icebreaker\build\netlist.v", "$boards\icebreaker\build\cells_sim.v" } else { @("$boards\icebreaker\top.v") }
$work = Join-Path $PSScriptRoot "work"
New-Item -ItemType Directory -Force $work | Out-Null
function Invoke-Step { & $args[0] @($args[1]); if ($LASTEXITCODE) { Pop-Location; exit 1 } }
Push-Location $work
Remove-Item sim.log, boards.log -ErrorAction SilentlyContinue
Invoke-Step "$Vivado\bin\xvlog.bat" @($Rtl, "$PSScriptRoot\tb_timestamp_core.v")
Invoke-Step "$Vivado\bin\xelab.bat" @("tb_timestamp_core", "-s", "snap")
Invoke-Step "$Vivado\bin\xsim.bat" @("snap", "-runall")
Invoke-Step $Python @("$PSScriptRoot\check_sim.py", "sim.log")
if (-not $SkipBoards) {
    Invoke-Step "$Vivado\bin\xvlog.bat" $sky
    Invoke-Step "$Vivado\bin\xvlog.bat" (@($Rtl, "$boards\nexys\top.v", "$PSScriptRoot\tb_boards.v", "$Vivado\data\verilog\src\glbl.v"))
    Invoke-Step "$Vivado\bin\xelab.bat" @("-L", "unisims_ver", "tb_boards", "glbl", "-s", "boards")
    Invoke-Step "$Vivado\bin\xsim.bat" @("boards", "-runall")
    Invoke-Step $Python @("$PSScriptRoot\check_boards.py", "boards.log")
}
Pop-Location
