#!/usr/bin/env python3
"""
MySQL to T-SQL Converter for Minor Tables in hira_minor_tables.sql
Converts 10 supporting XMMS database tables:
  1. hira_absensi (7 rows, ENUM column)
  2. hira_doc_arsip (67 rows, archive doc)
  3. hira_kode_kondisi (153 rows, master code)
  4. hira_otp (10 rows, no identity)
  5. hira_otp_arsip (4 rows)
  6. hira_otp_evidence (0 rows, schema only)
  7. hira_review_header_arsip (3 rows, zero-date default conversion)
  8. hira_risk_profiles (11 rows, no identity)
  9. hira_risk_profiles_arsip (4 rows)
 10. hira_sosialisasi (6 rows)
"""

import os
import sys
import argparse
import tsql_converter_common as tc

MINOR_TABLES_ORDER = [
    "hira_absensi",
    "hira_doc_arsip",
    "hira_kode_kondisi",
    "hira_otp",
    "hira_otp_arsip",
    "hira_otp_evidence",
    "hira_review_header_arsip",
    "hira_risk_profiles",
    "hira_risk_profiles_arsip",
    "hira_sosialisasi"
]


def main():
    parser = argparse.ArgumentParser(description="Convert MySQL hira_minor_tables dump to T-SQL.")
    base_dir = os.path.dirname(os.path.abspath(__file__))
    default_input = os.path.join(base_dir, "raw", "hira_minor_tables.sql")
    default_output = os.path.join(base_dir, "convert_result", "hira_minor_tables_tsql.sql")

    parser.add_argument("--input", default=default_input, help=f"Path to input MySQL dump (default: {default_input})")
    parser.add_argument("--output", default=default_output, help=f"Path to output T-SQL script (default: {default_output})")
    parser.add_argument("--tables", default="all", help="Comma-separated list of tables to convert or 'all' (default: all)")
    parser.add_argument("--batch-size", type=int, default=1000, help="Max rows per INSERT statement (default: 1000)")

    args = parser.parse_args()

    if args.tables.lower() == "all":
        selected_tables = MINOR_TABLES_ORDER
    else:
        selected_tables = [t.strip() for t in args.tables.split(",") if t.strip()]

    print(f"Starting conversion for minor tables...")
    print(f"  Input : {args.input}")
    print(f"  Output: {args.output}")
    print(f"  Tables: {', '.join(selected_tables)}")

    try:
        stats = tc.convert_dump_file(
            input_file=args.input,
            output_file=args.output,
            table_names=selected_tables,
            batch_size=args.batch_size
        )

        total_rows = sum(stats.values())
        print("\nConversion Summary:")
        for tbl in selected_tables:
            print(f"  * {tbl:<25} : {stats.get(tbl, 0):>4} rows")
        print(f"Total rows converted: {total_rows}")
        print(f"Output written to: {args.output}")
    except Exception as e:
        print(f"Error during conversion: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
