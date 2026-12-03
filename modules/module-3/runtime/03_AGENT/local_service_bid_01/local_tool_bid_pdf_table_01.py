"""基于 PDF 矢量线框保存表格位置及跨页关系。"""
import re


HEADER_TERMS = {'条款号', '评审因素', '评审标准', '评分因素', '页数要求', '分值',
                '序号', '名称', '项目', '内容', '数量', '单位', '备注', '评分标准',
                '条款名称', '编列内容', '人员', '资格要求', '在岗要求', '设备名称', '最低数量要求'}


def bounds(box):
    return [round(value, 3) for value in box]


def same_columns(first, second):
    return all(abs(first['bbox'][index] - second['bbox'][index]) <= 3 for index in (0, 2))


def extract_tables(page, page_number):
    results = []
    # 保留线段、描边框及细条边线。文字底色等实心块不参与找表。
    ruled = page.filter(lambda obj: obj['object_type'] != 'rect' or obj.get('stroke')
                        or min(obj['width'], obj['height']) <= 2)
    for number, table in enumerate(sorted(ruled.find_tables(), key=lambda item: item.bbox[1]), 1):
        identity = f'P{page_number}-T{number}'
        rows = []
        earlier_cells = []
        for index, (row, texts) in enumerate(zip(table.rows, table.extract()), 1):
            cells = [{'column': column, 'bbox': bounds(box), 'text': value or ''}
                     for column, (box, value) in enumerate(zip(row.cells, texts), 1) if box is not None]
            labels = {re.sub(r'\s+', '', cell['text']) for cell in cells}
            row_id = f'{identity}-R{index}'
            earlier_cells = [(origin, cell) for origin, cell in earlier_cells if cell['bbox'][3] > row.bbox[1] + 1]
            spans = [{'row_id': origin, 'column': cell['column']} for origin, cell in earlier_cells
                     if cell['bbox'][1] < row.bbox[1] - 1]
            rows.append({'row_id': row_id, 'page': page_number, 'bbox': bounds(row.bbox),
                         'cells': cells, 'spanning_cell_refs': spans, 'header_detected': len(labels & HEADER_TERMS) >= 2})
            earlier_cells.extend((row_id, cell) for cell in cells)
        result = {'table_id': identity, 'page': page_number, 'bbox': bounds(table.bbox), 'rows': rows}
        align_detached_header(page, result)
        results.append(result)
    return results


def align_detached_header(page, table):
    head, *body = table['rows']
    cells = head['cells']
    if not head['header_detected'] or len(cells) < 2 or any(not cell['text'].strip() for cell in cells):
        return
    full_rows = [row['cells'] for row in body if len(row['cells']) == len(cells) + 1]
    if len(full_rows) < 2 or any(not all(same_columns(a, b) for a, b in zip(full_rows[0], row))
                                 for row in full_rows[1:]):
        return
    columns = full_rows[0]
    if not all(same_columns(a, b) for a, b in zip(cells, columns)):
        return
    x0, top, x1, _ = table['bbox']
    strip_top = max(page.bbox[1], top - 36)
    split = columns[0]['bbox'][2]
    if strip_top >= top:
        return
    label = page.crop((x0, strip_top, split, top)).extract_text() or ''
    other = page.crop((split, strip_top, x1, top)).extract_text() or ''
    if re.sub(r'\s+', '', label) not in HEADER_TERMS or other.strip():
        return
    evidence = [{'text': label.strip(), 'bbox': bounds((x0, strip_top, split, top))}, *cells]
    table['logical_header'] = {'status': 'inferred_review_required', 'source_row_id': head['row_id'],
                               'cells': [{**cell, 'column': target['column']}
                                         for cell, target in zip(evidence, columns)]}


def link_pages(previous, current, page):
    """链接表头和候选续行，保留各页原始边界，不拼改原文。"""
    if not previous or not current:
        return None
    height = page.height
    lower = [table for table in previous if table['bbox'][3] >= height * .88]
    upper = [table for table in current if table['bbox'][1] <= height * .12]
    candidates = [(a, b) for a in lower for b in upper if same_columns(a, b)]
    if not candidates:
        return None
    if len(candidates) != 1:
        return upper[0]['table_id'], '多张相邻页表格边界对齐，无法唯一确定续接'
    left, right = candidates[0]
    tail, head = left['rows'][-1], right['rows'][0]
    if head['header_detected'] or right.get('logical_header'):
        return None
    recovered = []
    if any(same_columns(a, b) for a in tail['cells'] for b in head['cells']):
        for old in tail['cells']:
            if not old['text'].strip() or any(same_columns(old, cell) for cell in head['cells']):
                continue
            x0, _, x1, _ = old['bbox']
            if any(min(x1, cell['bbox'][2]) - max(x0, cell['bbox'][0]) > 3 for cell in head['cells']):
                continue
            box = (x0, head['bbox'][1], x1, head['bbox'][3])
            value = page.crop(box, strict=False).extract_text() or ''
            if value.strip():
                recovered.append({'column': old['column'], 'bbox': bounds(box), 'text': value,
                                  'geometry_status': 'inferred_from_previous_page'})
    header = next((row for row in reversed(left['rows']) if row['header_detected']), left.get('inherited_header'))
    if header and all(any(same_columns(cell, target) for target in head['cells'])
                      for cell in header['cells'] if cell['text'].strip()):
        right['inherited_header'] = header

    occupied = sorted((cell for cell in head['cells'] + recovered if cell['text'].strip()),
                      key=lambda cell: cell['bbox'][0])
    pairs = [(cell, next((old for old in tail['cells'] if old['text'].strip() and same_columns(old, cell)), None))
             for cell in occupied]
    if not pairs or head['header_detected']:
        return None
    # 续页行通常只续写一个正文列，或仅在其旁边保留很短的行名残片。
    first_text = re.sub(r'\s+', '', occupied[0]['text'])
    narrow_continuation = len(pairs) == 1 or (len(pairs) == 2 and len(first_text) <= 3)
    last_old = pairs[-1][1]
    unfinished = last_old and not last_old['text'].rstrip().endswith(('。', '！', '？', '；', '.', '!', '?', ';'))
    if narrow_continuation and unfinished and all(old is not None for _, old in pairs):
        if recovered:
            head['cells'] = sorted(head['cells'] + recovered, key=lambda cell: cell['bbox'][0])
        head['continuation'] = {
            'status': 'inferred_review_required', 'previous_page': left['page'],
            'previous_row_id': tail['row_id'],
            'column_links': [{'previous_column': old['column'], 'column': cell['column']} for cell, old in pairs],
        }
        return right['table_id'], '检测到跨页续行候选，须核对上一页原行归属'
    if right.get('inherited_header') and len(occupied) >= 3:
        return None
    return right['table_id'], '相邻页表格边界对齐，续接关系须人工核对'


def link_group_columns(previous, current, page_height):
    """新评分行可继承左侧分组列，行号和正文仍独立。"""
    issues = []
    for table in current:
        head = table['rows'][0]
        if (table['bbox'][1] > page_height * .12 or head['header_detected']
                or table.get('logical_header') or head.get('continuation')):
            continue
        cells = sorted(head['cells'], key=lambda cell: cell['bbox'][0])
        populated = [i for i, cell in enumerate(cells) if cell['text'].strip()]
        if len(populated) < 2 or populated[0] < 2:
            continue
        blanks = cells[:populated[0]]
        matches = []
        for prior in previous:
            if not same_columns(prior, table) or prior['bbox'][3] < page_height * .70:
                continue
            tail = prior['rows'][-1]
            if tail['header_detected'] or not all(
                    any(same_columns(cell, old) for old in tail['cells'])
                    for cell in cells[populated[0]:] if cell['text'].strip()):
                continue
            active = {(ref['row_id'], ref['column']) for ref in tail['spanning_cell_refs']}
            origins = []
            for blank in blanks:
                candidates = [(row, cell) for row in prior['rows'] for cell in row['cells']
                              if same_columns(blank, cell) and (row is tail or
                                  (row['row_id'], cell['column']) in active)]
                if len(candidates) != 1:
                    break
                row, cell = candidates[0]
                inherited = next((ref for ref in tail.get('group_continuation_refs', [])
                                  if ref['column'] == cell['column']), None)
                origin = inherited or {'source_page': row['page'], 'source_row_id': row['row_id'],
                                       'source_column': cell['column'], 'text': cell['text']}
                if not origin['text'].strip():
                    break
                origins.append({**origin, 'column': blank['column'],
                                'previous_page': prior['page'], 'previous_table_id': prior['table_id'],
                                'status': 'inferred_review_required'})
            if len(origins) == len(blanks) and re.match(r'^\s*\d+(?:\.\d+)+', origins[0]['text']):
                matches.append(origins)
        if len(matches) == 1:
            for row in table['rows']:
                if row['header_detected'] or any(
                        cell['text'].strip() and cell['bbox'][0] < blanks[-1]['bbox'][2] - 1
                        for cell in row['cells']):
                    break
                refs = [ref for blank, ref in zip(blanks, matches[0])
                        if blank['bbox'][3] > row['bbox'][1] + 1]
                if refs:
                    row['group_continuation_refs'] = refs
            reason = '新评分行的跨页分组候选已定位，须核对原分组'
        else:
            reason = '表首分组列为空，无法唯一确定上一页分组'
        issues.append({'table_id': table['table_id'], 'row_id': head['row_id'], 'reason': reason})
    return issues


def read_pdf_layout(path, page_count):
    import pdfplumber

    pages, gaps = {}, []
    previous = []
    previous_height = None
    with pdfplumber.open(path) as pdf:
        for number in range(1, page_count + 1):
            page = pdf.pages[number - 1]
            location = f'PDF第{number}页'
            try:
                tables = extract_tables(page, number)
                link = link_pages(previous, tables, page) if previous_height == page.height else None
                groups = link_group_columns(previous, tables, page.height) if previous_height == page.height else []
                pages[number] = {'page': number, 'table_status': 'ruled_tables_extracted' if tables else 'no_ruled_table_detected',
                                 'tables': tables}
                if link:
                    table_id, reason = link
                    gaps.append({'location': location, 'page': number, 'previous_page': number - 1,
                                 'table_id': table_id, 'reason': reason})
                gaps.extend({'location': location, 'page': number, 'previous_page': number - 1, **group}
                            for group in groups)
                for table in tables:
                    if table.get('logical_header'):
                        gaps.append({'location': location, 'page': number, 'table_id': table['table_id'],
                                     'reason': '检测到线框外的表头及逻辑列对齐候选，须对照原件核对'})
                if tables:
                    gaps.append({'location': location, 'page': number, 'table_ids': [table['table_id'] for table in tables],
                                 'reason': '线框结构已提取，合并单元格及阅读顺序仍需版面核对'})
                previous, previous_height = tables, page.height
            except Exception as exc:
                pages[number] = {'page': number, 'table_status': 'failed', 'tables': []}
                gaps.append({'location': location, 'page': number, 'reason': '线框解析失败：' + type(exc).__name__})
                previous, previous_height = [], None
            finally:
                page.close()
    return pages, gaps
