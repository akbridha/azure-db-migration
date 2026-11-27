@echo off
REM ========================================================================
REM MySQL to T-SQL Migration Master Script
REM Converts all XMMS database tables from MySQL to SQL Server
REM ========================================================================

setlocal enabledelayedexpansion
cd /d D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms

echo.
echo ========================================================================
echo MySQL to T-SQL Conversion Master Script
echo ========================================================================
echo.
echo This script will convert the following MySQL tables to T-SQL:
echo   1. hira_doc (226 rows)
echo   2. hira_evidence (7 rows)
echo.

REM Check if Python is available
where python >nul 2>&1
if %errorlevel% equ 0 (
	echo Python 3 detected. Using Python converters...
	echo.

	echo [1/2] Converting hira_doc table...
	python3 convert_hira_doc_mysql_to_tsql.py
	if !errorlevel! neq 0 (
		echo Error: hira_doc conversion failed!
		exit /b 1
	)
	echo.

	echo [2/2] Converting hira_evidence table...
	python3 convert_hira_evidence_mysql_to_tsql.py
	if !errorlevel! neq 0 (
		echo Error: hira_evidence conversion failed!
		exit /b 1
	)
	echo.
) else (
	echo Python not found. Attempting to use PowerShell...
	echo.

	echo [1/2] Converting hira_doc table...
	powershell -NoProfile -ExecutionPolicy Bypass -Command "& '.\convert_hira_doc_mysql_to_tsql.ps1'"
	if !errorlevel! neq 0 (
		echo Error: hira_doc conversion failed!
		exit /b 1
	)
	echo.

	echo [2/2] Converting hira_evidence table...
	powershell -NoProfile -ExecutionPolicy Bypass -Command "& '.\convert_hira_evidence_mysql_to_tsql.ps1'"
	if !errorlevel! neq 0 (
		echo Error: hira_evidence conversion failed!
		exit /b 1
	)
	echo.
)

echo.
echo ========================================================================
echo Conversion Complete!
echo ========================================================================
echo.
echo Generated T-SQL files (in convert_result\):
echo   * convert_result\hira_doc_tsql_full.sql
echo   * convert_result\hira_evidence_tsql.sql
echo.
echo Next Steps:
echo   1. Open SQL Server Management Studio (SSMS)
echo   2. Connect to target SQL Server instance
echo   3. Open convert_result\hira_doc_tsql_full.sql
echo   4. Execute (F5)
echo   5. Open convert_result\hira_evidence_tsql.sql
echo   6. Execute (F5)
echo   7. Verify: SELECT COUNT(*) FROM hira_doc; (should be 226)
echo   8. Verify: SELECT COUNT(*) FROM hira_evidence; (should be 7)
echo.
pause
