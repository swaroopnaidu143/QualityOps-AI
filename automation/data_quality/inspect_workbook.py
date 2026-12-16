"""Read-only workbook accessibility and header check; does not read row values."""

from openpyxl import load_workbook

from automation.data_quality.retail_ingest import DEFAULT_SOURCE, EXPECTED


def main() -> None:
    path = DEFAULT_SOURCE
    if not path.is_file():
        raise SystemExit("The configured Online Retail workbook is not accessible at the documented path.")
    size = path.stat().st_size
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        header = tuple(
            str(value).strip() if value is not None else ""
            for value in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))
        )
        print(
            f"workbook=Online Retail.xlsx; bytes={size}; sheet={sheet.title}; reported_rows={sheet.max_row}; schema_match={header == EXPECTED}"
        )
        if header != EXPECTED:
            raise SystemExit("Workbook headers do not match the expected Online Retail schema.")
    finally:
        workbook.close()


if __name__ == "__main__":
    main()
