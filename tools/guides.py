#!/usr/bin/env python3
"""공개 공유한 구글 드라이브 폴더의 자료에서 글자를 뽑아 data/guides/에 저장한다.

폴더 주소는 tools/guides_folder.txt 에 적는다. API 키는 쓰지 않는다.
주의: 여기 담긴 내용은 공개 저장소와 공개 사이트에 그대로 올라간다.
"""
import datetime, gzip, html, io, json, os, pathlib, re, struct, subprocess, sys, time
import urllib.request, zipfile, zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'guides'
CONF = ROOT / 'tools' / 'guides_folder.txt'
KST = datetime.timezone(datetime.timedelta(hours=9))
CHUNK, MAX_BYTES = 1500, 200 * 1024 * 1024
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


def pages_of(name, data):
    """[(쪽 번호 또는 '', 본문)]"""
    ext = name.lower().rsplit('.', 1)[-1]
    if data[:4] == b'%PDF':
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(data))
        return [(str(i), p.extract_text() or '') for i, p in enumerate(reader.pages, 1)]
    if data[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' and ext == 'hwp':
        return [('', from_hwp(data))]
    if data[:2] == b'PK' and ext == 'hwpx':
        return [('', from_hwpx(data))]
    if data[:2] == b'PK' and ext != 'xlsx' and ext != 'pptx':
        return [('', from_docx(data))]
    if ext in ('txt', 'md'):
        try:
            return [('', data.decode('utf-8-sig'))]
        except UnicodeDecodeError:
            return [('', data.decode('cp949'))]
    raise ValueError('지원하지 않는 형식입니다 (PDF, HWP, HWPX, DOCX, TXT)')


def split(text):
    text = re.sub(r'[ \t\xa0]+', ' ', text.replace('\x00', '').replace('\uf53a', '한')).strip()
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
    doc = re.sub(r'\.(pdf|hwp|hwpx|docx|txt|md)$', '', f['name'], flags=re.I)
    units = []
    for page, text in pages_of(f['name'] + ('.docx' if f['kind'] == 'gdoc' else ''), data):
        for part in split(text):
            title = next((x for x in part.split('\n') if len(re.sub(r'\W', '', x)) >= 4), part)[:70]
            units.append({'doc': doc, 'date': '', 'page': page, 'title': title, 'text': part, 'url': f['url']})
    if sum(len(u['text']) for u in units) < 30:
        raise ValueError('글자가 없습니다. 스캔한 이미지 파일이면 문자 인식(OCR)을 거쳐 올려 주세요')
    return units


def publish(message):
    if os.environ.get('GIT_PUSH') != '1':
        return
    def git(*a, check=True):
        return subprocess.run(['git', '-C', str(ROOT), *a], check=check).returncode
    git('add', '-A', 'data/guides')
    if git('diff', '--cached', '--quiet', check=False) == 0:
        return
    git('commit', '-qm', message)
    for _ in range(3):
        git('pull', '-q', '--rebase')
        if git('push', '-q', check=False) == 0:
            return
        time.sleep(15)
    raise SystemExit('저장 실패')


def main():
    lines = CONF.read_text().split('\n') if CONF.exists() else []
    fid = next((folder_id(x) for x in lines if x.strip() and not x.startswith('#') and folder_id(x)), None)
    if not fid:
        print('자료 폴더가 아직 연결되지 않았습니다')
        return
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'index.json'
    old = {f['id']: f for f in json.loads(path.read_text())['files']} if path.exists() else {}
    found = listing(fid)
    if not found and old:
        raise SystemExit('폴더가 비어 보입니다. 기존 자료를 지우지 않고 멈춥니다')
    files, changed = [], 0
    for f in found:
        prev = old.get(f['id'])
        if prev and prev['modified'] == f['modified'] and prev['name'] == f['name'] and prev.get('file'):
            files.append(prev)
            continue
        entry = {'id': f['id'], 'name': f['name'], 'modified': f['modified']}
        try:
            units = units_of(f, download(f))
            entry['file'], entry['units'] = f['id'] + '.json.gz', len(units)
            raw = json.dumps({'units': units}, ensure_ascii=False, separators=(',', ':'))
            (OUT / entry['file']).write_bytes(gzip.compress(raw.encode(), 9, mtime=0))
            changed += 1
            print(f['name'], '-', len(units), '조각', flush=True)
        except Exception as e:
            entry['error'] = str(e) if isinstance(e, ValueError) else '읽기 실패 (%s)' % type(e).__name__
            print(f['name'], '-', entry['error'], flush=True)
        files.append(entry)
    keep = {f.get('file') for f in files}
    for p in OUT.glob('*.json.gz'):
        if p.name not in keep:
            p.unlink()
            changed += 1
    now = datetime.datetime.now(KST).strftime('%Y-%m-%d %H:%M')
    if changed or {f['id'] for f in files} != set(old) or not path.exists():
        path.write_text(json.dumps({'updated': now, 'files': files}, ensure_ascii=False, indent=1))
        publish('자료 폴더 반영 %s: 파일 %d개' % (now, len(files)))
    print('파일 %d개, 바뀜 %d' % (len(files), changed))


if __name__ == '__main__':
    main()
