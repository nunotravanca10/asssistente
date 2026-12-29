param([string]$uri)

if (-not $uri) {
    # Se chamado sem argumentos, mata qualquer mstsc pendurado
    Stop-Process -Name "mstsc" -Force -ErrorAction SilentlyContinue
    exit
}

try {
    # Descodificar URL
    $decodedUri = [System.Uri]::UnescapeDataString($uri)
    $cleanUri = $decodedUri -replace '^shadow://', '' -replace '/$', ''
    $parts = $cleanUri -split '\?', 2

    $pathParts = $parts[0] -split '/'
    $serverFqdn = $pathParts[0]
    $serverShort = ($serverFqdn -split '\.')[0]
    $sessionId = if ($pathParts.Length -gt 1) { $pathParts[1] } else { "1" }

    $action = "shadow"
    if ($serverFqdn.ToLower() -eq "kill" -or $serverFqdn.ToLower() -eq "close" -or $serverFqdn.ToLower() -eq "stop") {
        $action = "kill"
    }

    $control = $true
    $noConsent = $true
    $msgText = "Atenção: A equipa de informática vai prestar assistência remota nesta sessão."

    if ($parts.Length -gt 1) {
        $queryString = $parts[1]
        $queryParts = $queryString -split '&'
        foreach ($qp in $queryParts) {
            $kv = $qp -split '=', 2
            $key = $kv[0].ToLower()
            $val = if ($kv.Length -gt 1) { [System.Uri]::UnescapeDataString($kv[1]) } else { "" }

            if ($key -eq "action") { $action = $val.ToLower() }
            elseif ($key -eq "control") { $control = ($val -ne "0" -and $val -ne "false") }
            elseif ($key -eq "no_consent") { $noConsent = ($val -ne "0" -and $val -ne "false") }
            elseif ($key -eq "text" -or $key -eq "msg" -or $key -eq "message") { $msgText = $val }
        }
    }

    if ($action -eq "kill" -or $action -eq "close" -or $action -eq "stop") {
        # Matar processos locais do mstsc.exe para libertar a sessão e o canal de shadow
        Stop-Process -Name "mstsc" -Force -ErrorAction SilentlyContinue
        exit
    }

    if ($action -eq "install" -or $action -eq "install-updates" -or $queryString -match "action=install") {
        # Instalar Atualizações Windows Remotamente (com ou sem reinício) de forma totalmente silenciosa
        $pyExe = "python.exe"
        $venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
        if (Test-Path $venvPy) { $pyExe = $venvPy }
        $scriptPath = Join-Path $PSScriptRoot "executar_auditoria_windows.py"
        $targetHost = "ALL"
        if ($parts.Length -gt 1 -and $queryString -match "target=([^&]+)") {
            $targetHost = [System.Uri]::UnescapeDataString($matches[1])
        }
        $argList = "`"$scriptPath`" --no-pause --install-updates --target `"$targetHost`""
        if ($queryString -match "reboot=1" -or $queryString -match "reboot=true" -or $queryString -match "reboot=yes") {
            $argList += " --reboot"
        }
        if ($parts.Length -gt 1 -and $queryString -match "email=([^&]+)") {
            $customEmail = [System.Uri]::UnescapeDataString($matches[1])
            $argList += " --email `"$customEmail`""
        }
        Start-Process -FilePath $pyExe -ArgumentList $argList -WindowStyle Hidden
        exit
    }

    if ($action -eq "test-email" -or $queryString -match "action=test-email") {
        # Testar Envio de Email M365 de forma silenciosa
        $pyExe = "python.exe"
        $venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
        if (Test-Path $venvPy) { $pyExe = $venvPy }
        $scriptPath = Join-Path $PSScriptRoot "executar_auditoria_windows.py"
        $customEmail = "nuno.oliveira@cm-benavente.pt"
        if ($parts.Length -gt 1 -and $queryString -match "email=([^&]+)") {
            $customEmail = [System.Uri]::UnescapeDataString($matches[1])
        }
        $argList = "`"$scriptPath`" --no-pause --test-email --email `"$customEmail`""
        Start-Process -FilePath $pyExe -ArgumentList $argList -WindowStyle Hidden
        exit
    }

    if ($action -eq "audit" -or $action -eq "win_audit" -or $serverFqdn.ToLower() -eq "audit" -or $serverFqdn.ToLower() -eq "winservers") {
        # Executar a Auditoria dos Servidores Windows completamente EMBUTIDA / SILENCIOSA (sem abrir janela externa)
        $pyExe = "python.exe"
        $venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
        if (Test-Path $venvPy) { $pyExe = $venvPy }
        $scriptPath = Join-Path $PSScriptRoot "executar_auditoria_windows.py"
        $targetHost = "ALL"
        if ($parts.Length -gt 1 -and $queryString -match "target=([^&]+)") {
            $targetHost = [System.Uri]::UnescapeDataString($matches[1])
        }
        $argList = "`"$scriptPath`" --no-pause --target `"$targetHost`""
        if ($action -eq "test" -or $action -eq "winrm" -or $queryString -match "test-winrm") {
            $argList += " --test-winrm"
        }
        if ($queryString -match "force") {
            $argList += " --force-email"
        }
        if ($parts.Length -gt 1 -and $queryString -match "email=([^&]+)") {
            $customEmail = [System.Uri]::UnescapeDataString($matches[1])
            $argList += " --email `"$customEmail`""
        }
        Start-Process -FilePath $pyExe -ArgumentList $argList -WindowStyle Hidden
        exit
    }

    if ($action -eq "start_service" -or $action -eq "start" -or $action -eq "service") {
        # Iniciar o daemon local rds_service.py se não estiver a correr
        $vbsPath = Join-Path $PSScriptRoot "run_rds_service.vbs"
        if (Test-Path $vbsPath) {
            Start-Process -FilePath "wscript.exe" -ArgumentList "`"$vbsPath`""
        }
        exit
    }

    if ($action -eq "message" -or $action -eq "msg") {
        # Enviar mensagem pop-up via msg.exe em segundo plano
        $msgArgStr = "$sessionId /SERVER:$serverShort /TIME:60 `"$msgText`""
        Start-Process -FilePath "msg.exe" -ArgumentList $msgArgStr -WindowStyle Hidden
    } else {
        # Matar instâncias anteriores ou penduradas de mstsc.exe para garantir que a nova ligação não bloqueia
        Stop-Process -Name "mstsc" -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 300

        # Iniciar sessão Shadow no MSTSC com os parâmetros formatados corretamente
        $argList = @("/v:$serverFqdn", "/shadow:$sessionId")
        if ($control) { $argList += "/control" }
        if ($noConsent) { $argList += "/noConsentPrompt" }
        $argStr = $argList -join " "

        Start-Process -FilePath "mstsc.exe" -ArgumentList $argStr
    }
} catch {
    # Silencioso
}
