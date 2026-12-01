#!/usr/bin/env python3
"""
MySQL to T-SQL Converter for hira_evidence Table
Converts MySQL CREATE TABLE + INSERT statements with BLOB data to T-SQL syntax
Handles binary (LONGBLOB) columns with hexadecimal encoding
"""

import os
import sys
import tsql_converter_common as tc

# Mapping MySQL types to T-SQL types
MYSQL_TO_TSQL_TYPES = tc.MYSQL_TO_TSQL_TYPES


def convert_mysql_create_table(content, table_name):
	"""Parse MySQL CREATE TABLE and convert to T-SQL IF NOT EXISTS"""
	sql, ident, pk, cols = tc.convert_mysql_create_table(content, table_name)
	return sql, ident


def convert_mysql_to_tsql_value(value):
	"""Convert a MySQL value to T-SQL equivalent"""
	return tc.format_tsql_value(value)


class HiraEvidenceConverter:
	"""Converter class for hira_evidence table (backward compatible wrapper)"""

	def __init__(self, input_file, output_file):
		self.input_file = input_file
		self.output_file = output_file
		self.rows = []

	def convert(self):
		try:
			stats = tc.convert_dump_file(
				input_file=self.input_file,
				output_file=self.output_file,
				table_names=['hira_evidence']
			)
			count = stats.get('hira_evidence', 0)
			self.rows = [None] * count
			return True
		except Exception as e:
			print(f'Error during conversion: {e}', file=sys.stderr)
			return False


def main():
	"""Main entry point"""
	base_dir = os.path.dirname(os.path.abspath(__file__))
	input_file = os.path.join(base_dir, 'raw', 'hira_evidence.sql')
	output_dir = os.path.join(base_dir, 'convert_result')
	os.makedirs(output_dir, exist_ok=True)
	output_file = os.path.join(output_dir, 'hira_evidence_tsql.sql')

	if not os.path.exists(input_file):
		print(f'Error: Input file not found: {input_file}')
		return False

	converter = HiraEvidenceConverter(input_file, output_file)
	success = converter.convert()

	if success:
		print("\n[OK] Conversion completed successfully!")
		return True
	else:
		print("\n[ERROR] Conversion failed!")
		return False


if __name__ == '__main__':
	success = main()
	sys.exit(0 if success else 1)
