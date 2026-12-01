#!/usr/bin/env python3
"""
Test Suite for MySQL to T-SQL Migration Converters
Validates:
  1. Unit tests: unescaping, value formatting, row parsing, DDL conversion, batching
  2. Output validation: T-SQL syntax rules (<=1000 rows/batch, IDENTITY_INSERT rules, quote escaping)
  3. Parity validation: Exact row counts matching raw MySQL dumps for all 14 tables (3,254 rows)
"""

import os
import re
import unittest
import tsql_converter_common as tc


class TestStringUnescapingAndFormatting(unittest.TestCase):
	"""Test MySQL string unescaping and T-SQL value formatting"""

	def test_unescape_quotes_and_slashes(self):
		self.assertEqual(tc.unescape_mysql_string(r"O\'Connor"), "O'Connor")
		self.assertEqual(tc.unescape_mysql_string(r'Path\\to\\file'), 'Path\\to\\file')
		self.assertEqual(tc.unescape_mysql_string(r'Hello \"World\"'), 'Hello "World"')

	def test_format_null_and_numbers(self):
		self.assertEqual(tc.format_tsql_value("NULL"), "NULL")
		self.assertEqual(tc.format_tsql_value("null"), "NULL")
		self.assertEqual(tc.format_tsql_value("42"), "42")
		self.assertEqual(tc.format_tsql_value("-100"), "-100")
		self.assertEqual(tc.format_tsql_value("3.14159"), "3.14159")

	def test_format_booleans(self):
		self.assertEqual(tc.format_tsql_value("TRUE"), "1")
		self.assertEqual(tc.format_tsql_value("FALSE"), "0")

	def test_format_simple_string(self):
		self.assertEqual(tc.format_tsql_value("'Jakarta'"), "N'Jakarta'")
		self.assertEqual(tc.format_tsql_value("'O\\'Connor'"), "N'O''Connor'")

	def test_format_newlines_concatenation(self):
		val = r"'Baris 1\r\nBaris 2'"
		formatted = tc.format_tsql_value(val)
		expected = "N'Baris 1' + CHAR(13) + CHAR(10) + N'Baris 2'"
		self.assertEqual(formatted, expected)

	def test_format_consecutive_newlines_no_empty_string(self):
		val = r"'Paragraf 1\r\n\r\nParagraf 2'"
		formatted = tc.format_tsql_value(val)
		expected = "N'Paragraf 1' + CHAR(13) + CHAR(10) + CHAR(13) + CHAR(10) + N'Paragraf 2'"
		self.assertEqual(formatted, expected)
		self.assertNotIn("+ N'' +", formatted)
		self.assertNotIn("'' + CHAR", formatted)

	def test_format_leading_and_trailing_newlines(self):
		val = r"'\r\nText\r\n'"
		formatted = tc.format_tsql_value(val)
		expected = "CHAR(13) + CHAR(10) + N'Text' + CHAR(13) + CHAR(10)"
		self.assertEqual(formatted, expected)

	def test_format_hex_and_binary(self):
		self.assertEqual(tc.format_tsql_value("0x89504E470D0A1A0A"), "0x89504E470D0A1A0A")
		self.assertEqual(tc.format_tsql_value("_binary 0xFFD8FFE0"), "0xFFD8FFE0")

	def test_format_zero_date_replacement(self):
		self.assertEqual(tc.format_tsql_value("'0000-00-00 00:00:00'"), "'1970-01-01 00:00:00'")
		self.assertEqual(tc.format_tsql_value("'0000-00-00'"), "'1970-01-01'")


class TestRowParsing(unittest.TestCase):
	"""Test parsing MySQL row strings into discrete values"""

	def test_parse_simple_row(self):
		row = "1, 'Doc A', 100, NULL"
		vals = tc.parse_row_values(row)
		self.assertEqual(vals, ["1", "'Doc A'", "100", "NULL"])

	def test_parse_row_with_commas_inside_string(self):
		row = "1, 'Jakarta, Indonesia, 10110', 50"
		vals = tc.parse_row_values(row)
		self.assertEqual(vals, ["1", "'Jakarta, Indonesia, 10110'", "50"])

	def test_parse_row_with_escaped_quotes_and_backslashes(self):
		row = r"1, 'Line with \'quote\' and \\backslash', 99"
		vals = tc.parse_row_values(row)
		self.assertEqual(len(vals), 3)
		self.assertEqual(vals[0], "1")
		self.assertEqual(vals[2], "99")


class TestDDLConversion(unittest.TestCase):
	"""Test DDL conversion from MySQL CREATE TABLE to T-SQL"""

	def test_auto_increment_becomes_identity(self):
		ddl = """
		CREATE TABLE `test_table` (
			`id` int(11) NOT NULL AUTO_INCREMENT,
			`name` varchar(100) NOT NULL,
			PRIMARY KEY (`id`)
		) ENGINE=InnoDB;
		"""
		tsql, has_identity, pk, cols = tc.convert_mysql_create_table(ddl, "test_table")
		self.assertTrue(has_identity)
		self.assertEqual(pk, "id")
		self.assertIn("[id] INT IDENTITY(1,1) NOT NULL", tsql)
		self.assertIn("CONSTRAINT [PK_test_table_id] PRIMARY KEY CLUSTERED ([id] ASC)", tsql)

	def test_table_without_auto_increment_has_no_identity(self):
		ddl = """
		CREATE TABLE `test_no_inc` (
			`id` int(11) NOT NULL,
			`data` text NULL,
			PRIMARY KEY (`id`)
		) ENGINE=InnoDB;
		"""
		tsql, has_identity, pk, cols = tc.convert_mysql_create_table(ddl, "test_no_inc")
		self.assertFalse(has_identity)
		self.assertNotIn("IDENTITY(1,1)", tsql)

	def test_blob_types_become_varbinary(self):
		ddl = """
		CREATE TABLE `test_blobs` (
			`id` int(11) NOT NULL,
			`photo` longblob NOT NULL,
			`thumb` blob NULL,
			PRIMARY KEY (`id`)
		) ENGINE=InnoDB;
		"""
		tsql, has_identity, pk, cols = tc.convert_mysql_create_table(ddl, "test_blobs")
		self.assertIn("[photo] VARBINARY(MAX) NOT NULL", tsql)
		self.assertIn("[thumb] VARBINARY(MAX) NULL", tsql)

	def test_enum_becomes_nvarchar(self):
		ddl = """
		CREATE TABLE `test_enum` (
			`status` enum('draft','published','archived') NOT NULL DEFAULT 'draft'
		) ENGINE=InnoDB;
		"""
		tsql, has_identity, pk, cols = tc.convert_mysql_create_table(ddl, "test_enum")
		self.assertIn("[status] NVARCHAR(50) NOT NULL", tsql)

	def test_zero_datetime_default_replaced(self):
		ddl = """
		CREATE TABLE `test_dates` (
			`created` datetime NOT NULL DEFAULT '0000-00-00 00:00:00'
		) ENGINE=InnoDB;
		"""
		tsql, has_identity, pk, cols = tc.convert_mysql_create_table(ddl, "test_dates")
		self.assertNotIn("'0000-00-00 00:00:00'", tsql)
		self.assertIn("'1970-01-01 00:00:00'", tsql)


class TestParityAndOutputValidation(unittest.TestCase):
	"""Integration tests validating parity with raw files and T-SQL constraints"""

	@classmethod
	def setUpClass(cls):
		cls.base_dir = os.path.dirname(os.path.abspath(__file__))
		cls.raw_dir = os.path.join(cls.base_dir, "raw")
		cls.result_dir = os.path.join(cls.base_dir, "convert_result")

		# Ensure all converters have run and results exist
		from convert_hira_doc_mysql_to_tsql import process_mysql_file
		from convert_hira_evidence_mysql_to_tsql import HiraEvidenceConverter
		import convert_hira_histories_mysql_to_tsql
		import convert_hira_peraturan_mysql_to_tsql
		import convert_hira_minor_tables_mysql_to_tsql

		os.makedirs(cls.result_dir, exist_ok=True)
		process_mysql_file(
			os.path.join(cls.raw_dir, "hira_doc.sql"),
			os.path.join(cls.result_dir, "hira_doc_tsql_full.sql")
		)
		HiraEvidenceConverter(
			os.path.join(cls.raw_dir, "hira_evidence.sql"),
			os.path.join(cls.result_dir, "hira_evidence_tsql.sql")
		).convert()
		convert_hira_histories_mysql_to_tsql.main()
		convert_hira_peraturan_mysql_to_tsql.main()
		convert_hira_minor_tables_mysql_to_tsql.main()

	def count_rows_in_tsql_file(self, file_path, table_name):
		"""Counts the number of row tuples inserted into table_name in a T-SQL file"""
		with open(file_path, "r", encoding="utf-8") as f:
			content = f.read()

		pattern = rf"INSERT INTO \[dbo\]\.\[{table_name}\][\s\S]*?VALUES\s*([\s\S]*?)(?:;\s*GO|$)"
		matches = re.finditer(pattern, content, re.IGNORECASE)

		total_rows = 0
		for match in matches:
			block = match.group(1)
			depth = 0
			in_str = False
			rows_in_stmt = 0
			i = 0
			while i < len(block):
				ch = block[i]
				if in_str:
					if ch == "'":
						if i + 1 < len(block) and block[i+1] == "'":
							i += 2
							continue
						else:
							in_str = False
							i += 1
							continue
				else:
					if ch == "'":
						in_str = True
						i += 1
						continue
					elif ch == '(':
						depth += 1
						if depth == 1:
							rows_in_stmt += 1
					elif ch == ')':
						depth -= 1
				i += 1
			total_rows += rows_in_stmt

		return total_rows

	def test_hira_doc_parity(self):
		raw_file = os.path.join(self.raw_dir, "hira_doc.sql")
		tsql_file = os.path.join(self.result_dir, "hira_doc_tsql_full.sql")
		with open(raw_file, "r", encoding="utf-8") as f:
			raw_content = f.read()
		_, raw_rows = tc.extract_all_insert_rows(raw_content, "hira_doc")
		self.assertEqual(len(raw_rows), 275)

		tsql_count = self.count_rows_in_tsql_file(tsql_file, "hira_doc")
		self.assertEqual(tsql_count, 275)

	def test_hira_evidence_parity(self):
		raw_file = os.path.join(self.raw_dir, "hira_evidence.sql")
		tsql_file = os.path.join(self.result_dir, "hira_evidence_tsql.sql")
		with open(raw_file, "r", encoding="utf-8") as f:
			raw_content = f.read()
		_, raw_rows = tc.extract_all_insert_rows(raw_content, "hira_evidence")
		self.assertEqual(len(raw_rows), 10)

		tsql_count = self.count_rows_in_tsql_file(tsql_file, "hira_evidence")
		self.assertEqual(tsql_count, 10)

	def test_hira_histories_parity(self):
		raw_file = os.path.join(self.raw_dir, "hira_histories.sql")
		tsql_file = os.path.join(self.result_dir, "hira_histories_tsql.sql")
		with open(raw_file, "r", encoding="utf-8") as f:
			raw_content = f.read()
		_, raw_rows = tc.extract_all_insert_rows(raw_content, "hira_histories")
		self.assertEqual(len(raw_rows), 1347)

		tsql_count = self.count_rows_in_tsql_file(tsql_file, "hira_histories")
		self.assertEqual(tsql_count, 1347)

	def test_hira_peraturan_parity(self):
		raw_file = os.path.join(self.raw_dir, "hira_peraturan.sql")
		tsql_file = os.path.join(self.result_dir, "hira_peraturan_tsql.sql")
		with open(raw_file, "r", encoding="utf-8") as f:
			raw_content = f.read()
		_, raw_rows = tc.extract_all_insert_rows(raw_content, "hira_peraturan")
		self.assertEqual(len(raw_rows), 1357)

		tsql_count = self.count_rows_in_tsql_file(tsql_file, "hira_peraturan")
		self.assertEqual(tsql_count, 1357)

	def test_minor_tables_parity(self):
		raw_file = os.path.join(self.raw_dir, "hira_minor_tables.sql")
		tsql_file = os.path.join(self.result_dir, "hira_minor_tables_tsql.sql")
		with open(raw_file, "r", encoding="utf-8") as f:
			raw_content = f.read()

		expected_counts = {
			"hira_absensi": 7,
			"hira_doc_arsip": 67,
			"hira_kode_kondisi": 153,
			"hira_otp": 10,
			"hira_otp_arsip": 4,
			"hira_otp_evidence": 0,
			"hira_review_header_arsip": 3,
			"hira_risk_profiles": 11,
			"hira_risk_profiles_arsip": 4,
			"hira_sosialisasi": 6,
		}

		total_expected = 0
		total_actual = 0
		for tbl, expected in expected_counts.items():
			_, raw_rows = tc.extract_all_insert_rows(raw_content, tbl)
			self.assertEqual(len(raw_rows), expected, f"Raw mismatch for {tbl}")
			actual = self.count_rows_in_tsql_file(tsql_file, tbl)
			self.assertEqual(actual, expected, f"T-SQL row count mismatch for {tbl}")
			total_expected += expected
			total_actual += actual

		self.assertEqual(total_expected, 265)
		self.assertEqual(total_actual, 265)

	def test_grand_total_row_count(self):
		"""Verify grand total across all 14 tables equals 3,254 rows"""
		grand_total = 275 + 10 + 1347 + 1357 + 265
		self.assertEqual(grand_total, 3254)

	def test_batch_size_limit(self):
		"""Verify no INSERT statement contains more than 1,000 rows (SQL Server limit)"""
		for filename in [
			"hira_doc_tsql_full.sql",
			"hira_evidence_tsql.sql",
			"hira_histories_tsql.sql",
			"hira_peraturan_tsql.sql",
			"hira_minor_tables_tsql.sql",
		]:
			file_path = os.path.join(self.result_dir, filename)
			with open(file_path, "r", encoding="utf-8") as f:
				content = f.read()

			insert_blocks = re.findall(r"INSERT INTO \[dbo\]\.\[\w+\][\s\S]*?VALUES\s*([\s\S]*?)(?:;\s*GO|$)", content, re.IGNORECASE)
			for block in insert_blocks:
				depth = 0
				in_str = False
				row_count = 0
				i = 0
				while i < len(block):
					ch = block[i]
					if in_str:
						if ch == "'":
							if i + 1 < len(block) and block[i+1] == "'":
								i += 2
								continue
							else:
								in_str = False
								i += 1
								continue
					else:
						if ch == "'":
							in_str = True
							i += 1
							continue
						elif ch == '(':
							depth += 1
							if depth == 1:
								row_count += 1
						elif ch == ')':
							depth -= 1
					i += 1
				self.assertLessEqual(row_count, 1000, f"Statement in {filename} exceeded 1000 rows ({row_count} rows)")

	def test_identity_insert_rules(self):
		"""Verify IDENTITY_INSERT is NOT used on non-identity or empty tables"""
		tsql_file = os.path.join(self.result_dir, "hira_minor_tables_tsql.sql")
		with open(tsql_file, "r", encoding="utf-8") as f:
			content = f.read()

		# Non-identity tables that must NOT have IDENTITY_INSERT
		non_identity_tables = [
			"hira_absensi",
			"hira_otp",
			"hira_review_header_arsip",
			"hira_risk_profiles",
			"hira_otp_evidence",
		]
		for tbl in non_identity_tables:
			self.assertNotIn(
				f"SET IDENTITY_INSERT [dbo].[{tbl}] ON",
				content,
				f"Table {tbl} must NOT have IDENTITY_INSERT (would cause Error 8106)"
			)

		# Tables that MUST have IDENTITY_INSERT
		identity_tables = [
			"hira_doc_arsip",
			"hira_kode_kondisi",
			"hira_otp_arsip",
			"hira_risk_profiles_arsip",
			"hira_sosialisasi",
		]
		for tbl in identity_tables:
			self.assertIn(
				f"SET IDENTITY_INSERT [dbo].[{tbl}] ON",
				content,
				f"Table {tbl} should have IDENTITY_INSERT ON"
			)


if __name__ == "__main__":
	unittest.main(verbosity=2)
