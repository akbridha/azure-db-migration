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
	Valid options: 'hira_doc', 'hira_evidence', 'hira_histories', 'hira_peraturan', 'hira_minor_tables', 'all'

.EXAMPLE
	.\convert_all_mysql_to_tsql.ps1

.EXAMPLE
	.\convert_all_mysql_to_tsql.ps1 -Tables 'hira_doc'

.NOTES
	Author: Database Migration Engineer
	Date: 2025
	Version: 2.0
	Requires: PowerShell 5.0 or later, Python 3.7+
#>

[CmdletBinding()]
param(
	[ValidateSet('hira_doc', 'hira_evidence', 'hira_histories', 'hira_peraturan', 'hira_minor_tables', 'all')]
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
Write-Host "  1. hira_doc (275 rows)" -ForegroundColor Gray
Write-Host "  2. hira_evidence (10 rows)" -ForegroundColor Gray
Write-Host "  3. hira_histories (1,347 rows)" -ForegroundColor Gray
Write-Host "  4. hira_peraturan (1,357 rows)" -ForegroundColor Gray
Write-Host "  5. hira_minor_tables (10 tables, 265 rows)" -ForegroundColor Gray
Write-Host "  Total: 14 tables, 3,254 rows" -ForegroundColor Yellow
Write-Host ""

$convertedTables = @()
$failedTables = @()

# Define converter scripts (using Python converters)
$converters = [ordered]@{
	'hira_doc' = @{
		script = 'convert_hira_doc_mysql_to_tsql.py'
		name = 'hira_doc'
		rows = 275
	}
	'hira_evidence' = @{
		script = 'convert_hira_evidence_mysql_to_tsql.py'
		name = 'hira_evidence'
		rows = 10
	}
	'hira_histories' = @{
		script = 'convert_hira_histories_mysql_to_tsql.py'
		name = 'hira_histories'
		rows = 1347
	}
	'hira_peraturan' = @{
		script = 'convert_hira_peraturan_mysql_to_tsql.py'
		name = 'hira_peraturan'
		rows = 1357
	}
	'hira_minor_tables' = @{
		script = 'convert_hira_minor_tables_mysql_to_tsql.py'
		name = 'hira_minor_tables (10 tables)'
		rows = 265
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
	$scriptPath = Join-Path $scriptDir $converter.script

	if (-not (Test-Path $scriptPath)) {
		Write-Host "[ERROR] Converter script not found: $scriptPath" -ForegroundColor Red
		$failedTables += $table
		continue
	}

	Write-Host "[$i/$($tablesToRun.Count)] Converting $($converter.name) ($($converter.rows) rows)..." -ForegroundColor Cyan

	try {
		python $scriptPath
		if ($LASTEXITCODE -eq 0) {
			Write-Host "[OK] $($converter.name) conversion completed!" -ForegroundColor Green
			$convertedTables += $table
		} else {
			Write-Host "[ERROR] $($converter.name) conversion failed with exit code $LASTEXITCODE" -ForegroundColor Red
			$failedTables += $table
		}
	} catch {
		Write-Host "[ERROR] $($converter.name) conversion failed: $_" -ForegroundColor Red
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
	Write-Host "[OK] Successfully converted tables:" -ForegroundColor Green
	foreach ($table in $convertedTables) {
		$converter = $converters[$table]
		Write-Host "  * $($converter.name) ($($converter.rows) rows)" -ForegroundColor Green
	}
	Write-Host ""
}

if ($failedTables.Count -gt 0) {
	Write-Host "[ERROR] Failed conversions:" -ForegroundColor Red
	foreach ($table in $failedTables) {
		Write-Host "  * $table" -ForegroundColor Red
	}
	Write-Host ""
}

Write-Host "Generated T-SQL files in convert_result/:" -ForegroundColor Yellow
Write-Host "  * convert_result/hira_doc_tsql_full.sql" -ForegroundColor Gray
Write-Host "  * convert_result/hira_evidence_tsql.sql" -ForegroundColor Gray
Write-Host "  * convert_result/hira_histories_tsql.sql" -ForegroundColor Gray
Write-Host "  * convert_result/hira_peraturan_tsql.sql" -ForegroundColor Gray
Write-Host "  * convert_result/hira_minor_tables_tsql.sql" -ForegroundColor Gray
Write-Host ""
Write-Host "Total: 14 tables, 3,254 rows ready for deployment." -ForegroundColor Green
Write-Host ""

Write-Host "Next Steps:" -ForegroundColor Yellow
Write-Host "  1. Run automated test suite: python test_conversions.py" -ForegroundColor Gray
Write-Host "  2. Connect to target SQL Server / Azure SQL database" -ForegroundColor Gray
Write-Host "  3. Deploy scripts in convert_result/ in order" -ForegroundColor Gray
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
