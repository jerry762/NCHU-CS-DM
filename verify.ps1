Copy-Item data/processed/reproduction_manifest.json `
    "$env:TEMP\manifest_v2_before.json"

python scripts/reproduce_preprocessing.py

$before = Get-FileHash "$env:TEMP\manifest_v2_before.json"
$after = Get-FileHash data/processed/reproduction_manifest.json

$before.Hash -eq $after.Hash