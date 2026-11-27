#!/usr/bin/env powershell
<#
.SYNOPSIS
	MySQL to T-SQL Conversion Master Script
	Converts all XMMS database tables from MySQL to SQL Server

.DESCRIPTION
	This script orchestrates the conversion of all MySQL database dumps
	to T-SQL format for SQL Server. It runs converters sequentially and
	provides status updates.

.PARAMETER Tables
	Specific tables to convert. Defaults to all tables.
	Valid options: 'hira_doc', 'hira_evidence'

.EXAMPLE
	.\convert_all_mysql_to_tsql.ps1

.EXAMPLE
	.\convert_all_mysql_to_tsql.ps1 -Tables 'hira_doc'

.NOTES
	Author: Database Migration Engineer
	Date: 2024
	Version: 1.0
	Requires: PowerShell 5.0 or later
#>

[CmdletBinding()]
param(
	[ValidateSet('hira_doc', 'hira_evidence', 'all')]
	[string]$Tables = 'all'
)

# Set error action preference
$ErrorActionPreference = 'Stop'

# Change to script directory
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $scriptDir

Write-Host ""
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host "MySQL to T-SQL Conversion Master Script" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host ""

Write-Host "This script will convert the following MySQL tables to T-SQL:" -ForegroundColor Yellow
Write-Host "  1. hira_doc (226 rows)" -ForegroundColor Gray
Write-Host "  2. hira_evidence (7 rows)" -ForegroundColor Gray
Write-Host ""

$convertedTables = @()
$failedTables = @()

# Define converter scripts
$converters = @{
	'hira_doc' = @{
		script = '.\convert_hira_doc_mysql_to_tsql.ps1'
		name = 'hira_doc'
		rows = 226
	}
	'hira_evidence' = @{
		script = '.\convert_hira_evidence_mysql_to_tsql.ps1'
		name = 'hira_evidence'
		rows = 7
	}
}

# Determine which tables to convert
$tablesToRun = @()
if ($Tables -eq 'all') {
	$tablesToRun = $converters.Keys
} else {
	$tablesToRun = @($Tables)
}

# Run converters
$i = 1
foreach ($table in $tablesToRun) {
	$converter = $converters[$table]

	if (-not (Test-Path $converter.script)) {
		Write-Host "✗ Converter script not found: $($converter.script)" -ForegroundColor Red
		$failedTables += $table
		continue
	}

	Write-Host "[$i/$($tablesToRun.Count)] Converting $($converter.name) table ($($converter.rows) rows)..." -ForegroundColor Cyan

	try {
		& $converter.script
		Write-Host "✓ $($converter.name) conversion completed!" -ForegroundColor Green
		$convertedTables += $table
	} catch {
		Write-Host "✗ $($converter.name) conversion failed: $_" -ForegroundColor Red
		$failedTables += $table
	}

	Write-Host ""
	$i++
}

# Summary
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host "Conversion Summary" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host ""

if ($convertedTables.Count -gt 0) {
	Write-Host "✓ Successfully converted tables:" -ForegroundColor Green
	foreach ($table in $convertedTables) {
		$converter = $converters[$table]
		Write-Host "  * $($converter.name) ($($converter.rows) rows)" -ForegroundColor Green
	}
	Write-Host ""
}

if ($failedTables.Count -gt 0) {
	Write-Host "✗ Failed conversions:" -ForegroundColor Red
	foreach ($table in $failedTables) {
		Write-Host "  * $table" -ForegroundColor Red
	}
	Write-Host ""
}

Write-Host "Generated T-SQL files in convert_result/:" -ForegroundColor Yellow
Write-Host "  * convert_result/hira_doc_tsql_full.sql" -ForegroundColor Gray
Write-Host "  * convert_result/hira_evidence_tsql.sql" -ForegroundColor Gray
Write-Host ""

Write-Host "Next Steps:" -ForegroundColor Yellow
Write-Host "  1. Open SQL Server Management Studio (SSMS)" -ForegroundColor Gray
Write-Host "  2. Connect to target SQL Server instance" -ForegroundColor Gray
Write-Host "  3. For each generated file:" -ForegroundColor Gray
Write-Host "     a. Open the file (File → Open → Query File)" -ForegroundColor Gray
Write-Host "     b. Execute (F5 or Execute button)" -ForegroundColor Gray
Write-Host "  4. Verify migrations:" -ForegroundColor Gray
Write-Host "     SELECT COUNT(*) FROM [hira_doc];       -- expect 226" -ForegroundColor Gray
Write-Host "     SELECT COUNT(*) FROM [hira_evidence];  -- expect 7" -ForegroundColor Gray
Write-Host ""

Write-Host "========================================================================" -ForegroundColor Cyan

# Pop back to original directory
Pop-Location

# Exit with appropriate code
if ($failedTables.Count -gt 0) {
	exit 1
} else {
	exit 0
}
