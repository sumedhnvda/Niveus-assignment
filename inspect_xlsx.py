import openpyxl
wb = openpyxl.load_workbook('Clinical_name_standardization.xlsx', read_only=True)
ws = wb.active
rows = list(ws.iter_rows(min_row=1, max_row=5, values_only=True))
for r in rows:
    print(r)
