import sys, pathlib, subprocess, tempfile, json, urllib.request, os
sys.dont_write_bytecode = True
sys.path.insert(0, 'tools')
import guides
out = pathlib.Path('out'); out.mkdir(exist_ok=True)
log = open(out / 'sites.txt', 'w')
subprocess.run('sudo apt-get update -qq && sudo apt-get install -y -qq poppler-utils poppler-data tesseract-ocr tesseract-ocr-kor >/dev/null', shell=True, check=True)
data = guides.download({'id': '1eKe6tWqBsgqiSQjNkaImlh5FbOuK0ATJ', 'name': 'a.pdf', 'kind': 'file'})
urllib.request.urlretrieve('https://github.com/tesseract-ocr/tessdata_best/raw/main/kor.traineddata', '/tmp/best/kor.traineddata') if os.makedirs('/tmp/best', exist_ok=True) is None else None
f = pathlib.Path('/tmp/a.pdf'); f.write_bytes(data)
for dpi in (220, 300):
    subprocess.run(['pdftoppm', '-r', str(dpi), '-gray', '-png', '-f', '55', '-l', '56', str(f), '/tmp/d%d' % dpi], check=True)
    for png in sorted(pathlib.Path('/tmp').glob('d%d-*.png' % dpi)):
        for label, args in (('kor+eng', ['-l', 'kor+eng']), ('kor', ['-l', 'kor']), ('best', ['--tessdata-dir', '/tmp/best', '-l', 'kor'])):
            import time; t = time.time()
            r = subprocess.run(['tesseract', str(png), '-', *args], capture_output=True)
            print('=====', dpi, png.name, label, '%.1fs' % (time.time() - t), r.stderr.decode()[:100], file=log)
            print(r.stdout.decode()[:900], file=log)
