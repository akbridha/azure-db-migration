"""
tsql_converter_common.py
Shared core engine for MySQL to T-SQL (SQL Server) migration.
Provides schema DDL translation, row parsing, data type mapping,
and T-SQL script generation with batching and identity handling.
"""

import os
import re
from typing import List, Tuple, Optional, Dict, Any

# Mapping MySQL data types to SQL Server T-SQL data types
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
    'enum': 'NVARCHAR(50)',
    'set': 'NVARCHAR(255)',
}


def unescape_mysql_string(s: str) -> str:
    """
    Safely unescape MySQL string escape sequences without using regex.
    Handles \\0, \\b, \\t, \\n, \\r, \\', \\", \\\\, and \\Z.
    """
    res = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == '\\' and i + 1 < n:
            nxt = s[i + 1]
            if nxt == 'n':
                res.append('\n')
            elif nxt == 'r':
                res.append('\r')
            elif nxt == 't':
                res.append('\t')
            elif nxt == "'":
                res.append("'")
            elif nxt == '"':
                res.append('"')
            elif nxt == '\\':
                res.append('\\')
            elif nxt == '0':
                res.append('\0')
            elif nxt == 'b':
                res.append('\b')
            elif nxt == 'Z':
                res.append('\x1a')
            else:
                res.append(nxt)
            i += 2
        else:
            res.append(s[i])
            i += 1
    return "".join(res)


def format_tsql_value(v: str) -> str:
    """
    Convert a single raw MySQL token from a VALUES row to valid T-SQL syntax.
    Handles:
    - NULL
    - Binary hex literals (0x... or _binary 0x...)
    - Numbers (integer and decimal)
    - Boolean (TRUE / FALSE)
    - Single-quoted string literals with newlines, quotes, and backslashes
    """
    v = v.strip()
    if v.upper() == 'NULL':
        return 'NULL'

    # MySQL zero-dates are invalid in SQL Server DATETIME/DATETIME2
    if v in ("'0000-00-00 00:00:00'", "'0000-00-00'"):
        return v.replace('0000-00-00', '1970-01-01')

    # Binary hex data: _binary 0x... or 0x...
    if v.lower().startswith('_binary'):
        v = v[7:].strip()
    if v.lower().startswith('0x') and len(v) > 2:
        hex_digits = v[2:]
        if all(c in '0123456789abcdefABCDEF' for c in hex_digits):
            return v

    # Single-quoted string literal
    if v.startswith("'") and v.endswith("'"):
        inner = v[1:-1]
        unescaped = unescape_mysql_string(inner)

        # In SQL Server, single quotes must be doubled: ' -> ''
        escaped = unescaped.replace("'", "''")

        # Handle embedded newlines using CHAR(13) and CHAR(10) concatenation
        if '\r\n' in escaped:
            escaped = escaped.replace('\r\n', "' + CHAR(13) + CHAR(10) + N'")
        if '\r' in escaped:
            escaped = escaped.replace('\r', "' + CHAR(13) + N'")
        if '\n' in escaped:
            escaped = escaped.replace('\n', "' + CHAR(10) + N'")

        res = f"N'{escaped}'"
        while " + N'' +" in res:
            res = res.replace(" + N'' +", " +")
        if res.startswith("N'' + "):
            res = res[6:]
        if res.endswith(" + N''"):
            res = res[:-6]
        return res

    # Numeric integer or float
    if re.match(r'^-?\d+(\.\d+)?$', v):
        return v

    # Boolean
    if v.upper() == 'TRUE':
        return '1'
    if v.upper() == 'FALSE':
        return '0'

    # Fallback: treat as unquoted string
    v_escaped = v.replace("'", "''")
    return f"N'{v_escaped}'"


def split_row_values(row_str: str) -> List[str]:
    """
    Split the inside of a single VALUES row tuple into individual column value tokens.
    Respects string literals with escaped characters.
    """
    values = []
    current = []
    in_str = False
    i = 0
    n = len(row_str)

    while i < n:
        ch = row_str[i]
        if ch == '\\' and in_str and i + 1 < n:
            current.append(ch)
            current.append(row_str[i + 1])
            i += 2
            continue

        if ch == "'":
            in_str = not in_str
            current.append(ch)
            i += 1
            continue

        if ch == ',' and not in_str:
            values.append("".join(current).strip())
            current = []
            i += 1
            continue

        current.append(ch)
        i += 1

    if current:
        values.append("".join(current).strip())

    return values


def extract_rows_from_values_section(values_section: str) -> List[str]:
    """
    Extract row tuples (content inside matching parentheses at depth 0) from a VALUES clause.
    """
    rows = []
    depth = 0
    current_row = []
    in_string = False
    i = 0
    n = len(values_section)

    while i < n:
        char = values_section[i]

        if char == '\\' and in_string and i + 1 < n:
            current_row.append(char)
            current_row.append(values_section[i + 1])
            i += 2
            continue

        if char == "'":
            in_string = not in_string
            current_row.append(char)
            i += 1
            continue

        if not in_string:
            if char == '(':
                depth += 1
                if depth == 1:
                    current_row = []
                    i += 1
                    continue
            elif char == ')':
                depth -= 1
                if depth == 0:
                    row_text = "".join(current_row).strip()
                    if row_text:
                        rows.append(row_text)
                    current_row = []
                    i += 1
                    continue
            elif char == ',' and depth == 0:
                i += 1
                continue

        current_row.append(char)
        i += 1

    return rows


def extract_table_data(content: str, table_name: str) -> Tuple[List[str], List[str]]:
    """
    Extract columns and raw row strings from all INSERT INTO statements for a given table.
    Returns (columns_list, rows_list).
    """
    pattern = rf'INSERT INTO\s+[`"]?{table_name}[`"]?\s*\((.*?)\)\s*VALUES\s*'
    all_rows = []
    extracted_columns = []

    for match in re.finditer(pattern, content, re.IGNORECASE):
        if not extracted_columns:
            cols_raw = match.group(1)
            extracted_columns = [c.strip().replace('`', '').replace('"', '') for c in cols_raw.split(',')]

        start_idx = match.end()
        depth = 0
        in_str = False
        stmt_end = len(content)
        k = start_idx

        while k < len(content):
            ch = content[k]
            if ch == '\\' and in_str and k + 1 < len(content):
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
                    stmt_end = k
                    break
            k += 1

        values_section = content[start_idx:stmt_end]
        rows = extract_rows_from_values_section(values_section)
        all_rows.extend(rows)

    return extracted_columns, all_rows


def convert_mysql_create_table(content: str, table_name: str) -> Tuple[Optional[str], Optional[str], Optional[str], List[str]]:
    """
    Parse MySQL CREATE TABLE and convert to T-SQL IF NOT EXISTS.
    Returns (create_sql, identity_col, primary_key_col, column_names).
    """
    pattern = rf'CREATE TABLE(?:\s+IF NOT EXISTS)?\s+[`"]?{table_name}[`"]?\s*\((.*?)\)\s*ENGINE=.*?;'
    match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
    if not match:
        return None, None, None, []

    body = match.group(1)

    defs = []
    current = []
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
                defs.append("".join(current).strip())
                current = []
                continue
        current.append(ch)
    if current:
        defs.append("".join(current).strip())

    tsql_cols = []
    all_col_names = []
    primary_key_col = None
    identity_col = None

    for d in defs:
        d = d.strip()

        # Check PRIMARY KEY constraint
        pk_match = re.match(r'PRIMARY KEY\s*\([`"]?(\w+)[`"]?\)', d, re.IGNORECASE)
        if pk_match:
            primary_key_col = pk_match.group(1)
            continue

        # Skip indexes / unique keys
        if re.match(r'(UNIQUE\s+)?KEY\s+', d, re.IGNORECASE) or re.match(r'INDEX\s+', d, re.IGNORECASE):
            continue

        # Parse column definition: `col_name` type(params) ...
        col_match = re.match(r'[`"]?(\w+)[`"]?\s+([a-zA-Z]+)(\(([^)]+)\))?\s*(.*)', d, re.IGNORECASE)
        if not col_match:
            continue

        col_name = col_match.group(1)
        mysql_type = col_match.group(2).lower()
        type_params = col_match.group(4)
        remainder = col_match.group(5) if col_match.group(5) else ''

        all_col_names.append(col_name)

        is_identity = 'AUTO_INCREMENT' in remainder.upper()
        if is_identity:
            identity_col = col_name

        # Map type to T-SQL
        if mysql_type == 'tinyint' and type_params == '1':
            tsql_type = 'BIT'
        elif mysql_type in ('varchar', 'char'):
            base = MYSQL_TO_TSQL_TYPES.get(mysql_type, 'NVARCHAR')
            tsql_type = f"{base}({type_params})" if type_params else f"{base}(255)"
        elif mysql_type in ('decimal', 'numeric'):
            tsql_type = f"{MYSQL_TO_TSQL_TYPES[mysql_type]}({type_params})" if type_params else MYSQL_TO_TSQL_TYPES[mysql_type]
        elif mysql_type == 'enum':
            tsql_type = 'NVARCHAR(50)'
        elif mysql_type in MYSQL_TO_TSQL_TYPES:
            tsql_type = MYSQL_TO_TSQL_TYPES[mysql_type]
        else:
            tsql_type = mysql_type.upper()

        not_null = 'NOT NULL' in remainder.upper()
        null_clause = ' NOT NULL' if not_null else ' NULL'
        identity_clause = ' IDENTITY(1,1)' if is_identity else ''

        # Parse DEFAULT clause
        default_clause = ''
        def_match = re.search(r"DEFAULT\s+('(?:[^'\\]|\\.)*'|\S+)", remainder, re.IGNORECASE)
        if def_match and not is_identity:
            def_val = def_match.group(1).rstrip(',')
            if def_val.upper() in ('CURRENT_TIMESTAMP', 'CURRENT_TIMESTAMP()'):
                default_clause = ' DEFAULT GETDATE()'
            elif def_val.upper() == 'NULL':
                default_clause = ' DEFAULT NULL'
            elif def_val in ("'0000-00-00 00:00:00'", "'0000-00-00'"):
                default_clause = " DEFAULT '1970-01-01 00:00:00'"
            elif def_val.startswith("'") and def_val.endswith("'"):
                inner = def_val[1:-1].replace("'", "''")
                default_clause = f" DEFAULT N'{inner}'"
            else:
                default_clause = f' DEFAULT {def_val}'

        tsql_cols.append(f"\t[{col_name}] {tsql_type}{identity_clause}{null_clause}{default_clause}")

    if primary_key_col:
        tsql_cols.append(f"\tCONSTRAINT [PK_{table_name}_{primary_key_col}] PRIMARY KEY CLUSTERED ([{primary_key_col}] ASC)")

    cols_str = ',\n'.join(tsql_cols)
    create_sql = (
        f"IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[{table_name}]') AND type in (N'U'))\n"
        f"BEGIN\n"
        f"\tCREATE TABLE [dbo].[{table_name}] (\n"
        f"{cols_str}\n"
        f"\t);\n"
        f"END;\n"
        f"GO"
    )
    return create_sql, identity_col, primary_key_col, all_col_names


def generate_table_tsql(table_name: str, content: str, batch_size: int = 1000) -> str:
    """
    Generate complete T-SQL script (CREATE TABLE + batched INSERT statements) for a single table.
    """
    create_sql, identity_col, primary_key_col, schema_cols = convert_mysql_create_table(content, table_name)
    if not create_sql:
        raise ValueError(f"Could not find CREATE TABLE statement for table '{table_name}'")

    insert_cols, rows = extract_table_data(content, table_name)
    columns = insert_cols if insert_cols else schema_cols
    col_clause = ", ".join(f"[{c}]" for c in columns)

    lines = [
        f"-- ========================================================================",
        f"-- Table: [dbo].[{table_name}]",
        f"-- Total rows to insert: {len(rows)}",
        f"-- ========================================================================",
        create_sql,
        ""
    ]

    if not rows:
        lines.append(f"-- Table [dbo].[{table_name}] has 0 data rows to insert.")
        lines.append("")
        return "\n".join(lines)

    lines.append(f"PRINT 'Inserting {len(rows)} rows into [dbo].[{table_name}]...';")

    if identity_col:
        lines.append(f"SET IDENTITY_INSERT [dbo].[{table_name}] ON;")
        lines.append("GO")
        lines.append("")

    total_batches = (len(rows) + batch_size - 1) // batch_size

    for batch_idx in range(0, len(rows), batch_size):
        batch_rows = rows[batch_idx:batch_idx + batch_size]
        batch_num = (batch_idx // batch_size) + 1

        if total_batches > 1:
            lines.append(f"-- Batch {batch_num} of {total_batches} ({len(batch_rows)} rows)")

        lines.append(f"INSERT INTO [dbo].[{table_name}] ({col_clause}) VALUES")

        value_lines = []
        for row_str in batch_rows:
            raw_vals = split_row_values(row_str)
            formatted_vals = [format_tsql_value(v) for v in raw_vals]
            value_lines.append("\t(" + ", ".join(formatted_vals) + ")")

        lines.append(",\n".join(value_lines) + ";")
        lines.append("GO")
        lines.append("")

    if identity_col:
        lines.append(f"SET IDENTITY_INSERT [dbo].[{table_name}] OFF;")
        lines.append("GO")
        lines.append("")

    lines.append(f"PRINT 'Completed insert for [dbo].[{table_name}].';")
    lines.append("")
    return "\n".join(lines)


def convert_dump_file(
    input_file: str,
    output_file: str,
    table_names: Optional[List[str]] = None,
    batch_size: int = 1000
) -> Dict[str, Any]:
    """
    Read a MySQL dump file, convert the specified table(s) (or all discovered tables),
    and write the resulting T-SQL script to output_file.
    Returns a dictionary of conversion statistics per table.
    """
    if not os.path.exists(input_file):
        raise FileNotFoundError(f"Input file not found: {input_file}")

    with open(input_file, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    # Discover tables if not explicitly specified
    if not table_names:
        discovered = re.findall(r'CREATE TABLE(?:\s+IF NOT EXISTS)?\s+[`"]?(\w+)[`"]?', content, re.IGNORECASE)
        table_names = list(dict.fromkeys(discovered))

    os.makedirs(os.path.dirname(os.path.abspath(output_file)), exist_ok=True)

    header_lines = [
        "-- ========================================================================",
        "-- T-SQL Migration Script converted from MySQL",
        f"-- Source File: {os.path.basename(input_file)}",
        f"-- Tables converted: {', '.join(table_names)}",
        "-- Target DBMS: Microsoft SQL Server (Azure SQL / SQL Server 2017+)",
        "-- ========================================================================",
        "SET NOCOUNT ON;",
        "GO",
        ""
    ]

    table_sections = []
    stats = {}

    for tbl in table_names:
        table_tsql = generate_table_tsql(tbl, content, batch_size=batch_size)
        table_sections.append(table_tsql)
        _, rows = extract_table_data(content, tbl)
        stats[tbl] = len(rows)

    footer_lines = [
        "-- ========================================================================",
        "-- End of Migration Script",
        "-- ========================================================================"
    ]

    full_output = "\n".join(header_lines) + "\n".join(table_sections) + "\n".join(footer_lines)

    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(full_output)

    return stats


# Backward-compatible function aliases
parse_row_values = split_row_values
extract_all_insert_rows = extract_table_data

