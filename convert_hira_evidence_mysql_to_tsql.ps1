#!/usr/bin/env powershell
<#
.SYNOPSIS
	MySQL to T-SQL Converter for hira_evidence Table
	Converts MySQL INSERT statements with BLOB data to T-SQL syntax

.DESCRIPTION
	This script converts MySQL dump files containing the hira_evidence table
	(which includes BLOB columns for image data) into T-SQL INSERT statements
	compatible with SQL Server.

.PARAMETER InputFile
	Path to the input MySQL dump file (hira_evidence.sql)

.PARAMETER OutputFile
	Path to the output T-SQL file (hira_evidence_tsql.sql)

.EXAMPLE
	.\convert_hira_evidence_mysql_to_tsql.ps1 -InputFile ".\hira_evidence.sql" -OutputFile ".\hira_evidence_tsql.sql"

.NOTES
	Author: Database Migration Engineer
	Date: 2024
	Version: 1.0
	Handles binary BLOB data with hexadecimal encoding
#>

[CmdletBinding()]
param(
	[string]$InputFile = "$PSScriptRoot\raw\hira_evidence.sql",
	[string]$OutputFile = "$PSScriptRoot\convert_result\hira_evidence_tsql.sql"
)

# Check input file exists
if (-not (Test-Path $InputFile)) {
	Write-Error "Input file not found: $InputFile"
	exit 1
}

Write-Host "Starting hira_evidence conversion..." -ForegroundColor Cyan

# Read input file
Write-Host "Reading input file..."
$content = Get-Content -Path $InputFile -Raw -Encoding UTF8

# Extract columns from INSERT statement
Write-Host "Extracting column information..."
$columnsMatch = [regex]::Match($content, 'INSERT INTO `hira_evidence`\s*\((.*?)\)\s*VALUES', [System.Text.RegularExpressions.RegexOptions]::Singleline -bor [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)

if (-not $columnsMatch.Success) {
	Write-Error "Could not find INSERT INTO statement"
	exit 1
}

$columnsStr = $columnsMatch.Groups[1].Value
$columns = @()
$currentCol = ""
$inQuote = $false

foreach ($char in $columnsStr.ToCharArray()) {
	if ($char -eq '`') {
		$inQuote = -not $inQuote
	} elseif ($char -eq ',' -and -not $inQuote) {
		$columns += $currentCol.Trim()
		$currentCol = ""
	} else {
		$currentCol += $char
	}
}
if ($currentCol.Trim()) {
	$columns += $currentCol.Trim()
}

# Remove backticks from column names
$columns = $columns | ForEach-Object { $_.Replace('`', '') }
Write-Host "✓ Found $($columns.Count) columns: $($columns -join ', ')" -ForegroundColor Green

# Extract VALUES section
Write-Host "Extracting row data..."
$valuesMatch = [regex]::Match($content, 'VALUES\s*(.*?);', [System.Text.RegularExpressions.RegexOptions]::Singleline -bor [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)

if (-not $valuesMatch.Success) {
	Write-Error "Could not find VALUES section"
	exit 1
}

$valuesStr = $valuesMatch.Groups[1].Value

# Parse rows from VALUES section
$rows = @()
$depth = 0
$currentRow = ""
$inString = $false
$i = 0

while ($i -lt $valuesStr.Length) {
	$char = $valuesStr[$i]

	# Handle escape sequences
	if ($char -eq '\' -and $i + 1 -lt $valuesStr.Length -and $inString) {
		$currentRow += $char + $valuesStr[$i + 1]
		$i += 2
		continue
	}

	# Track string state
	if ($char -eq "'" -and ($i -eq 0 -or $valuesStr[$i-1] -ne '\')) {
		$inString = -not $inString
	}

	# Track parenthesis depth
	if (-not $inString) {
		if ($char -eq '(') {
			$depth++
			if ($depth -eq 1) {
				$currentRow = ""
				$i++
				continue
			}
		} elseif ($char -eq ')') {
			$depth--
			if ($depth -eq 0) {
				if ($currentRow.Trim()) {
					$rows += $currentRow.Trim()
				}
				$currentRow = ""
				$i++
				continue
			}
		} elseif ($char -eq ',' -and $depth -eq 0) {
			$i++
			continue
		}
	}

	$currentRow += $char
	$i++
}

Write-Host "✓ Extracted $($rows.Count) rows" -ForegroundColor Green

# Function to convert a MySQL value to T-SQL
function ConvertToTSQLValue {
	param([string]$value)

	$value = $value.Trim()

	# NULL handling
	if ($value -eq 'NULL' -or $value.ToUpper() -eq 'NULL') {
		return 'NULL'
	}

	# Binary data with MySQL introducer (_binary 0x...)
	if ($value.ToLower().StartsWith('_binary')) {
		$stripped = $value.Substring(7).Trim()
		if ($stripped -match '^0x[0-9a-fA-F]+$') {
			return $stripped
		}
		$value = $stripped
	}

	# Binary data (0x prefix) - hexadecimal BLOB
	if ($value -match '^0x[0-9a-fA-F]+$') {
		return $value  # Keep hex literal as-is
	}

	# String literals (single-quoted)
	if ($value.StartsWith("'") -and $value.EndsWith("'")) {
		$content = $value.Substring(1, $value.Length - 2)

		# Unescape MySQL escapes
		$content = $content.Replace("\'", "'")
		$content = $content.Replace('\"', '"')
		$content = $content.Replace("\\", "\")
		$content = $content.Replace("`n", "' + CHAR(10) + N'")
		$content = $content.Replace("`r", "' + CHAR(13) + N'")

		# Escape single quotes for T-SQL
		$content = $content.Replace("'", "''")

		return "N'$content'"
	}

	# Numeric values
	if ($value -match '^\-?\d+$') {
		return $value
	}

	# Boolean values
	if ($value.ToUpper() -eq 'TRUE') {
		return '1'
	}
	if ($value.ToUpper() -eq 'FALSE') {
		return '0'
	}

	# Default: treat as string
	$escaped = $value.Replace("'", "''")
	return "N'$escaped'"
}

# Function to parse row values
function ParseRowValues {
	param([string]$rowStr)

	$values = @()
	$currentVal = ""
	$inString = $false
	$i = 0

	while ($i -lt $rowStr.Length) {
		$char = $rowStr[$i]

		# Handle escape sequences
		if ($char -eq '\' -and $i + 1 -lt $rowStr.Length -and $inString) {
			$currentVal += $char + $rowStr[$i + 1]
			$i += 2
			continue
		}

		# Track string state
		if ($char -eq "'" -and ($i -eq 0 -or $rowStr[$i-1] -ne '\')) {
			$inString = -not $inString
		}

		# Delimiter is comma outside strings
		if ($char -eq ',' -and -not $inString) {
			$values += $currentVal.Trim()
			$currentVal = ""
		} else {
			$currentVal += $char
		}

		$i++
	}

	if ($currentVal.Trim()) {
		$values += $currentVal.Trim()
	}

	return $values
}

# Generate T-SQL output
Write-Host "Generating T-SQL output..."

$output = @()
$output += "-- T-SQL Migration: hira_evidence table from MySQL"
$output += "-- Converted from MySQL 8.0.46 Database Dump"
$output += "-- Original file: hira_evidence.sql"
$output += "-- Total rows: $($rows.Count)"
$output += "--"
$output += "-- Note: This table contains BLOB columns (foto, fotobig) with binary image data"
$output += "-- Binary data is stored as hexadecimal literals (0x...)"
$output += ""
$output += "SET IDENTITY_INSERT [hira_evidence] ON;"
$output += ""

# Build column list
$columnList = '[' + ($columns -join '], [') + ']'

# Process rows in batches of 1000
$batchSize = 1000
for ($batchStart = 0; $batchStart -lt $rows.Count; $batchStart += $batchSize) {
	$batchEnd = [Math]::Min($batchStart + $batchSize, $rows.Count)
	$batchRows = $rows[$batchStart..($batchEnd - 1)]

	$output += "INSERT INTO [hira_evidence] ($columnList) VALUES"

	for ($idx = 0; $idx -lt $batchRows.Count; $idx++) {
		$row = $batchRows[$idx]
		$values = ParseRowValues -rowStr $row

		# Convert each value
		$convertedValues = @()
		foreach ($val in $values) {
			$convertedValues += ConvertToTSQLValue -value $val
		}

		# Build value line
		$valueLine = "`t(" + ($convertedValues -join ", ") + ")"
		if ($idx -lt $batchRows.Count - 1) {
			$valueLine += ","
		} else {
			$valueLine += ";"
		}

		$output += $valueLine
	}

	$output += ""
}

# Closing statements
$output += "SET IDENTITY_INSERT [hira_evidence] OFF;"
$output += ""
$output += "-- Migration complete. $($rows.Count) rows converted successfully."

# Write output file
Write-Host "Writing output file..."
try {
	$outputDir = Split-Path -Parent $OutputFile
	if ($outputDir -and -not (Test-Path $outputDir)) {
		New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
	}
	$output | Out-File -FilePath $OutputFile -Encoding UTF8
	Write-Host "✓ Output written to: $OutputFile" -ForegroundColor Green
	Write-Host "✓ Total rows converted: $($rows.Count)" -ForegroundColor Green
	Write-Host ""
	Write-Host "✓ Conversion completed successfully!" -ForegroundColor Green
} catch {
	Write-Error "Error writing output file: $_"
	exit 1
}
