"""A03有界文本解析与确定性片段。文档内容始终作为数据。"""
from pathlib import Path
import zipfile
import shutil
import tempfile
from local_tool_bid_store_01 import digest
from local_tool_bid_material_01 import material_path,file_hash
from local_tool_bid_contract_01 import check_task
from local_tool_agent_protocol_01 import ProtocolError

PARSER_VERSION='A03-1.3.2'
MAX_CHARS=160000
CHUNK_CHARS=6000


def parse_file(path,suffix,document_id,revision,file_sha256):
    units=[];gaps=[];warnings=[];total=0
    pdf_layout = None
    def gap(location,reason):gaps.append({'location':location,'reason':reason})
    def add(location,text,kind='paragraph',details=None):
        nonlocal total
        if not text.strip():return
        if total+len(text)>MAX_CHARS:raise ValueError('文字超过160000字符；已保留此前片段，剩余范围未解析')
        total+=len(text);units.append({'location':location,'text':text,'kind':kind,'details':details or {}})
    try:
        if suffix in ('.docx','.xlsx'):
            with zipfile.ZipFile(path) as archive:
                # Images are not inflated by the text parser. Limit XML/text parts
                # separately so image-heavy bid documents remain readable.
                text_parts = [i for i in archive.infolist() if i.filename.endswith(('.xml', '.rels'))]
                if any(i.file_size > 80*1024*1024 for i in text_parts) or sum(
                        i.file_size for i in text_parts) > 160*1024*1024:
                    raise ValueError('Office文本结构解压大小超过安全上限')
                if len(archive.infolist()) > 10000:
                    raise ValueError('Office内部文件数量超过安全上限')
                if any(n.startswith('word/media/') or n.startswith('xl/media/') for n in archive.namelist()):
                    gap('嵌入图片','图片文字未识别，需人工检查或后续OCR')
        if suffix=='.txt':
            raw=Path(path).read_bytes()
            try:text=raw.decode('utf-8-sig');encoding='utf-8-sig'
            except UnicodeDecodeError:text=raw.decode('gb18030');encoding='gb18030'
            if '\x00' in text:raise ValueError('TXT包含NUL，可能为不支持的编码或二进制内容')
            for index,line in enumerate(text.splitlines(),1):add(f'TXT第{index}行',line,details={'encoding':encoding})
        elif suffix=='.pdf':
            from pypdf import PdfReader
            reader=PdfReader(path)
            if reader.is_encrypted:raise ValueError('PDF已加密')
            if len(reader.pages)>400:raise ValueError('PDF超过400页')
            from local_tool_bid_pdf_table_01 import read_pdf_layout
            try:
                pdf_layout, layout_gaps = read_pdf_layout(path, len(reader.pages))
                gaps.extend(layout_gaps)
            except Exception as exc:
                for index in range(1, len(reader.pages) + 1):
                    gaps.append({'location': f'PDF第{index}页', 'page': index,
                                 'reason': '线框结构不可用：' + type(exc).__name__})
            for index,page in enumerate(reader.pages,1):
                location=f'PDF第{index}页'
                try:
                    text=page.extract_text() or ''
                    if not text.strip():gap(location,'未提取文字；可能为空白或扫描页，不能判定无要求')
                    add(location,text,'page')
                    if list(page.images):gap(location+'图片','图片内容未识别；混合页可能存在遗漏')
                except ValueError:raise
                except Exception as exc:gap(location,'页面解析失败：'+type(exc).__name__)
            warnings.append('线框解析不覆盖无线框表格，表头继承和续行关系须核对原版面')
        elif suffix=='.docx':
            from docx import Document
            from docx.table import Table
            from docx.text.paragraph import Paragraph
            doc=Document(path)
            word_ns='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
            def logical_cells(row):
                seen=set(); values=[]; positions=[]
                for column,cell in enumerate(row.cells,1):
                    marker=id(cell._tc)
                    if marker in seen:continue
                    seen.add(marker);values.append(cell.text);positions.append(column)
                return values,positions
            for index,element in enumerate(doc.element.body,1):
                if element.tag.endswith('}p'):add(f'Word正文块{index}',Paragraph(element,doc).text)
                elif element.tag.endswith('}tbl'):
                    table=Table(element,doc)
                    header,_=logical_cells(table.rows[0]) if table.rows else ([],[])
                    for row_index,row in enumerate(table.rows,1):
                        cells,positions=logical_cells(row)
                        add(f'Word表格块{index}第{row_index}行',' | '.join(cells),'table_row',
                            {'table_id':f'table-{index}','header_text':' | '.join(header),
                             'logical_column_positions':positions,'header_inferred':True})
                    if any(c.tables for row in table.rows for c in row.cells):gap(f'Word表格块{index}','嵌套表格未独立解析')
                elif element.tag.endswith('}sdt'):
                    for entry,p in enumerate(element.iter(word_ns+'p'),1):
                        text=''.join(node.text or '' for node in p.iter(word_ns+'t'))
                        properties=p.find(word_ns+'pPr')
                        style=properties.find(word_ns+'pStyle') if properties is not None else None
                        style_id=style.get(word_ns+'val','') if style is not None else ''
                        level=int(style_id[3:]) if style_id.startswith('TOC') and style_id[3:].isdigit() else None
                        add(f'Word目录块{index}第{entry}项',text,'toc_entry',
                            {'toc_id':f'toc-{index}','level':level,'style':style_id})
                elif not element.tag.endswith('}sectPr'):gap(f'Word块{index}','未支持的正文XML结构')
            gap('Word非正文区域','页眉页脚、批注、文本框、脚注、修订及版式未完整解析')
        elif suffix=='.xlsx':
            from openpyxl import load_workbook
            formulas=load_workbook(path,read_only=True,data_only=False)
            cached=None
            try:
                cached=load_workbook(path,read_only=True,data_only=True)
                for sheet in formulas:
                    if sheet.max_row>20000 or sheet.max_column>256:raise ValueError('Excel范围超过20000行或256列')
                    for index,(row,values) in enumerate(zip(sheet.iter_rows(),cached[sheet.title].iter_rows()),1):
                        cells=[];formula_records=[]
                        for cell,value in zip(row,values):
                            if cell.data_type=='f':
                                cache=value.value
                                if cache is not None and not isinstance(cache,(str,int,float,bool)):cache=str(cache)
                                if isinstance(cache,float):
                                    import math
                                    if not math.isfinite(cache):cache=str(cache)
                                formula_records.append({'coordinate':cell.coordinate,'formula':str(cell.value),'cached_value':cache,
                                                        'cache_verified':False})
                                if value.value is None:gap(f'工作表{sheet.title}!{cell.coordinate}','公式缓存缺失，不计算或猜测结果')
                                cells.append(f'{cell.coordinate}:公式={cell.value};缓存={value.value}')
                            else:cells.append('' if cell.value is None else str(cell.value))
                        add(f'工作表{sheet.title}第{index}行',' | '.join(cells).strip(' |'),'sheet_row',
                            {'sheet':sheet.title,'formulas':formula_records,'hidden_sheet':sheet.sheet_state!='visible'})
                warnings.append('Excel不执行公式，缓存可能过期；合并单元格保留原布局值，表头不自动推断')
                gap('Excel非单元格内容','图形、批注、版式和外部链接未完整解析')
            finally:
                formulas.close()
                if cached:cached.close()
        else:raise ValueError('不支持该文件类型')
    except Exception as exc:
        gap('整份文件或中断后的剩余范围',str(exc) if isinstance(exc,ValueError) else '解析失败：'+type(exc).__name__)
    if not units:gap('整份文件','未获得可用文字')
    chunks=[]
    for unit_index,unit in enumerate(units):
        for start in range(0,len(unit['text']),CHUNK_CHARS):
            text=unit['text'][start:start+CHUNK_CHARS]
            body={'document_id':document_id,'revision':revision,'file_sha256':file_sha256,
                  'parser_version':PARSER_VERSION,'unit_index':unit_index,'start':start,'text':text}
            chunks.append({'chunk_id':'CHUNK-'+digest(body),'document_id':document_id,'revision':revision,
                           'location':unit['location'],'kind':unit['kind'],'start':start,'end':start+len(text),
                           'text':text,'text_sha256':digest(text),'details':unit['details']})
    for index,chunk in enumerate(chunks):
        chunk['previous_chunk_id']=chunks[index-1]['chunk_id'] if index else None
        chunk['next_chunk_id']=chunks[index+1]['chunk_id'] if index+1<len(chunks) else None
    coverage={'document_id':document_id,'revision':revision,'parser_version':PARSER_VERSION,'file_sha256':file_sha256,
              'status':'failed' if not chunks else 'partial' if gaps else 'text_extracted',
              'unit_count':len(units),'chunk_count':len(chunks),'characters':total,'unparsed':gaps,'warnings':warnings,
              'semantic_completeness_verified':False,'ocr_used':False}
    result = {'chunks': chunks, 'coverage': coverage}
    if pdf_layout is not None:
        locations = {chunk['location'] for chunk in chunks}
        coverage['pdf_pages'] = [
            {'page': item['page'], 'text_extracted': f"PDF第{item['page']}页" in locations,
             'table_status': item['table_status'], 'table_count': len(item['tables'])}
            for item in pdf_layout.values()]
        result['pdf_layout'] = list(pdf_layout.values())
    return result


def handle_a03(context,request):
    if any(r['kind']=='task' and 'revision' not in r for r in request['input_refs']):
        raise ProtocolError('revision_required','A03须显式引用固定任务版本')
    saved=context.task();report=context.tool('task.read',check_task,context.store,saved)
    issues=list(report['issues']);documents=[]
    if not issues:
        for ref in saved['data']['config']['inputs']:
            material=context.tool('material.read',context.store.load,'material',ref['document_id'],ref['revision'])
            data=material['data'];context.records.append({'kind':'material','id':material['id'],'revision':material['revision'],'sha256':material['sha256']})
            with tempfile.TemporaryDirectory(prefix='a03-input-',dir=context.store.path.parent) as directory:
                source=context.tool('material.read',material_path,context.store,data)
                target=Path(directory)/('source'+data['file']['suffix'])
                context.tool('document.parse',shutil.copyfile,source,target)
                if file_hash(target)!=(data['file']['sha256'],data['file']['bytes']):
                    raise ProtocolError('input_changed','解析前文件哈希变化')
                parsed=context.tool('document.parse',parse_file,target,data['file']['suffix'],material['id'],material['revision'],data['file']['sha256'])
                documents.append(parsed)
                for gap in parsed['coverage']['unparsed']:
                    issues.append({'code':'parse_coverage_gap','document_id':material['id'],**gap})
        current=context.tool('task.read',check_task,context.store,saved)
        issues+=current['issues']
    chunks=[c for d in documents for c in d['chunks']]
    identity='CHUNKSET-'+digest({'snapshot':report['input_snapshot_id'],'parser':PARSER_VERSION,'documents':documents})
    data={'schema_version':1,'chunk_set_id':identity,'task_id':saved['id'],'input_snapshot_id':report['input_snapshot_id'],
          'parser_version':PARSER_VERSION,'documents':documents,'chunk_count':len(chunks),'model_called':False,
          'coverage_complete':not issues,'semantic_completeness_verified':False}
    rid=request['request_id']
    return {'result_type':'document_chunk_set','data':data,'task_id':saved['id'],
            'business_state':'parsed_with_gaps' if issues else 'parsed','issues':issues,
            'status':'blocked' if issues else 'completed',
            'coverage_ref':'agent-coverage:'+rid,
            'refs':{'chunk_set_id':identity,'input_snapshot_id':report['input_snapshot_id'],'config_id':report['config_id']}}
