#!/usr/bin/env python3
"""공개 공유한 구글 드라이브 폴더의 자료에서 글자를 뽑아 data/ 아래에 저장한다.

폴더마다 사이트의 탭이 하나씩 대응한다(COLLECTIONS). 폴더 주소는 tools/*_folder.txt 에 적는다. API 키는 쓰지 않는다.
주의: 여기 담긴 내용은 공개 저장소와 공개 사이트에 그대로 올라간다.
"""
import concurrent.futures, datetime, gzip, hashlib, html, io, json, os, pathlib, re, shutil, struct
import subprocess, sys, tempfile, time
import urllib.request, zipfile, zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
# (폴더 주소 파일, data 아래 저장 폴더)
COLLECTIONS = [('guides_folder.txt', 'guides'), ('safety_folder.txt', 'safety')]
OUT = CONF = None  # main()에서 폴더마다 바꿔 쓴다
KST = datetime.timezone(datetime.timedelta(hours=9))
CHUNK, MAX_BYTES = 1500, 200 * 1024 * 1024
VERSION = 2  # 읽는 방식을 바꾸면 올려서 모두 다시 읽는다
UA = {'User-Agent': 'Mozilla/5.0 (nomu-search collector)'}


def get(url):
    for wait in (5, 20, 60, None):
        time.sleep(1)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                data = r.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError('파일이 200MB를 넘습니다')
                return data, r.headers.get('Content-Type', '')
        except ValueError:
            raise
        except Exception:
            if wait is None:
                raise
            time.sleep(wait)


def folder_id(text):
    m = re.search(r'(?:folders/|[?&]id=)([\w-]{15,})', text) or re.fullmatch(r'\s*([\w-]{15,})\s*', text)
    return m.group(1) if m else None


def listing(fid, path='', depth=0):
    """폴더 안 파일 목록. 하위 폴더는 4단계까지 따라간다."""
    page = get('https://drive.google.com/embeddedfolderview?id=%s#list' % fid)[0].decode('utf-8', 'replace')
    if 'flip-entry' not in page and 'flip-list' not in page and 'folder' not in page.lower():
        raise ValueError('폴더를 읽지 못했습니다. 공유 설정을 확인해 주세요')
    if not depth:  # 빈 폴더와 공유가 막힌 폴더를 로그에서 구별할 수 있게 폴더 이름을 남긴다
        head = re.search(r'<title>(.*?)</title>', page, re.S)
        print('폴더 이름:', html.unescape(head.group(1)).strip() if head else '(없음)', flush=True)
    files = []
    for block in page.split('class="flip-entry"')[1:]:
        link = re.search(r'href="([^"]+)"', block)
        title = re.search(r'class="flip-entry-title">(.*?)</div>', block, re.S)
        when = re.search(r'class="flip-entry-last-modified">\s*<div>(.*?)</div>', block, re.S)
        if not link or not title:
            continue
        url, name = html.unescape(link.group(1)), html.unescape(title.group(1)).strip()
        sub = re.search(r'/folders/([\w-]+)', url)
        if sub:
            if depth < 4:
                files += listing(sub.group(1), path + name + '/', depth + 1)
            continue
        m = re.search(r'/d/([\w-]+)', url) or re.search(r'[?&]id=([\w-]+)', url)
        if m:
            kind = 'gdoc' if '/document/d/' in url else 'file'
            files.append({'id': m.group(1), 'name': path + name, 'kind': kind, 'url': url.split('?')[0],
                          'modified': html.unescape(when.group(1)).strip() if when else ''})
    return files


def download(f):
    if f['kind'] == 'gdoc':
        data, ctype = get('https://docs.google.com/document/d/%s/export?format=docx' % f['id'])
    else:
        data, ctype = get('https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t' % f['id'])
    if 'text/html' in ctype and not f['name'].lower().endswith(('.htm', '.html')):
        raise ValueError('내려받기가 막혔습니다 (공유 설정 확인)')
    return data


def xml_paragraphs(xml, para, text):
    out = []
    for p in re.findall(r'<%s[ >].*?</%s>' % (para, para), xml, re.S):
        line = ''.join(re.findall(r'<%s(?: [^>]*)?>([^<]*)</%s>' % (text, text), p))
        out.append(html.unescape(line))
    return '\n'.join(out)


def from_docx(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return xml_paragraphs(z.read('word/document.xml').decode('utf-8'), 'w:p', 'w:t')


def from_hwpx(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = sorted((n for n in z.namelist() if re.match(r'Contents/section\d+\.xml$', n)),
                       key=lambda n: int(re.findall(r'\d+', n)[0]))
        out = []
        for n in names:
            xml = z.read(n).decode('utf-8')
            for t in re.findall(r'<hp:t(?: [^>]*)?>(.*?)</hp:t>|(</hp:p>)', xml, re.S):
                out.append('\n' if t[1] else html.unescape(re.sub(r'<[^>]+>', ' ', t[0])))
        return ''.join(out)


def from_pptx(data):
    """[(슬라이드 번호, 본문)]"""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        number = lambda n: int(re.findall(r'\d+', n)[-1])
        names = sorted((n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)), key=number)
        return [(str(i), xml_paragraphs(z.read(n).decode('utf-8'), 'a:p', 'a:t')) for i, n in enumerate(names, 1)]


def from_xlsx(data):
    """시트마다 한 행을 한 줄로 잇는다."""
    import openpyxl
    book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out = []
    for sheet in book.worksheets:
        rows = (' | '.join(str(v).strip() for v in row if v is not None and str(v).strip())
                for row in sheet.iter_rows(values_only=True))
        out.append(('', '[%s]\n' % sheet.title + '\n'.join(r for r in rows if r)))
    return out


def hwp_text(raw):
    """HWP 5.0 문단 글자 레코드를 읽는다."""
    units = struct.unpack('<%dH' % (len(raw) // 2), raw[:len(raw) // 2 * 2])
    out, i = [], 0
    while i < len(units):
        c = units[i]
        if c >= 32:
            out.append(c)
            i += 1
        elif c in (10, 13):
            out.append(10)
            i += 1
        elif c in (0, 24, 25, 26, 27, 28, 29, 30, 31):
            out.append(32)
            i += 1
        else:  # 8글자를 차지하는 제어 문자
            if c == 9:
                out.append(9)
            i += 8
    return struct.pack('<%dH' % len(out), *out).decode('utf-16-le', 'ignore')


def from_hwp(data):
    import olefile
    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        header = ole.openstream('FileHeader').read()
        flags = struct.unpack('<I', header[36:40])[0]
        if flags & 0b110:
            raise ValueError('암호 또는 배포용 문서라 읽을 수 없습니다 (PDF로 바꿔 올려 주세요)')
        sections = sorted((e for e in ole.listdir() if e[0] == 'BodyText'), key=lambda e: int(e[1][7:]))
        out = []
        for entry in sections:
            body = ole.openstream(entry).read()
            if flags & 1:
                body = zlib.decompress(body, -15)
            pos = 0
            while pos + 4 <= len(body):
                head = struct.unpack_from('<I', body, pos)[0]
                tag, size = head & 0x3ff, head >> 20
                pos += 4
                if size == 0xfff:
                    size = struct.unpack_from('<I', body, pos)[0]
                    pos += 4
                if tag == 67:
                    out.append(hwp_text(body[pos:pos + size]))
                pos += size
        return ''.join(out)


def pdf_pages(data):
    """쪽별 글자. pdftotext가 글꼴 정보가 빠진 한글 PDF도 바르게 읽는다."""
    if shutil.which('pdftotext'):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp, 'a.pdf')
            f.write_bytes(data)
            out = subprocess.run(['pdftotext', '-enc', 'UTF-8', str(f), '-'], capture_output=True, timeout=900)
            if out.returncode == 0:
                return out.stdout.decode('utf-8', 'replace').split('\f')
    import pypdf
    return [p.extract_text() or '' for p in pypdf.PdfReader(io.BytesIO(data)).pages]


READABLE = re.compile(r'[\s\x00-\x7f가-힣一-鿿ㆍㅇ\u00a0-\u00ff\u2010-\u2bff\u3000-\u303f\u3200-\u33ff\uff00-\uffef]')


def garbled(pages):
    """글꼴 정보가 잘못되어 뜻 없는 글자가 나온 PDF인지 본다."""
    bad = 0
    for t in pages:
        n = len(re.sub(r'\s', '', t))
        bad += n >= 40 and len(READABLE.sub('', t)) / n > 0.15
    return bad > len(pages) * 0.3


def ocr_pages(data):
    """스캔한 PDF를 쪽마다 문자 인식한다."""
    if not (shutil.which('pdftoppm') and shutil.which('tesseract')):
        raise ValueError('스캔한 이미지 파일인데 문자 인식 도구가 없습니다')
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp, 'a.pdf')
        f.write_bytes(data)
        subprocess.run(['pdftoppm', '-r', '220', '-gray', '-png', str(f), tmp + '/p'], check=True, timeout=1800)

        def one(png):
            try:
                # 'kor+eng'는 한글을 영문자로 읽는 일이 잦아 한국어만 쓴다
                r = subprocess.run(['tesseract', str(png), '-', '-l', 'kor'], capture_output=True, timeout=180,
                                   env=dict(os.environ, OMP_THREAD_LIMIT='1'))
                return r.stdout.decode('utf-8', 'replace')
            except subprocess.TimeoutExpired:
                return ''
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            return list(pool.map(one, sorted(pathlib.Path(tmp).glob('p*.png'))))


def pages_of(name, data):
    """([(쪽 번호 또는 '', 본문)], 문자 인식 여부)"""
    if data[:4] == b'%PDF':
        pages, ocr = pdf_pages(data), False
        if sum(len(re.sub(r'\s', '', t)) for t in pages) < max(30, 10 * len(pages)) or garbled(pages):
            pages, ocr = ocr_pages(data), True
        return [(str(i), t) for i, t in enumerate(pages, 1)], ocr
    return plain_pages(name, data), False


def plain_pages(name, data):
    ext = name.lower().rsplit('.', 1)[-1]
    if data[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' and ext == 'hwp':
        return [('', from_hwp(data))]
    if data[:2] == b'PK' and ext == 'hwpx':
        return [('', from_hwpx(data))]
    if data[:2] == b'PK' and ext == 'pptx':
        return from_pptx(data)
    if data[:2] == b'PK' and ext in ('xlsx', 'xlsm'):
        return from_xlsx(data)
    if data[:2] == b'PK':
        return [('', from_docx(data))]
    if ext in ('txt', 'md'):
        try:
            return [('', data.decode('utf-8-sig'))]
        except UnicodeDecodeError:
            return [('', data.decode('cp949'))]
    raise ValueError('지원하지 않는 형식입니다 (PDF, HWP, HWPX, DOCX, PPTX, XLSX, TXT)')


def split(text):
    # 짝 없는 대리 문자와 제어 문자는 저장할 수 없거나 검색을 방해한다
    text = text.encode('utf-16', 'surrogatepass').decode('utf-16', 'replace').replace('\uf53a', '한')
    text = re.sub(r'[\x00-\x08\x0b-\x1f\x7f\ufffd]', ' ', text)
    text = re.sub(r'[ \t\xa0]+', ' ', text).strip()
    chunk, size = [], 0
    for line in text.split('\n'):
        line = line.strip()
        if not line:
            continue
        while len(line) > CHUNK * 2:
            line, rest = line[:CHUNK], line[CHUNK:]
            if chunk:
                yield '\n'.join(chunk)
                chunk, size = [], 0
            yield line
            line = rest
        if size + len(line) > CHUNK and chunk:
            yield '\n'.join(chunk)
            chunk, size = [], 0
        chunk.append(line)
        size += len(line)
    if chunk:
        yield '\n'.join(chunk)


def units_of(f, data):
    doc = re.sub(r'\.(pdf|hwp|hwpx|docx|pptx|xlsx|xlsm|txt|md)$', '', f['name'], flags=re.I)
    units = []
    pages, ocr = pages_of(f['name'] + ('.docx' if f['kind'] == 'gdoc' else ''), data)
    for page, text in pages:
        for part in split(text):
            title = next((x for x in part.split('\n') if len(re.sub(r'\W', '', x)) >= 4), part)[:70]
            units.append({'doc': doc, 'date': '', 'page': page, 'title': title, 'text': part, 'url': f['url'], **({'ocr': True} if ocr else {})})
    if sum(len(u['text']) for u in units) < 30:
        raise ValueError('글자가 없습니다. 스캔한 이미지 파일이면 문자 인식(OCR)을 거쳐 올려 주세요')
    return units


def publish(message):
    if os.environ.get('GIT_PUSH') != '1':
        return
    def git(*a, check=True):
        return subprocess.run(['git', '-C', str(ROOT), *a], check=check).returncode
    git('add', '-A', str(OUT.relative_to(ROOT)))
    if git('diff', '--cached', '--quiet', check=False) == 0:
        return
    git('commit', '-qm', message)
    for _ in range(3):
        git('pull', '-q', '--rebase')
        if git('push', '-q', check=False) == 0:
            return
        time.sleep(15)
    raise SystemExit('저장 실패')


def mark_same(files):
    """본문이 같은 파일은 이름이 가장 짧은 하나만 검색에 쓴다."""
    first = {}
    for f in sorted(files, key=lambda x: (len(x['name']), x['name'], x['id'])):
        f.pop('same', None)
        if f.get('hash'):
            if f['hash'] in first:
                f['same'] = first[f['hash']]
            else:
                first[f['hash']] = f['name']


def reusable(prev, f):
    """지난번 결과를 그대로 써도 되는지. 읽지 못한 파일은 하루 한 번만 다시 시도한다."""
    if not prev or prev.get('v') != VERSION or prev['modified'] != f['modified'] or prev['name'] != f['name']:
        return False
    if prev.get('error'):
        return prev.get('tried') == datetime.datetime.now(KST).date().isoformat()
    return (OUT / prev.get('file', '-')).exists()


def folder_of():
    lines = CONF.read_text().split('\n') if CONF.exists() else []
    return next((folder_id(x) for x in lines if x.strip() and not x.startswith('#') and folder_id(x)), None)


def sync(fid, check):
    """폴더 하나를 반영한다. check면 바뀐 것이 있는지만 돌려준다."""
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'index.json'
    old = {f['id']: f for f in json.loads(path.read_text())['files']} if path.exists() else {}
    found = listing(fid)
    print('%s 폴더: 파일 %d개' % (OUT.name, len(found)), flush=True)
    if check:
        return (not path.exists() or {f['id'] for f in found} != set(old)
                or not all(reusable(old.get(f['id']), f) for f in found))
    if not found and old:
        raise SystemExit('폴더가 비어 보입니다. 기존 자료를 지우지 않고 멈춥니다')
    files, changed, saved = [], 0, time.time()

    def save(rows, message):
        mark_same(rows)
        stamp = datetime.datetime.now(KST).strftime('%Y-%m-%d %H:%M')
        path.write_text(json.dumps({'updated': stamp, 'files': rows}, ensure_ascii=False, indent=1))
        publish('%s %s: 파일 %d개' % (message, stamp, len(rows)))

    for n, f in enumerate(found):
        prev = old.get(f['id'])
        if reusable(prev, f):
            files.append(prev)
            continue
        entry = {'id': f['id'], 'name': f['name'], 'modified': f['modified'], 'v': VERSION}
        try:
            units = units_of(f, download(f))
            raw = json.dumps({'units': units}, ensure_ascii=False, separators=(',', ':')).encode()
            name = f['id'] + '.json.gz'
            (OUT / name).write_bytes(gzip.compress(raw, 9, mtime=0))
            text = re.sub(r'\s', '', ''.join(u['text'] for u in units))
            entry.update(file=name, units=len(units), hash=hashlib.sha1(text.encode()).hexdigest())
            if units[0].get('ocr'):
                entry['ocr'] = True
            print(f['name'], '-', len(units), '조각', '(문자 인식)' if entry.get('ocr') else '', flush=True)
        except Exception as e:
            entry['error'] = str(e) if type(e) is ValueError else '읽기 실패 (%s)' % type(e).__name__
            entry['tried'] = datetime.datetime.now(KST).date().isoformat()
            print(f['name'], '-', entry['error'], flush=True)
        changed += 1
        files.append(entry)
        if time.time() - saved > 600:  # 오래 걸리면 중간에 저장해 둔다
            done = {x['id'] for x in files}
            save(files + [x for x in old.values() if x['id'] not in done], '자료 반영 중')
            saved = time.time()
    keep = {f.get('file') for f in files}
    for p in OUT.glob('*.json.gz'):
        if p.name not in keep:
            p.unlink()
            changed += 1
    if changed or {f['id'] for f in files} != set(old) or not path.exists():
        save(files, '자료 폴더 반영')
    print('파일 %d개, 바뀜 %d' % (len(files), changed))


def main():
    global OUT, CONF
    check, stale, failed = '--check' in sys.argv, False, []
    for conf, name in COLLECTIONS:
        CONF, OUT = ROOT / 'tools' / conf, ROOT / 'data' / name
        fid = folder_of()
        if not fid:
            continue
        try:
            stale |= bool(sync(fid, check))
        except (Exception, SystemExit) as e:  # 한 폴더가 실패해도 다른 폴더는 반영한다
            print(name, '실패:', type(e).__name__, e, flush=True)
            failed.append(name)
    if check:
        print('바뀐 파일 있음' if stale else '바뀐 것 없음')
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
                out.write('changed=%s\n' % str(stale).lower())
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
