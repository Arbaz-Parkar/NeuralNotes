param(
    [string]$WorkspaceId = "11111111-1111-4111-8111-111111111111",
    [string]$InputPath = "data\evaluation\research_multihop_dev.jsonl",
    [string]$OutputPath = "",
    [string]$QueryId = "",
    [ValidateRange(1, 20)]
    [int]$TopK = 1,
    [ValidateSet("both", "answer", "research")]
    [string]$Mode = "both"
)

$ErrorActionPreference = "Stop"

if (-not $OutputPath) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $OutputPath = "data\processed\evaluations\research-vs-answer-$stamp.jsonl"
}

$outputDirectory = Split-Path -Parent $OutputPath
if ($outputDirectory) {
    New-Item -ItemType Directory -Force $outputDirectory | Out-Null
}

if (Test-Path -LiteralPath $OutputPath) {
    throw "Output already exists; choose a new OutputPath: $OutputPath"
}

$cases = Get-Content -LiteralPath $InputPath |
    Where-Object { $_.Trim() } |
    ForEach-Object { $_ | ConvertFrom-Json }

if ($QueryId) {
    $cases = @($cases | Where-Object { $_.query_id -eq $QueryId })
    if ($cases.Count -eq 0) {
        throw "No evaluation case found with query_id '$QueryId'."
    }
}

$stopAfterError = $false

foreach ($case in $cases) {
    $body = @{
        workspace_id = $WorkspaceId
        query = $case.question
        top_k = $TopK
    } | ConvertTo-Json

    $modes = if ($Mode -eq "both") { @("answer", "research") } else { @($Mode) }
    foreach ($mode in $modes) {
        $timer = [System.Diagnostics.Stopwatch]::StartNew()
        $stepEvents = @()

        try {
            $response = Invoke-WebRequest `
                -Uri "http://127.0.0.1:8000/v1/$mode" `
                -Method Post `
                -ContentType "application/json" `
                -Body $body `
                -TimeoutSec 600 `
                -UseBasicParsing
            $timer.Stop()

            if ($mode -eq "answer") {
                $payload = $response.Content | ConvertFrom-Json
            } else {
                $normalizedContent = $response.Content -replace "\r\n", "`n"
                $blocks = $normalizedContent -split "`n{2,}"
                $stepEvents = @(
                    foreach ($block in $blocks) {
                        if ($block -match "(?m)^event: step$") {
                            $stepDataLine = ($block -split "`n" |
                                Where-Object { $_ -match "^data: " } |
                                Select-Object -First 1) -replace "^data: ", ""
                            $stepDataLine | ConvertFrom-Json
                        }
                    }
                )
                $eventBlock = $blocks |
                    Where-Object { $_ -match "(?m)^event: (result|error)$" } |
                    Select-Object -First 1

                if (-not $eventBlock) {
                    throw "Research response contained neither a result nor an error event."
                }

                $eventName = [regex]::Match(
                    $eventBlock,
                    "(?m)^event: (result|error)$"
                ).Groups[1].Value
                $dataLine = ($eventBlock -split "`n" |
                    Where-Object { $_ -match "^data: " } |
                    Select-Object -First 1) -replace "^data: ", ""
                $payload = $dataLine | ConvertFrom-Json

                if ($eventName -eq "error") {
                    throw "Research API error $($payload.status_code): $($payload.detail)"
                }
            }

            $record = [pscustomobject]@{
                query_id = $case.query_id
                mode = $mode
                top_k = $TopK
                reference_answer = $case.reference_answer
                elapsed_ms = [math]::Round($timer.Elapsed.TotalMilliseconds)
                answer = $payload.answer
                abstained = $payload.abstained
                claims = $payload.claims
                steps = $stepEvents
                error = $null
            }
        } catch {
            $timer.Stop()
            $record = [pscustomobject]@{
                query_id = $case.query_id
                mode = $mode
                top_k = $TopK
                reference_answer = $case.reference_answer
                elapsed_ms = [math]::Round($timer.Elapsed.TotalMilliseconds)
                answer = $null
                abstained = $null
                claims = @()
                steps = $stepEvents
                error = $_.Exception.Message
            }
            $stopAfterError = $true
        }

        $record | ConvertTo-Json -Depth 10 -Compress |
            Add-Content -LiteralPath $OutputPath -Encoding utf8
        Write-Host "$($case.query_id) $mode saved ($($record.elapsed_ms) ms)"

        if ($stopAfterError) {
            Write-Warning "Stopped after the first error. Completed results are saved in $OutputPath"
            break
        }
    }

    if ($stopAfterError) {
        break
    }
}

Write-Host "Results: $OutputPath"
