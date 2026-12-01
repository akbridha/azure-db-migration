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
echo   1. hira_doc (275 rows)
echo   2. hira_evidence (10 rows)
echo   3. hira_histories (1,347 rows)
echo   4. hira_peraturan (1,357 rows)
echo   5. hira_minor_tables (10 tables, 265 rows)
echo      - hira_absensi (7 rows)
echo      - hira_doc_arsip (67 rows)
echo      - hira_kode_kondisi (153 rows)
echo      - hira_otp (10 rows)
echo      - hira_otp_arsip (4 rows)
echo      - hira_otp_evidence (0 rows)
echo      - hira_review_header_arsip (3 rows)
echo      - hira_risk_profiles (11 rows)
echo      - hira_risk_profiles_arsip (4 rows)
echo      - hira_sosialisasi (6 rows)
echo   Total: 14 tables, 3,254 rows
echo.

REM Check if Python is available
where python >nul 2>&1
if %errorlevel% equ 0 (
	echo Python detected. Using Python converters...
	echo.

	echo [1/5] Converting hira_doc table...
	python convert_hira_doc_mysql_to_tsql.py
	if !errorlevel! neq 0 (
		echo Error: hira_doc conversion failed!
		exit /b 1
	)
	echo.

	echo [2/5] Converting hira_evidence table...
	python convert_hira_evidence_mysql_to_tsql.py
	if !errorlevel! neq 0 (
		echo Error: hira_evidence conversion failed!
		exit /b 1
	)
	echo.

	echo [3/5] Converting hira_histories table...
	python convert_hira_histories_mysql_to_tsql.py
	if !errorlevel! neq 0 (
		echo Error: hira_histories conversion failed!
		exit /b 1
	)
	echo.

	echo [4/5] Converting hira_peraturan table...
	python convert_hira_peraturan_mysql_to_tsql.py
	if !errorlevel! neq 0 (
		echo Error: hira_peraturan conversion failed!
		exit /b 1
	)
	echo.

	echo [5/5] Converting hira_minor_tables [10 tables]...
	python convert_hira_minor_tables_mysql_to_tsql.py
	if !errorlevel! neq 0 (
		echo Error: hira_minor_tables conversion failed!
		exit /b 1
	)
	echo.
) else (
	echo Error: Python is required to run the converters.
	exit /b 1
)

echo.
echo ========================================================================
echo Conversion Complete!
echo ========================================================================
echo.
echo Generated T-SQL files (in convert_result\):
echo   * convert_result\hira_doc_tsql_full.sql
echo   * convert_result\hira_evidence_tsql.sql
echo   * convert_result\hira_histories_tsql.sql
echo   * convert_result\hira_peraturan_tsql.sql
echo   * convert_result\hira_minor_tables_tsql.sql
echo.
echo Total: 14 tables, 3,254 rows converted.
echo.
echo Next Steps:
echo   1. Run automated test suite: python test_conversions.py
echo   2. Connect to target SQL Server / Azure SQL database
echo   3. Execute scripts in convert_result\ in dependency order
echo.
pause
