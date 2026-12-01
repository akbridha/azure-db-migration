#!/usr/bin/env python3
"""
MySQL to T-SQL Converter
Converts MySQL CREATE TABLE + INSERT statements to T-SQL syntax
"""

import os
import re
import sys
import tsql_converter_common as tc

# Mapping MySQL types to T-SQL types
MYSQL_TO_TSQL_TYPES = tc.MYSQL_TO_TSQL_TYPES

def convert_mysql_create_table(content, table_name):
	"""Parse MySQL CREATE TABLE and convert to T-SQL IF NOT EXISTS"""
	sql, ident, pk, cols = tc.convert_mysql_create_table(content, table_name)
	return sql, ident

def escape_string_literal(s):
	"""Escape string for T-SQL: double single quotes"""
	if s is None:
		return "NULL"
	return s.replace("'", "''")

def convert_mysql_to_tsql_value(value):
	"""Convert a MySQL value to T-SQL equivalent"""
	return tc.format_tsql_value(value)

def process_mysql_file(input_file, output_file):
	"""Process MySQL file and generate T-SQL output"""
	try:
		stats = tc.convert_dump_file(
			input_file=input_file,
			output_file=output_file,
			table_names=['hira_doc']
		)
		row_count = stats.get('hira_doc', 0)
		print(f"Converted {row_count} rows to T-SQL")
		return True
	except Exception as e:
		print(f"Error during conversion: {e}", file=sys.stderr)
		return False

if __name__ == '__main__':
	base_dir = os.path.dirname(os.path.abspath(__file__))
	input_file = os.path.join(base_dir, 'raw', 'hira_doc.sql')
	output_dir = os.path.join(base_dir, 'convert_result')
	os.makedirs(output_dir, exist_ok=True)
	output_file = os.path.join(output_dir, 'hira_doc_tsql_full.sql')

	if process_mysql_file(input_file, output_file):
		print(f"Output written to: {output_file}")
	else:
		print("Conversion failed")
		sys.exit(1)
