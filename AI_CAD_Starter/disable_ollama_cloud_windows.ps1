$ErrorActionPreference = 'Stop'
$ollamaDir = Join-Path $env:USERPROFILE '.ollama'
New-Item -ItemType Directory -Force -Path $ollamaDir | Out-Null
$configPath = Join-Path $ollamaDir 'server.json'
$config = @{}

if (Test-Path $configPath) {
    try {
        $existing = Get-Content -Path $configPath -Raw | ConvertFrom-Json
        if ($null -ne $existing) {
            foreach ($property in $existing.PSObject.Properties) {
                $config[$property.Name] = $property.Value
            }
        }
    }
    catch {
        throw "Не удалось разобрать $configPath. Сохраните резервную копию и проверьте JSON вручную. Ошибка: $($_.Exception.Message)"
    }
}

$config['disable_ollama_cloud'] = $true
$json = $config | ConvertTo-Json -Depth 20
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($configPath, $json, $utf8NoBom)
[Environment]::SetEnvironmentVariable('OLLAMA_NO_CLOUD', '1', 'User')

Write-Host "Облачные функции Ollama отключены в $configPath" -ForegroundColor Green
Write-Host "Полностью завершите Ollama из системного трея и запустите её снова."
Write-Host "После запуска проверьте: ollama list, ollama ps."
