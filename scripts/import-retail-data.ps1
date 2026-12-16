param([switch]$FullDataset)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
if (-not $FullDataset) { throw 'Full import is explicit. Re-run with -FullDataset after the 5,000-row catalog sample is verified.' }
$source = 'C:\Users\swaro\QualityOpsAI-Datasets\raw\online_retail\Online Retail.xlsx'
if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw 'The read-only UCI workbook is not available at the configured path.' }
Invoke-Stage3Python @('-m', 'automation.data_quality.inspect_workbook')
Invoke-Stage3Python @('-m', 'automation.data_quality.retail_ingest', '--batch-size', '3000')
Write-Host 'Dataset reconciliation completed. The workbook remains read-only and outside this repository.'
