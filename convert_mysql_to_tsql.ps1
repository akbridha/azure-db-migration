$baseDir = $PSScriptRoot
if (-not $baseDir) { $baseDir = Get-Location }
$sourceFile = Join-Path $baseDir 'raw\hira_doc.sql'
$outputDir = Join-Path $baseDir 'convert_result'
$outputFile = Join-Path $outputDir 'hira_doc_tsql_full.sql'

if (-not (Test-Path $outputDir)) {
	New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
}

# Read the entire file
$content = Get-Content -Path $sourceFile -Raw -Encoding UTF8

# Extract the INSERT INTO statement
$insertMatch = [regex]::Match($content, 'INSERT INTO `hira_doc`\s*\((.*?)\)\s*VALUES\s*(.*?);', [System.Text.RegularExpressions.RegexOptions]::Singleline)

if (-not $insertMatch.Success) {
	Write-Error "Could not find INSERT statement"
	exit 1
}

$columnsStr = $insertMatch.Groups[1].Value
$valuesStr = $insertMatch.Groups[2].Value

# Parse columns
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

Write-Host "Found $($columns.Count) columns"
Write-Host "Total INSERT data length: $($valuesStr.Length) characters"

# Parse rows - extract the tuple values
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

Write-Host "Extracted $($rows.Count) rows"

# Function to convert MySQL value to T-SQL
function ConvertToTSQL {
	param([string]$value)

	$value = $value.Trim()

	if ($value -eq 'NULL') {
		return 'NULL'
	} elseif ($value.StartsWith("'") -and $value.EndsWith("'")) {
		# String literal - remove quotes and unescape
		$content = $value.Substring(1, $value.Length - 2)

		# Unescape MySQL escapes
		$content = $content.Replace("\'", "'")
		$content = $content.Replace('\"', '"')
		$content = $content.Replace("\\", "\")
		$content = $content.Replace("\n", "' + CHAR(10) + N'")
		$content = $content.Replace("\r", "' + CHAR(13) + N'")
		$content = $content.Replace("\/", "/")

		# Escape single quotes for T-SQL
		$content = $content.Replace("'", "''")

		return "N'$content'"
	} elseif ($value -match '^\d+$' -or ($value.StartsWith('-') -and $value.Substring(1) -match '^\d+$')) {
		# Integer
		return $value
	} elseif ($value.ToUpper() -eq 'TRUE') {
		return '1'
	} elseif ($value.ToUpper() -eq 'FALSE') {
		return '0'
	} else {
		# Treat as string
		$escaped = $value.Replace("'", "''")
		return "N'$escaped'"
	}
}

# Generate T-SQL output
$output = @()
$output += "-- T-SQL Migration: hira_doc table from MySQL"
$output += "-- Converted from MySQL 8.0.46 Database Dump"
$output += "-- Original file: hira_doc.sql"
$output += "-- Total rows: $($rows.Count)"
$output += ""
$output += "SET IDENTITY_INSERT [hira_doc] ON;"
$output += ""

# Build column list
$columnList = '[' + ($columns -join '], [') + ']'

# Process rows in batches of 1000
$batchSize = 1000
for ($batchStart = 0; $batchStart -lt $rows.Count; $batchStart += $batchSize) {
	$batchEnd = [Math]::Min($batchStart + $batchSize, $rows.Count)
	$batchRows = $rows[$batchStart..($batchEnd - 1)]

	$output += "INSERT INTO [hira_doc] ($columnList) VALUES"

	for ($idx = 0; $idx -lt $batchRows.Count; $idx++) {
		$row = $batchRows[$idx]
		$values = @()
		$currentVal = ""
		$inStr = $false
		$j = 0

		while ($j -lt $row.Length) {
			$c = $row[$j]

			if ($c -eq '\' -and $j + 1 -lt $row.Length -and $inStr) {
				$currentVal += $c + $row[$j + 1]
				$j += 2
				continue
			}

			if ($c -eq "'" -and ($j -eq 0 -or $row[$j-1] -ne '\')) {
				$inStr = -not $inStr
			}

			if ($c -eq ',' -and -not $inStr) {
				$values += $currentVal.Trim()
				$currentVal = ""
			} else {
				$currentVal += $c
			}

			$j++
		}

		if ($currentVal.Trim()) {
			$values += $currentVal.Trim()
		}

		# Convert values
		$convertedValues = @()
		foreach ($val in $values) {
			$convertedValues += ConvertToTSQL -value $val
		}

		# Build the value line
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

$output += "SET IDENTITY_INSERT [hira_doc] OFF;"
$output += ""
$output += "-- Migration complete. $($rows.Count) rows converted."

# Write output
$output | Out-File -FilePath $outputFile -Encoding UTF8 -NoNewline

Write-Host "Conversion complete!"
Write-Host "Output written to: $outputFile"
Write-Host "Total rows converted: $($rows.Count)"
