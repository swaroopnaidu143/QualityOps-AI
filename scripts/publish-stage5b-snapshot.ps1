# Export only approved aggregate fields from the reviewed Stage 3 local artifacts.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Read-Report($path) { Get-Content -LiteralPath $path -Raw | ConvertFrom-Json }
$import = Read-Report 'reports/data-quality/retail-ingest-20261216-152602.json'
$quality = Read-Report 'reports/data-quality/qualityshop-20261216-152727-01dcb5ee.json'
$defect = Read-Report 'reports/regression/defect-demo-20261216-153936.json'
if (-not $import.row_reconciliation_passed -or [int]$import.processed_rows -ne [int]$import.original_rows) {
    throw 'Import report does not reconcile.'
}
$rules = @{}
foreach ($entry in $quality.results) { $rules[$entry.rule_id] = $entry }
foreach ($name in @('HIST_DUPLICATE_CANDIDATE','HIST_MISSING_CUSTOMER_ID','HIST_PRODUCT_FORMAT','HIST_NEGATIVE_PRICE')) {
    if (-not $rules.ContainsKey($name) -or $rules[$name].records_checked -ne $import.processed_rows) {
        throw 'The historical result set does not match the reconciled import.'
    }
}
if ($quality.rule_count -ne @($quality.results).Count -or
    $rules.HIST_DUPLICATE_CANDIDATE.failed_records -ne [int]$import.duplicate_candidate_rows -or
    $rules.HIST_MISSING_CUSTOMER_ID.failed_records -ne $import.missing_values.CustomerID -or
    $rules.HIST_NEGATIVE_PRICE.failed_records -ne $import.invalid_prices -or
    -not $defect.intentional_defect.detected -or -not $defect.corrected_implementation.passed -or $defect.real_payment) {
    throw 'The reviewed reports do not reconcile or the controlled defect checks are incomplete.'
}
$runs = foreach ($spec in @(
    @('API', 'Earlier verification', 'reports/api/api-20261216-135347.json'),
    @('API', 'Final verification', 'reports/api/api-20261216-135944.json'),
    @('Browser', 'Earlier verification', 'reports/ui/ui-20261216-140140.json'),
    @('Browser', 'Final verification', 'reports/ui/ui-20261216-140707.json')
)) {
    $run = Read-Report $spec[2]
    if ($run.summary.total -ne ($run.summary.passed + $run.summary.failed + $run.summary.skipped + $run.summary.error)) {
        throw 'Execution report counts do not reconcile.'
    }
    [ordered]@{ engine=$spec[0]; checkpoint=$spec[1]; recorded_at=[string]$run.generated_at;
        passed=[int]$run.summary.passed; failed=[int]$run.summary.failed; skipped=[int]$run.summary.skipped;
        errors=[int]$run.summary.error; duration_seconds=[double]$run.duration_seconds }
}
$snapshot = [ordered]@{
    verification_date='2026-12-16'
    runs=@($runs)
    data_quality=[ordered]@{
        dataset='UCI Online Retail'
        source_records=[int]$import.processed_rows
        rules=[int]$quality.rule_count
        duplicate_groups=[int]$import.duplicate_candidate_groups
        duplicate_rows=[int]$rules.HIST_DUPLICATE_CANDIDATE.failed_records
        missing_customer_ids=[int]$rules.HIST_MISSING_CUSTOMER_ID.failed_records
        product_identifier_anomalies=[int]$rules.HIST_PRODUCT_FORMAT.failed_records
        negative_unit_prices=[int]$rules.HIST_NEGATIVE_PRICE.failed_records
    }
    checkout_example=[ordered]@{
        expected=([decimal]$defect.expected_total).ToString('0.00',[cultureinfo]::InvariantCulture)
        observed=([decimal]$defect.intentional_defect.observed_total).ToString('0.00',[cultureinfo]::InvariantCulture)
        corrected=([decimal]$defect.corrected_implementation.observed_total).ToString('0.00',[cultureinfo]::InvariantCulture)
    }
}
$target = Join-Path (Get-Location) 'backend/app/resources/quality_verification.json'
[IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
[IO.File]::WriteAllText($target, ($snapshot | ConvertTo-Json -Depth 8) + [Environment]::NewLine)
Write-Host 'Wrote the reviewed aggregate snapshot without execution identifiers or raw evidence.'
