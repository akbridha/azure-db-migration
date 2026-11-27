#!/usr/bin/env python3
"""
MySQL to T-SQL Converter
Converts MySQL INSERT statements to T-SQL syntax
"""

import re
import sys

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

	# Find the INSERT statement
	insert_match = re.search(
		r'INSERT INTO `hira_doc`\s*\((.*?)\)\s*VALUES\s*(.*?);',
		content,
		re.DOTALL
	)

	if not insert_match:
		print("Could not find INSERT statement")
		return False

	# Extract columns and values
	columns_str = insert_match.group(1)
	values_str = insert_match.group(2)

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

	# Generate T-SQL
	output_lines = [
		"-- T-SQL Migration: hira_doc table from MySQL",
		"-- Converted from MySQL 8.0.46 to SQL Server",
		f"-- Total rows: {len(rows)}",
		"",
		"SET IDENTITY_INSERT [hira_doc] ON;",
		""
	]

	# Split rows into batches of 1000 (T-SQL limit)
	batch_size = 1000
	for batch_num in range(0, len(rows), batch_size):
		batch_rows = rows[batch_num:batch_num + batch_size]

		output_lines.append(f"INSERT INTO [hira_doc] ({new_columns}) VALUES")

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

	output_lines.append("SET IDENTITY_INSERT [hira_doc] OFF;")
	output_lines.append("")
	output_lines.append(f"-- Migration complete. {len(rows)} rows converted.")

	# Write output
	with open(output_file, 'w', encoding='utf-8') as f:
		f.write('\n'.join(output_lines))

	print(f"Converted {len(rows)} rows to T-SQL")
	return True

if __name__ == '__main__':
	input_file = r'D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms\hira_doc.sql'
	output_file = r'D:\PLH\DATA_ENGINEER\XMMS_DB\lara-xmms\hira_doc_tsql_full.sql'

	if process_mysql_file(input_file, output_file):
		print(f"Output written to: {output_file}")
	else:
		print("Conversion failed")
		sys.exit(1)
