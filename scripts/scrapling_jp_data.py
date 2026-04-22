# -*- coding: utf-8 -*-
"""
Parse JP-data.html (SuperCombo Wiki frame data page) using scrapling,
extract tables under #citizen-section-1 for the four categories
(Normals and Target Combos, Drive and Throw, Specials, Supers),
merge General/Details/Meter/Properties tables per category,
and save all rows into a single CSV file.
"""

import csv
import re
import sys
from pathlib import Path
from typing import List, Dict

from scrapling import Selector

# Ensure UTF-8 on Windows console
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

BASE_DIR = Path(__file__).parent.parent
HTML_FILE = BASE_DIR / 'JP-data.html'
OUTPUT_CSV = BASE_DIR / 'data' / 'JP-data.csv'

# Expected order of tables under each category
TABLE_ORDER = ['General', 'Details', 'Meter', 'Properties', 'Notes']
# We only need the first 4 (skip Notes)
KEEP_TABLE_COUNT = 4

# Target categories inside citizen-section-1
TARGET_CATEGORIES = {
    'Normals and Target Combos',
    'Drive and Throw',
    'Specials',
    'Supers',
}

# Final CSV column order based on the tables across all categories.
# We derive exact headers from the HTML, but we need a deterministic order.
# This list matches the user's requested order; exact text will be taken from HTML.
COLUMN_ORDER = [
    'input',
    'Damage',
    'Startup',
    'Active',
    'Recovery',
    'Total',
    'Hit Adv',
    'Block Adv',
    'Guard',
    'Cancel',
    'Hitconfirm',
    'Chip',
    'Dmg Scaling',
    'Punish Adv',
    'PerfParry Adv',
    'DR Cancel onHit',
    'DR Cancel onBlock',
    'After DR onHit',
    'After DR onBlock',
    'Hitstun',
    'Blockstun',
    'Hitstop',
    'DriveDmg Block',
    'DriveDmg Hit[PC]',
    'Drive Gain',
    'SuperGain Hit',
    'SuperGain Block',
    'Invuln',
    'Armor',
    'Airborne',
    'Range',
    'Juggle Start',
    'Juggle Increase',
    'Juggle Limit',
]


def clean_text(text: str) -> str:
    if not text:
        return ''
    # Replace HTML &nbsp; and various whitespace chars with a single space
    text = text.replace('\xa0', ' ')
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def get_cell_text(cell) -> str:
    """Extract all text nodes from a Scrapling element, handling nested tags."""
    try:
        # ::text pseudo-selector returns all text nodes inside the element
        texts = cell.css('::text').getall()
    except Exception:
        # Fallback to direct text attribute
        texts = [getattr(cell, 'text', '') or '']
    return clean_text(''.join(texts))


def parse_table(table) -> Dict[str, List[str]]:
    """
    Parse a single HTML table.
    Returns a dict mapping each header -> list of column values per row.
    Also returns 'rows' count via len of any column list.
    """
    rows = table.css('tr')
    headers: List[str] = []
    data_rows: List[List[str]] = []

    for row in rows:
        ths = row.css('th')
        tds = row.css('td')

        # Header row
        if ths and not tds:
            # Some DataTables duplicate headers in tbody; we just use the first valid header row.
            if not headers:
                headers = [clean_text(get_cell_text(th)) for th in ths]
            continue

        # Data row (must have td cells and not be empty)
        if tds:
            # Skip rows that are effectively header duplicates inside tbody
            if any(th.tag for th in row.css('th')) and len(row.css('th')) == len(tds):
                continue
            row_vals = [clean_text(get_cell_text(td)) for td in tds]
            if any(row_vals):
                data_rows.append(row_vals)

    if not headers:
        return {}

    # Build column-oriented data dict
    result: Dict[str, List[str]] = {}
    for col_idx, header in enumerate(headers):
        result[header] = []
        for row in data_rows:
            val = row[col_idx] if col_idx < len(row) else ''
            result[header].append(val)

    return result


def merge_tables(tables_data: List[Dict[str, List[str]]]) -> List[Dict[str, str]]:
    """
    Merge multiple parsed tables by row index.
    Returns a list of row dicts.
    """
    if not tables_data:
        return []

    # Use the first table's row count as the baseline
    first = tables_data[0]
    row_count = len(next(iter(first.values()))) if first else 0

    merged: List[Dict[str, str]] = [{} for _ in range(row_count)]

    for tbl in tables_data:
        if not tbl:
            continue
        col_lens = [len(v) for v in tbl.values()]
        if not col_lens:
            continue
        rows_in_tbl = max(col_lens)

        for header, values in tbl.items():
            for row_idx in range(min(rows_in_tbl, row_count)):
                merged[row_idx][header] = values[row_idx] if row_idx < len(values) else ''

    return merged


def main():
    print(f'Reading {HTML_FILE}...')
    with open(HTML_FILE, 'r', encoding='utf-8') as f:
        html = f.read()

    page = Selector(html)
    section = page.css('#citizen-section-1')
    if not section:
        print('Error: #citizen-section-1 not found!')
        sys.exit(1)

    section = section[0]
    children = list(section.css(':scope > *'))

    current_category = None
    category_tables: List[Dict[str, List[str]]] = []
    all_rows: List[Dict[str, str]] = []

    for child in children:
        # Detect category heading
        h3s = child.css('h3')
        if h3s:
            # Flush previous category if applicable
            if current_category in TARGET_CATEGORIES and category_tables:
                print(f'Processing category: {current_category}')
                merged_rows = merge_tables(category_tables)
                all_rows.extend(merged_rows)
                print(f'  -> {len(merged_rows)} rows')

            current_category = clean_text(h3s[0].text)
            category_tables = []
            continue

        if current_category not in TARGET_CATEGORIES:
            continue

        tables = child.css('table')
        for table in tables:
            tbl_data = parse_table(table)
            if tbl_data:
                category_tables.append(tbl_data)

    # Flush last category
    if current_category in TARGET_CATEGORIES and category_tables:
        print(f'Processing category: {current_category}')
        merged_rows = merge_tables(category_tables)
        all_rows.extend(merged_rows)
        print(f'  -> {len(merged_rows)} rows')

    if not all_rows:
        print('No data rows found!')
        sys.exit(1)

    # Use COLUMN_ORDER as the definitive header list (ensures Chip is included even if empty for some rows)
    final_headers = list(COLUMN_ORDER)

    print(f'\nWriting {len(all_rows)} rows to {OUTPUT_CSV}...')
    with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=final_headers)
        writer.writeheader()
        for row in all_rows:
            def fmt(val):
                v = val if val is not None else ''
                return v if v != '' else '-'
            writer.writerow({h: fmt(row.get(h, '')) for h in final_headers})

    print('Done!')


if __name__ == '__main__':
    main()
