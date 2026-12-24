import subprocess, time, pathlib, sys, io, urllib.request, pypdf
from pdfminer.high_level import extract_text
out = pathlib.Path('out'); out.mkdir(exist_ok=True)
log = open(out / 'report.txt', 'w')
for line in open('tools/probe_ids.txt'):
    fid, name = line.strip().split(' ', 1)
    data = urllib.request.urlopen('https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t' % fid, timeout=200).read()
    pathlib.Path('f.pdf').write_bytes(data)
    r = pypdf.PdfReader('f.pdf'); n = len(r.pages)
    print('=====', name, n, 'pages', len(data), 'bytes', file=log)
    print(subprocess.run(['pdffonts', '-f', '1', '-l', '30', 'f.pdf'], capture_output=True, encoding="utf-8", errors="replace").stdout[:1500], file=log)
    for p in (min(n, 21), min(n, n // 2 + 1)):
        print('--- page', p, '[pypdf]\n' + (r.pages[p - 1].extract_text() or '')[:500], file=log)
        print('--- page', p, '[pdftotext]\n' + subprocess.run(['pdftotext', '-f', str(p), '-l', str(p), 'f.pdf', '-'], capture_output=True, encoding="utf-8", errors="replace").stdout[:500], file=log)
        print('--- page', p, '[pdfminer]\n' + extract_text('f.pdf', page_numbers=[p - 1])[:500], file=log)
    if len(''.join((r.pages[i].extract_text() or '') for i in range(min(n, 30)))) < 200:
        p = min(n, 21)
        t = time.time()
        subprocess.run(['pdftoppm', '-f', str(p), '-l', str(p), '-r', '250', '-gray', '-png', 'f.pdf', 'pg'], check=True)
        png = sorted(pathlib.Path('.').glob('pg*.png'))[0]
        txt = subprocess.run(['tesseract', str(png), '-', '-l', 'kor+eng'], capture_output=True, encoding="utf-8", errors="replace").stdout
        print('--- page', p, '[OCR %.1fs]\n' % (time.time() - t) + txt[:900], file=log)
        for x in pathlib.Path('.').glob('pg*.png'): x.unlink()
    log.flush()
