# MySQL to T-SQL Conversion Guide

This directory contains conversion tools for migrating MySQL database dumps to SQL Server T-SQL format.

## Files Overview

### Source MySQL Dump Files
- **`raw/hira_doc.sql`** — MySQL dump of `hira_doc` table (~226 rows)
  - Contains complex nested JSON in text columns
  - Multiple status tracking fields
  - Date/timestamp fields
  - Text-based evidence data

- **`raw/hira_evidence.sql`** — MySQL dump of `hira_evidence` table (~7 rows)
  - Contains BLOB columns (`foto`, `fotobig`) with binary image data
  - Hexadecimal-encoded binary literals (0x...)
  - References to document IDs

### Conversion Tools

#### For `hira_doc` table:

**Python Version:**
```bash
python3 convert_hira_doc_mysql_to_tsql.py
```
- Input: `raw/hira_doc.sql`
- Output: `hira_doc_tsql_full.sql`
- Handles: JSON structures, escaped quotes, newlines, Unicode characters

**PowerShell Version:**
```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
& '.\convert_hira_doc_mysql_to_tsql.ps1'
```
- Input: `raw/hira_doc.sql`
- Output: `hira_doc_tsql_full.sql`
- Handles: Same as Python version

---

#### For `hira_evidence` table:

**Python Version:**
```bash
python3 convert_hira_evidence_mysql_to_tsql.py
```
- Input: `raw/hira_evidence.sql`
- Output: `hira_evidence_tsql.sql`
- Handles: Binary BLOB data, hexadecimal literals, file metadata

**PowerShell Version:**
```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
& '.\convert_hira_evidence_mysql_to_tsql.ps1'
```
- Input: `raw/hira_evidence.sql`
- Output: `hira_evidence_tsql.sql`
- Handles: Same as Python version

---

## Conversion Features

### Both Converters Handle:

1. **Identifier Conversion**
   - MySQL backticks (`` ` ``) → SQL Server brackets (`[ ]`)

2. **String Escaping**
   - MySQL `\'` → T-SQL `''` (doubled single quotes)
   - MySQL `\"` → T-SQL `"` (double quote as-is in N'...')
   - MySQL `\\` → T-SQL `\` (backslash preserved)
   - MySQL `\r\n` → T-SQL `CHAR(13) + CHAR(10)`
   - MySQL `\n` → T-SQL `CHAR(10)` (line feed)
   - MySQL `\/` → T-SQL `/` (forward slash - JSON safe)

3. **Data Types**
   - NULL values → NULL
   - TRUE/FALSE → 1/0 (bit values)
   - Numeric strings → int/bigint as-is
   - Text + JSON → NVARCHAR(MAX) with `N''` prefix (Unicode)

4. **Binary Data (hira_evidence specific)**
   - Hexadecimal BLOB literals (0x...) → Preserved as-is
   - MySQL `_binary` prefix → Removed, hex value preserved
   - Supports longblob columns (`foto`, `fotobig`)

5. **Batch Processing**
   - T-SQL limit: 1,000 rows per INSERT statement
   - Automatically splits large datasets into multiple batches
   - Both tables fit in single batches (226 + 7 rows)

6. **Identity Column Management**
   - Wraps INSERT statements with `SET IDENTITY_INSERT [TableName] ON/OFF`
   - Preserves original ID values from MySQL source

---

## Usage Instructions

### Quick Start

#### Step 1: Choose Your Converter
Choose **either** Python or PowerShell (not both needed):

**Option A: Python (Recommended)**
```bash
cd D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms
python3 convert_hira_doc_mysql_to_tsql.py
python3 convert_hira_evidence_mysql_to_tsql.py
```

**Option B: PowerShell**
```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
cd 'D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms'
& '.\convert_hira_doc_mysql_to_tsql.ps1'
& '.\convert_hira_evidence_mysql_to_tsql.ps1'
```

#### Step 2: Execute Generated Scripts in SQL Server
In SQL Server Management Studio (SSMS):

```sql
-- For hira_doc table
USE [your_target_database];
GO

-- Open generated file: hira_doc_tsql_full.sql
-- Select All (Ctrl+A)
-- Execute (F5)
GO

-- For hira_evidence table
-- Open generated file: hira_evidence_tsql.sql
-- Select All (Ctrl+A)
-- Execute (F5)
GO
```

#### Step 3: Verify Migration
```sql
-- Check row counts
SELECT 'hira_doc' AS [Table], COUNT(*) AS [Rows] FROM [hira_doc]
UNION ALL
SELECT 'hira_evidence', COUNT(*) FROM [hira_evidence];

-- Expected:
-- Table          Rows
-- hira_doc       226
-- hira_evidence  7

-- Verify sample data
SELECT TOP 5 [id], [no_hira], [judul], [status_doc] 
FROM [hira_doc]
ORDER BY [id];

SELECT TOP 5 [id], [id_doc], [nama], [size]
FROM [hira_evidence]
ORDER BY [id];
```

---

## Output Files

After running converters, you'll get:

```
D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms\
├── hira_doc_tsql_full.sql          ← Generated T-SQL for hira_doc (226 rows)
├── hira_evidence_tsql.sql          ← Generated T-SQL for hira_evidence (7 rows)
├── convert_hira_doc_mysql_to_tsql.py
├── convert_hira_doc_mysql_to_tsql.ps1
├── convert_hira_evidence_mysql_to_tsql.py
├── convert_hira_evidence_mysql_to_tsql.ps1
└── raw/
	├── hira_doc.sql                ← Source MySQL dump
	└── hira_evidence.sql           ← Source MySQL dump
```

---

## Troubleshooting

### Error: "String or binary data would be truncated"
**Cause:** Column size too small for data being inserted
**Solution:** Check source table column definitions; increase varchar length if needed

### Error: "Syntax error near keyword 'VALUES'"
**Cause:** Improper quote escaping in string literals
**Solution:** Verify all single quotes are doubled (`''`) in generated SQL

### Error: "Violation of PRIMARY KEY constraint"
**Cause:** Table already contains data with same ID values
**Solution:** Truncate table first:
```sql
TRUNCATE TABLE [hira_doc];
TRUNCATE TABLE [hira_evidence];
```

### Error: "Unicode normalization issues" or "Invalid character"
**Cause:** Encoding mismatch or special characters
**Solution:** 
- Ensure T-SQL file is saved as UTF-8
- Verify all string literals have `N''` prefix
- Check SQL Server collation supports UTF-8

### Python "Module not found" error
**Cause:** Python 3 not installed
**Solution:** Use PowerShell converter instead, or install Python 3.8+

### PowerShell "execution policy" error
**Cause:** ExecutionPolicy prevents script execution
**Solution:** Run this first:
```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
```

---

## Technical Details

### Column Mapping

#### hira_doc Table
| MySQL Column | Type | T-SQL Type | Notes |
|---|---|---|---|
| id | int AUTO_INCREMENT | int | Identity column |
| no_hira | varchar(50) | NVARCHAR(50) | Document number |
| disusun_oleh | varchar(50) | NVARCHAR(50) | Created by |
| section | varchar(50) | NVARCHAR(50) | Department/section |
| judul | varchar(250) | NVARCHAR(250) | Title (supports Unicode) |
| sumber | text | NVARCHAR(MAX) | Source (JSON array) |
| resiko | text | NVARCHAR(MAX) | Risk (JSON nested array) |
| training | text | NVARCHAR(MAX) | Training notes (supports `\r\n`) |
| create_at | timestamp | datetime | Creation timestamp |

#### hira_evidence Table
| MySQL Column | Type | T-SQL Type | Notes |
|---|---|---|---|
| id | int AUTO_INCREMENT | int | Identity column |
| id_doc | varchar(100) | NVARCHAR(100) | Document reference |
| nama | varchar(50) | NVARCHAR(50) | Evidence name |
| foto | longblob | VARBINARY(MAX) | Thumbnail image (hex encoded) |
| fotobig | longblob | VARBINARY(MAX) | Full-size image (hex encoded) |
| size | varchar(50) | NVARCHAR(50) | File size |

---

## Performance Considerations

- **Batch Size:** 1,000 rows per INSERT (T-SQL limit)
  - hira_doc: 1 batch (226 rows)
  - hira_evidence: 1 batch (7 rows)

- **Execution Time:** 
  - hira_doc: ~2-5 seconds (depends on JSON column sizes)
  - hira_evidence: <1 second (small table)

- **Disk Space:**
  - Generated hira_doc_tsql_full.sql: ~50-100 MB (due to large JSON/text columns)
  - Generated hira_evidence_tsql.sql: ~10-20 MB (due to binary image data)

---

## Support & Customization

### To Modify Converter Behavior

**Python:** Edit the converter class in `convert_*_mysql_to_tsql.py`:
```python
def convert_value(self, value):
	# Customize value conversion logic here
```

**PowerShell:** Edit the `ConvertToTSQLValue` function in `.ps1` script:
```powershell
function ConvertToTSQLValue {
	# Customize value conversion logic here
}
```

### To Convert Other Tables

1. Copy converter template
2. Update table name references
3. Adjust column handling if needed
4. Run converter on new MySQL dump

---

## Migration Checklist

- [ ] Python 3 or PowerShell installed
- [ ] MySQL dump files in `raw/` subdirectory
- [ ] SQL Server instance running
- [ ] Target database created
- [ ] Run hira_doc converter
- [ ] Run hira_evidence converter
- [ ] Execute generated T-SQL scripts in SSMS
- [ ] Verify row counts match
- [ ] Spot-check sample data
- [ ] Run application tests
- [ ] Decommission MySQL database (if applicable)

---

## Version History

**v1.0** (2024)
- Initial release
- Support for hira_doc table (226 rows with complex JSON)
- Support for hira_evidence table (7 rows with BLOB images)
- Python 3 and PowerShell implementations
- Comprehensive error handling and documentation

---

**Last Updated:** 2024
**Compatibility:** SQL Server 2016+ (supports NVARCHAR(MAX), VARBINARY(MAX))
