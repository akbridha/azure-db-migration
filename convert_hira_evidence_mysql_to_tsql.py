#!/usr/bin/env python3
"""
MySQL to T-SQL Converter for hira_evidence Table
Converts MySQL INSERT statements with BLOB data to T-SQL syntax
Handles binary (LONGBLOB) columns with hexadecimal encoding
"""

import re
import sys
import os

class HiraEvidenceConverter:
	"""Converter for hira_evidence table MySQL → T-SQL"""

	def __init__(self, input_file, output_file):
		self.input_file = input_file
		self.output_file = output_file
		self.rows = []
		self.columns = []

	def read_input_file(self):
		"""Read the MySQL dump file"""
		try:
			with open(self.input_file, 'r', encoding='utf-8', errors='ignore') as f:
				self.content = f.read()
			return True
		except Exception as e:
			print(f"Error reading input file: {e}")
			return False

	def extract_columns(self):
		"""Extract column names from INSERT statement"""
		# Pattern: INSERT INTO `table` (`col1`, `col2`, ...) VALUES
		pattern = r"INSERT INTO `hira_evidence`\s*\((.*?)\)\s*VALUES"
		match = re.search(pattern, self.content, re.IGNORECASE)

		if not match:
			print("Could not find INSERT INTO statement")
			return False

		columns_str = match.group(1)
		# Remove backticks and split by comma
		self.columns = [col.strip().replace('`', '') for col in columns_str.split(',')]
		print(f"Found {len(self.columns)} columns: {', '.join(self.columns)}")
		return True

	def extract_rows(self):
		"""Extract row data from VALUES section"""
		# Pattern: VALUES (...), (...), ... ;
		pattern = r"VALUES\s*(.*?);"
		match = re.search(pattern, self.content, re.IGNORECASE | re.DOTALL)

		if not match:
			print("Could not find VALUES section")
			return False

		values_section = match.group(1)

		# Parse rows - extract content between parentheses
		rows = []
		depth = 0
		current_row = ""
		in_string = False
		i = 0

		while i < len(values_section):
			char = values_section[i]

			# Handle escape sequences
			if char == '\\' and i + 1 < len(values_section) and in_string:
				current_row += char + values_section[i + 1]
				i += 2
				continue

			# Track string state
			if char == "'" and (i == 0 or values_section[i-1] != '\\'):
				in_string = not in_string

			# Track parenthesis depth (only when not in string)
			if not in_string:
				if char == '(':
					depth += 1
					if depth == 1:
						current_row = ""
						i += 1
						continue
				elif char == ')':
					depth -= 1
					if depth == 0:
						rows.append(current_row.strip())
						current_row = ""
						i += 1
						continue
				elif char == ',' and depth == 0:
					i += 1
					continue

			current_row += char
			i += 1

		self.rows = rows
		print(f"Extracted {len(rows)} rows")
		return True

	def convert_value(self, value):
		"""Convert a single MySQL value to T-SQL equivalent"""
		value = value.strip()

		if value.upper() == 'NULL':
			return 'NULL'

		# Check for binary data (starts with 0x)
		if value.lower().startswith('0x'):
			# Hex-encoded binary data
			# In T-SQL, use CONVERT(VARBINARY(MAX), '...', 2) or just the hex string
			# For simplicity, preserve as 0x... literal
			return value

		# Check for string literals (single-quoted)
		if value.startswith("'") and value.endswith("'"):
			content = value[1:-1]

			# Unescape MySQL escapes
			content = content.replace("\\'", "'")
			content = content.replace('\\"', '"')
			content = content.replace("\\\\", "\\")
			content = content.replace("\\r", "' + CHAR(13) + N'")
			content = content.replace("\\n", "' + CHAR(10) + N'")

			# Escape single quotes for T-SQL
			content = content.replace("'", "''")

			return f"N'{content}'"

		# Numeric values
		if re.match(r'^-?\d+$', value):
			return value

		# Boolean values
		if value.upper() == 'TRUE':
			return '1'
		if value.upper() == 'FALSE':
			return '0'

		# Default: treat as string
		escaped = value.replace("'", "''")
		return f"N'{escaped}'"

	def parse_row_values(self, row_str):
		"""Parse individual values from a row"""
		values = []
		current_val = ""
		in_string = False
		i = 0

		while i < len(row_str):
			char = row_str[i]

			# Handle escape sequences in strings
			if char == '\\' and i + 1 < len(row_str) and in_string:
				current_val += char + row_str[i + 1]
				i += 2
				continue

			# Track string state
			if char == "'" and (i == 0 or row_str[i-1] != '\\'):
				in_string = not in_string

			# Delimiter is comma outside strings
			if char == ',' and not in_string:
				values.append(current_val.strip())
				current_val = ""
			else:
				current_val += char

			i += 1

		if current_val.strip():
			values.append(current_val.strip())

		return values

	def convert(self):
		"""Execute the full conversion"""
		print("Starting hira_evidence conversion...")

		if not self.read_input_file():
			return False

		if not self.extract_columns():
			return False

		if not self.extract_rows():
			return False

		# Generate T-SQL output
		output_lines = [
			"-- T-SQL Migration: hira_evidence table from MySQL",
			"-- Converted from MySQL 8.0.46 Database Dump",
			"-- Original file: hira_evidence.sql",
			f"-- Total rows: {len(self.rows)}",
			"--",
			"-- Note: This table contains BLOB columns (foto, fotobig) with binary image data",
			"-- Binary data is stored as hexadecimal literals (0x...)",
			"",
			"SET IDENTITY_INSERT [hira_evidence] ON;",
			""
		]

		# Build column list
		column_list = '[' + '], ['.join(self.columns) + ']'

		# Process rows
		batch_size = 1000
		for batch_start in range(0, len(self.rows), batch_size):
			batch_end = min(batch_start + batch_size, len(self.rows))
			batch_rows = self.rows[batch_start:batch_end]

			output_lines.append(f"INSERT INTO [hira_evidence] ({column_list}) VALUES")

			for idx, row_str in enumerate(batch_rows):
				# Parse values from row
				values = self.parse_row_values(row_str)

				# Convert each value
				converted_values = []
				for val in values:
					converted_values.append(self.convert_value(val))

				# Build value line
				value_line = "\t(" + ", ".join(converted_values) + ")"
				if idx < len(batch_rows) - 1:
					value_line += ","
				else:
					value_line += ";"

				output_lines.append(value_line)

			output_lines.append("")

		# Closing statements
		output_lines.append("SET IDENTITY_INSERT [hira_evidence] OFF;")
		output_lines.append("")
		output_lines.append(f"-- Migration complete. {len(self.rows)} rows converted successfully.")

		# Write output file
		try:
			with open(self.output_file, 'w', encoding='utf-8') as f:
				f.write('\n'.join(output_lines))
			print(f"✓ Output written to: {self.output_file}")
			print(f"✓ Total rows converted: {len(self.rows)}")
			return True
		except Exception as e:
			print(f"Error writing output file: {e}")
			return False


def main():
	"""Main entry point"""
	input_file = r'D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms\raw\hira_evidence.sql'
	output_file = r'D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms\hira_evidence_tsql.sql'

	# Verify input file exists
	if not os.path.exists(input_file):
		print(f"Error: Input file not found: {input_file}")
		return False

	# Create converter and execute
	converter = HiraEvidenceConverter(input_file, output_file)
	success = converter.convert()

	if success:
		print("\n✓ Conversion completed successfully!")
		return True
	else:
		print("\n✗ Conversion failed!")
		return False


if __name__ == '__main__':
	success = main()
	sys.exit(0 if success else 1)
