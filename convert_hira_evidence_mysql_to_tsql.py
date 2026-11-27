#!/usr/bin/env python3
"""
MySQL to T-SQL Converter for hira_evidence Table
Converts MySQL CREATE TABLE + INSERT statements with BLOB data to T-SQL syntax
Handles binary (LONGBLOB) columns with hexadecimal encoding
"""

import re
import sys
import os

# Mapping MySQL types to T-SQL types
MYSQL_TO_TSQL_TYPES = {
	'int': 'INT',
	'bigint': 'BIGINT',
	'smallint': 'SMALLINT',
	'tinyint': 'TINYINT',
	'mediumint': 'INT',
	'float': 'FLOAT',
	'double': 'FLOAT',
	'decimal': 'DECIMAL',
	'numeric': 'NUMERIC',
	'varchar': 'NVARCHAR',
	'char': 'NCHAR',
	'text': 'NVARCHAR(MAX)',
	'mediumtext': 'NVARCHAR(MAX)',
	'longtext': 'NVARCHAR(MAX)',
	'tinytext': 'NVARCHAR(255)',
	'blob': 'VARBINARY(MAX)',
	'mediumblob': 'VARBINARY(MAX)',
	'longblob': 'VARBINARY(MAX)',
	'tinyblob': 'VARBINARY(255)',
	'date': 'DATE',
	'datetime': 'DATETIME2',
	'timestamp': 'DATETIME2',
	'time': 'TIME',
	'year': 'SMALLINT',
	'boolean': 'BIT',
	'bool': 'BIT',
	'json': 'NVARCHAR(MAX)',
	'enum': 'NVARCHAR(255)',
	'set': 'NVARCHAR(255)',
}

def convert_mysql_create_table(content, table_name):
	"""Parse MySQL CREATE TABLE and convert to T-SQL IF NOT EXISTS"""
	pattern = rf'CREATE TABLE IF NOT EXISTS `{table_name}`\s*\((.*?)\)\s*ENGINE=.*?;'
	match = re.search(pattern, content, re.DOTALL)
	if not match:
		pattern = rf'CREATE TABLE `{table_name}`\s*\((.*?)\)\s*ENGINE=.*?;'
		match = re.search(pattern, content, re.DOTALL)
	if not match:
		return None

	body = match.group(1)

	# Split into individual column/constraint definitions
	defs = []
	current = ""
	depth = 0
	in_str = False
	for ch in body:
		if ch == "'" and not in_str:
			in_str = True
		elif ch == "'" and in_str:
			in_str = False
		if not in_str:
			if ch == '(':
				depth += 1
			elif ch == ')':
				depth -= 1
			elif ch == ',' and depth == 0:
				defs.append(current.strip())
				current = ""
				continue
		current += ch
	if current.strip():
		defs.append(current.strip())

	tsql_cols = []
	primary_key_col = None

	for d in defs:
		d = d.strip()
		# PRIMARY KEY constraint
		pk_match = re.match(r'PRIMARY KEY\s*\(`(\w+)`\)', d, re.IGNORECASE)
		if pk_match:
			primary_key_col = pk_match.group(1)
			continue

		# UNIQUE KEY / KEY / INDEX - skip
		if re.match(r'(UNIQUE\s+)?KEY\s+', d, re.IGNORECASE) or re.match(r'INDEX\s+', d, re.IGNORECASE):
			continue

		# Column definition
		col_match = re.match(r'`(\w+)`\s+(\w+)(\(([^)]+)\))?\s*(.*)', d, re.IGNORECASE)
		if not col_match:
			continue

		col_name = col_match.group(1)
		mysql_type = col_match.group(2).lower()
		type_params = col_match.group(4)
		remainder = col_match.group(5) if col_match.group(5) else ''

		# Convert type
		is_identity = 'AUTO_INCREMENT' in remainder.upper()

		if mysql_type == 'tinyint' and type_params == '1':
			tsql_type = 'BIT'
		elif mysql_type in ('varchar', 'char'):
			base = MYSQL_TO_TSQL_TYPES.get(mysql_type, 'NVARCHAR')
			tsql_type = f"{base}({type_params})" if type_params else base
		elif mysql_type in ('decimal', 'numeric'):
			tsql_type = f"{MYSQL_TO_TSQL_TYPES[mysql_type]}({type_params})" if type_params else MYSQL_TO_TSQL_TYPES[mysql_type]
		elif mysql_type in MYSQL_TO_TSQL_TYPES:
			tsql_type = MYSQL_TO_TSQL_TYPES[mysql_type]
		else:
			tsql_type = 'NVARCHAR(MAX)'

		# Nullability
		is_not_null = 'NOT NULL' in remainder.upper()

		# Identity
		identity_clause = " IDENTITY(1,1)" if is_identity else ""

		# Default clause
		default_clause = ""
		def_match = re.search(r"DEFAULT\s+('(?:''|[^'])*'|\S+)", remainder, re.IGNORECASE)
		if def_match and not is_identity:
			def_val = def_match.group(1)
			if def_val.upper() == 'NULL':
				default_clause = ""
			elif 'CURRENT_TIMESTAMP' in def_val.upper():
				default_clause = " DEFAULT GETDATE()"
			elif def_val.startswith("'"):
				clean_val = def_val[1:-1].replace("'", "''")
				default_clause = f" DEFAULT N'{clean_val}'"
			else:
				default_clause = f" DEFAULT {def_val}"

		null_clause = " NOT NULL" if is_not_null else " NULL"
		col_def = f"    [{col_name}] {tsql_type}{identity_clause}{null_clause}{default_clause}"
		tsql_cols.append(col_def)

	if primary_key_col:
		pk_constraint = f"    CONSTRAINT [PK_{table_name}_{primary_key_col}] PRIMARY KEY CLUSTERED ([{primary_key_col}] ASC)"
		tsql_cols.append(pk_constraint)

	lines = []
	lines.append(f"IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[{table_name}]') AND type in (N'U'))")
	lines.append("BEGIN")
	lines.append(f"CREATE TABLE [dbo].[{table_name}] (")
	lines.append(",\n".join(tsql_cols))
	lines.append(");")
	lines.append("END")
	lines.append("GO")

	return "\n".join(lines)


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
		"""Extract row data from ALL INSERT statements in the file"""
		insert_matches = list(re.finditer(
			r"INSERT INTO `hira_evidence`\s*\((.*?)\)\s*VALUES\s*",
			self.content,
			re.IGNORECASE | re.DOTALL
		))

		if not insert_matches:
			print("Could not find INSERT statement")
			return False

		all_rows = []

		for insert_match in insert_matches:
			values_str = self.content[insert_match.end():]

			# Find the real terminating semicolon at depth 0
			end_idx = 0
			depth = 0
			in_str = False
			k = 0
			while k < len(values_str):
				ch = values_str[k]
				if ch == '\\' and k + 1 < len(values_str) and in_str:
					k += 2
					continue
				if ch == "'":
					in_str = not in_str
				if not in_str:
					if ch == '(':
						depth += 1
					elif ch == ')':
						depth -= 1
					elif ch == ';' and depth == 0:
						end_idx = k
						break
				k += 1

			if end_idx == 0 and values_str:
				end_idx = len(values_str)

			values_section = values_str[:end_idx]

			# Parse individual rows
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
							if current_row.strip():
								all_rows.append(current_row.strip())
							current_row = ""
							i += 1
							continue
					elif char == ',' and depth == 0:
						i += 1
						continue

				current_row += char
				i += 1

		self.rows = all_rows
		print(f"Extracted {len(self.rows)} rows across {len(insert_matches)} INSERT statement(s)")
		return True

	def convert_value(self, value):
		"""Convert a single MySQL value to T-SQL equivalent"""
		value = value.strip()

		if value.upper() == 'NULL':
			return 'NULL'

		# Check for MySQL binary introducer (_binary 0x... or _binary '...')
		if value.lower().startswith('_binary'):
			val_without_prefix = value[7:].strip()
			if val_without_prefix.lower().startswith('0x'):
				return val_without_prefix
			value = val_without_prefix

		# Check for binary data (starts with 0x)
		if value.lower().startswith('0x'):
			# Hex-encoded binary data
			# In T-SQL, hex literal 0x... without quotes is typed as varbinary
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
			""
		]

		# Add CREATE TABLE IF NOT EXISTS statement
		create_table_tsql = convert_mysql_create_table(self.content, 'hira_evidence')
		if create_table_tsql:
			output_lines.append("-- Create table if it doesn't exist")
			output_lines.append(create_table_tsql)
			output_lines.append("")

		output_lines.append("SET IDENTITY_INSERT [dbo].[hira_evidence] ON;")
		output_lines.append("GO")
		output_lines.append("")

		# Build column list
		column_list = '[' + '], ['.join(self.columns) + ']'

		# Process rows
		batch_size = 1000
		for batch_start in range(0, len(self.rows), batch_size):
			batch_end = min(batch_start + batch_size, len(self.rows))
			batch_rows = self.rows[batch_start:batch_end]

			output_lines.append(f"INSERT INTO [dbo].[hira_evidence] ({column_list}) VALUES")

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
		output_lines.append("SET IDENTITY_INSERT [dbo].[hira_evidence] OFF;")
		output_lines.append("GO")
		output_lines.append("")
		output_lines.append(f"-- Migration complete. {len(self.rows)} rows converted successfully.")

		# Write output file
		try:
			with open(self.output_file, 'w', encoding='utf-8') as f:
				f.write('\n'.join(output_lines))
			print(f"[OK] Output written to: {self.output_file}")
			print(f"[OK] Total rows converted: {len(self.rows)}")
			return True
		except Exception as e:
			print(f"Error writing output file: {e}")
			return False


def main():
	"""Main entry point"""
	base_dir = os.path.dirname(os.path.abspath(__file__))
	input_file = os.path.join(base_dir, 'raw', 'hira_evidence.sql')
	output_dir = os.path.join(base_dir, 'convert_result')
	os.makedirs(output_dir, exist_ok=True)
	output_file = os.path.join(output_dir, 'hira_evidence_tsql.sql')

	# Verify input file exists
	if not os.path.exists(input_file):
		print(f"Error: Input file not found: {input_file}")
		return False

	# Create converter and execute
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
