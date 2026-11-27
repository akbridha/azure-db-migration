#!/usr/bin/env python3
"""
MySQL to T-SQL Converter
Converts MySQL CREATE TABLE + INSERT statements to T-SQL syntax
"""

import os
import re
import sys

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
	identity_col = None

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
		if is_identity:
			identity_col = col_name

		# Handle tinyint(1) as BIT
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
			tsql_type = mysql_type.upper()

		# Nullable / NOT NULL
		not_null = 'NOT NULL' in remainder.upper()
		null_clause = ' NOT NULL' if not_null else ' NULL'

		# IDENTITY
		identity_clause = ' IDENTITY(1,1)' if is_identity else ''

		# DEFAULT value
		default_clause = ''
		def_match = re.search(r"DEFAULT\s+('(?:[^'\\]|\\.)*'|\S+)", remainder, re.IGNORECASE)
		if def_match and not is_identity:
			def_val = def_match.group(1)
			if def_val.upper() == 'CURRENT_TIMESTAMP':
				default_clause = ' DEFAULT GETDATE()'
			elif def_val.upper() == 'NULL':
				default_clause = ' DEFAULT NULL'
			elif def_val.startswith("'") and def_val.endswith("'"):
				inner = def_val[1:-1].replace("'", "''")
				default_clause = f" DEFAULT N'{inner}'"
			else:
				default_clause = f' DEFAULT {def_val}'

		tsql_cols.append(f"\t[{col_name}] {tsql_type}{identity_clause}{null_clause}{default_clause}")

	# Add PRIMARY KEY constraint
	if primary_key_col:
		tsql_cols.append(f"\tCONSTRAINT [PK_{table_name}] PRIMARY KEY CLUSTERED ([{primary_key_col}])")

	cols_str = ',\n'.join(tsql_cols)

	create_sql = (
		f"IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[{table_name}]') AND type = N'U')\n"
		f"BEGIN\n"
		f"\tCREATE TABLE [dbo].[{table_name}] (\n"
		f"{cols_str}\n"
		f"\t);\n"
		f"END;\n"
		f"GO"
	)

	return create_sql, identity_col


def escape_string_literal(s):
	"""Escape string for T-SQL: double single quotes"""
	if s is None:
		return "NULL"
	# Replace single quotes with double single quotes
	s = s.replace("'", "''")
	return s

def convert_mysql_to_tsql_value(value):
	"""Convert a MySQL value to T-SQL equivalent"""
	if value == 'NULL':
		return 'NULL'
	elif value == 'NULL,' or value.endswith(','):
		return value  # Keep as-is for now
	elif value.startswith("'") and value.endswith("'"):
		# It's a string literal
		content = value[1:-1]
		# Unescape MySQL escapes
		content = content.replace("\\'", "'")
		content = content.replace('\\"', '"')
		content = content.replace("\\\\", "\\")
		content = content.replace("\\n", "' + CHAR(10) + N'")
		content = content.replace("\\r", "' + CHAR(13) + N'")
		content = content.replace("\\/", "/")
		# Escape for T-SQL
		content = content.replace("'", "''")
		return f"N'{content}'"
	elif value.isdigit() or (value.startswith('-') and value[1:].isdigit()):
		return value  # It's a number
	elif value.lower() in ('true', 'false'):
		return '1' if value.lower() == 'true' else '0'
	else:
		# Try to treat as string
		return f"N'{escape_string_literal(value)}'"

def convert_mysql_insert_to_tsql(mysql_insert):
	"""
	Convert a MySQL INSERT statement to T-SQL
	"""
	# Replace backticks with square brackets in table and column names
	tsql = mysql_insert.replace('`', '[')
	tsql = tsql.replace(']', ']')  # Already done above, just for clarity

	# Actually do it properly - backtick to bracket pairs
	tsql = re.sub(r'`([^`]+)`', r'[\1]', mysql_insert)

	# Extract column list
	col_match = re.search(r'INSERT INTO \[hira_doc\] \((.*?)\) VALUES', tsql, re.DOTALL)
	if not col_match:
		return None

	columns = col_match.group(1)
	columns = re.sub(r'\[|\]', '', columns)
	columns = [c.strip() for c in columns.split(',')]

	# Build the new column list with brackets
	new_columns = ', '.join(f'[{c}]' for c in columns)

	# Find values section
	values_match = re.search(r'VALUES\s*(.*?);', tsql, re.DOTALL)
	if not values_match:
		return None

	values_section = values_match.group(1)

	# Parse individual rows
	rows = []
	depth = 0
	current_row = ""
	in_string = False
	escape_next = False

	for char in values_section:
		if escape_next:
			current_row += char
			escape_next = False
			continue

		if char == '\\':
			escape_next = True
			current_row += char
			continue

		if char == "'" and not in_string:
			in_string = True
		elif char == "'" and in_string:
			in_string = False

		if not in_string:
			if char == '(':
				depth += 1
				if depth == 1:
					current_row = ""
					continue
			elif char == ')':
				depth -= 1
				if depth == 0:
					if current_row.strip():
						rows.append(current_row.strip())
					current_row = ""
					continue
			elif char == ',' and depth == 0:
				continue

		current_row += char

	return {
		'columns': new_columns,
		'rows': rows,
		'row_count': len(rows)
	}

def process_mysql_file(input_file, output_file):
	"""Process MySQL file and generate T-SQL output"""

	with open(input_file, 'r', encoding='utf-8') as f:
		content = f.read()

	# Find the INSERT statement - match only up to VALUES, then parse the rest manually
	insert_match = re.search(
		r'INSERT INTO `hira_doc`\s*\((.*?)\)\s*VALUES\s*',
		content,
		re.DOTALL
	)

	if not insert_match:
		print("Could not find INSERT statement")
		return False

	# Extract columns
	columns_str = insert_match.group(1)

	# Extract values section by walking from end of match to the statement-ending semicolon
	values_start = insert_match.end()
	values_str = content[values_start:]
	# Find the real end: the semicolon that follows the last closing paren at depth 0
	end_idx = 0
	depth = 0
	in_str = False
	k = 0
	while k < len(values_str):
		ch = values_str[k]
		if ch == '\\' and k + 1 < len(values_str) and in_str:
			k += 2
			continue
		if ch == "'" and (k == 0 or values_str[k-1] != '\\'):
			in_str = not in_str
		if not in_str:
			if ch == '(':
				depth += 1
			elif ch == ')':
				depth -= 1
				if depth == 0:
					end_idx = k
			elif ch == ';' and depth == 0:
				break
		k += 1
	values_str = values_str[:end_idx + 1]

	# Parse columns
	columns = [c.strip().replace('`', '') for c in columns_str.split(',')]
	new_columns = ', '.join(f'[{c}]' for c in columns)

	# Parse rows - this is complex due to nested parentheses and strings
	rows = []
	depth = 0
	current_row = ""
	in_string = False
	i = 0

	while i < len(values_str):
		char = values_str[i]

		# Handle escape sequences
		if char == '\\' and i + 1 < len(values_str):
			if in_string:
				current_row += char + values_str[i + 1]
				i += 2
				continue

		# Track string state
		if char == "'" and (i == 0 or values_str[i-1] != '\\'):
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

	# Generate T-SQL, including an idempotent table definition
	create_result = convert_mysql_create_table(content, 'hira_doc')
	if not create_result:
		print("Could not find CREATE TABLE statement")
		return False
	create_sql, identity_col = create_result

	output_lines = [
		"-- T-SQL Migration: hira_doc table from MySQL",
		"-- Converted from MySQL 8.0.46 to SQL Server",
		f"-- Total rows: {len(rows)}",
		"",
		create_sql,
		"",
		"SET IDENTITY_INSERT [dbo].[hira_doc] ON;",
		""
	]

	# Split rows into batches of 1000 (T-SQL limit)
	batch_size = 1000
	for batch_num in range(0, len(rows), batch_size):
		batch_rows = rows[batch_num:batch_num + batch_size]

		output_lines.append(f"INSERT INTO [dbo].[hira_doc] ({new_columns}) VALUES")

		for idx, row in enumerate(batch_rows):
			# Parse the row values
			values = []
			current_val = ""
			in_str = False
			j = 0

			while j < len(row):
				c = row[j]

				if c == '\\' and j + 1 < len(row) and in_str:
					current_val += c + row[j + 1]
					j += 2
					continue

				if c == "'" and (j == 0 or row[j-1] != '\\'):
					in_str = not in_str

				if c == ',' and not in_str:
					values.append(current_val.strip())
					current_val = ""
				else:
					current_val += c

				j += 1

			if current_val.strip():
				values.append(current_val.strip())

			# Convert each value
			converted_values = []
			for val in values:
				val = val.strip()
				if val == 'NULL':
					converted_values.append('NULL')
				elif val.startswith("'") and val.endswith("'"):
					# String value
					content = val[1:-1]
					# Unescape MySQL
					content = content.replace("\\'", "'")
					content = content.replace('\\"', '"')
					content = content.replace("\\\\", "\\")
					# Handle newlines
					if '\\r\\n' in content:
						content = content.replace('\\r\\n', "' + CHAR(13) + CHAR(10) + N'")
					if '\\r' in content:
						content = content.replace('\\r', "' + CHAR(13) + N'")
					if '\\n' in content:
						content = content.replace('\\n', "' + CHAR(10) + N'")
					content = content.replace('\\/', '/')
					# Escape single quotes for T-SQL
					content = content.replace("'", "''")
					converted_values.append(f"N'{content}'")
				elif val.lower() in ('true', 'false'):
					converted_values.append('1' if val.lower() == 'true' else '0')
				elif val.isdigit() or (val.startswith('-') and val[1:].isdigit()):
					converted_values.append(val)
				else:
					# Treat as string
					val_escaped = val.replace("'", "''")
					converted_values.append(f"N'{val_escaped}'")

			# Build the value line
			value_line = "\t(" + ", ".join(converted_values) + ")"
			if idx < len(batch_rows) - 1:
				value_line += ","
			else:
				value_line += ";"

			output_lines.append(value_line)

		output_lines.append("")

	output_lines.append("SET IDENTITY_INSERT [dbo].[hira_doc] OFF;")
	output_lines.append("")
	output_lines.append(f"-- Migration complete. {len(rows)} rows converted.")

	# Write output
	with open(output_file, 'w', encoding='utf-8') as f:
		f.write('\n'.join(output_lines))

	print(f"Converted {len(rows)} rows to T-SQL")
	return True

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
