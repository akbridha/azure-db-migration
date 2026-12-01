#!/usr/bin/env python3
"""
MySQL to T-SQL Converter for hira_peraturan Table
Converts MySQL CREATE TABLE + INSERT statements to T-SQL syntax.
Handles 1,357+ regulation rows across multiple INSERT statements, Indonesian legal texts,
and automatically partitions them into batches of <= 1,000 rows.
"""

import os
import sys
import argparse
import tsql_converter_common as tc


def main():
    parser = argparse.ArgumentParser(description="Convert MySQL hira_peraturan table dump to T-SQL.")
    base_dir = os.path.dirname(os.path.abspath(__file__))
    default_input = os.path.join(base_dir, "raw", "hira_peraturan.sql")
    default_output = os.path.join(base_dir, "convert_result", "hira_peraturan_tsql.sql")

    parser.add_argument("--input", default=default_input, help=f"Path to input MySQL dump (default: {default_input})")
    parser.add_argument("--output", default=default_output, help=f"Path to output T-SQL script (default: {default_output})")
    parser.add_argument("--batch-size", type=int, default=1000, help="Max rows per INSERT statement (default: 1000)")

    args = parser.parse_args()

    print(f"Starting conversion for hira_peraturan...")
    print(f"  Input : {args.input}")
    print(f"  Output: {args.output}")

    try:
        stats = tc.convert_dump_file(
            input_file=args.input,
            output_file=args.output,
            table_names=["hira_peraturan"],
            batch_size=args.batch_size
        )
        row_count = stats.get("hira_peraturan", 0)
        print(f"Success! Converted {row_count} rows for table 'hira_peraturan'.")
        print(f"Output written to: {args.output}")
    except Exception as e:
        print(f"Error during conversion: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
