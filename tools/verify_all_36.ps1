$lines = Get-Content -Path 'resumo_semanal.html'
$switches = @()
$currentSw = $null

foreach ($line in $lines) {
    if ($line -match 'id:\s*(\d+),') {
        $id = [int]$matches[1]
        $currentSw = [PSCustomObject]@{ Id = $id; Name = ""; Prompt = ""; VlanCount = 0; Vlans = "" }
    }
    if ($currentSw -and $line -match 'name:\s*"([^"]+)",') {
        if (-not $currentSw.Name) { $currentSw.Name = $matches[1] }
    }
    if ($currentSw -and $line -match 'cliPrompt:\s*"([^"]+)",') {
        $currentSw.Prompt = $matches[1]
    }
    if ($currentSw -and $line -match 'vlanIds:\s*\[([^\]]+)\]') {
        $currentSw.Vlans = $matches[1].Trim()
        $currentSw.VlanCount = ($matches[1] -split ',').Count
        $switches += $currentSw
        $currentSw = $null
    }
}

Write-Host "Total switches identificados: $($switches.Count)"
foreach ($sw in $switches) {
    Write-Host ("Switch {0,2}: {1,-26} | Prompt: {2,-22} | {3,2} VLANs: [{4}]" -f $sw.Id, $sw.Name, $sw.Prompt, $sw.VlanCount, $sw.Vlans)
}
