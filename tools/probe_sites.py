import urllib.request, urllib.robotparser, urllib.parse, re, pathlib, time, gzip, http.cookiejar, socket
out = pathlib.Path('out'); out.mkdir(exist_ok=True)
log = open(out / 'sites.txt', 'w')
UA = 'nomu-search-collector/1.0 (+https://github.com/jaehoon41396-sys/nomu-search)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

def get(url, tries=4):
    for i in range(tries):
        try:
            with op.open(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=40) as r:
                raw = r.read(3000000)
                m = re.search(r'(?:charset|encoding)=["\']?([\w-]+)', raw[:3000].decode('ascii', 'ignore'))
                return r.status, r.geturl(), raw.decode(r.headers.get_content_charset() or (m.group(1) if m else 'utf-8'), 'replace')
        except urllib.error.HTTPError:
            raise
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(15)

URLS = {
 'js_commSc': 'https://www.law.go.kr/LSW/assets/js/common/commSc.js',
 'js_common': 'https://www.law.go.kr/LSW/assets/js/common/common.js',
 'js_common0': 'https://www.law.go.kr/LSW/assets/js/common.js',
 'f_ofi1': 'https://www.law.go.kr/LSW/cgmExpcSc.do?menuId=7&subMenuId=729&tabMenuId=733&outmax=50&pg=1&ofiCls1=350101',
 'f_inq': 'https://www.law.go.kr/LSW/cgmExpcSc.do?menuId=7&subMenuId=729&tabMenuId=733&outmax=50&pg=1&inqOrg=350101',
 'f_listR': 'https://www.law.go.kr/LSW/cgmExpcScListR.do?menuId=7&subMenuId=729&tabMenuId=733&outmax=50&pg=1&ofiCls1=350101',
}
for key, url in URLS.items():
    sp = urllib.parse.urlsplit(url)
    host = '%s://%s' % (sp.scheme, sp.netloc)
    print('=====', key, url, file=log)
    rp = urllib.robotparser.RobotFileParser()
    try:
        body = get(host + '/robots.txt')[2]
        print('[robots]', body[:700].replace('\r', ''), file=log)
        rp.parse(body.splitlines() if '<html' not in body.lower() else [])
    except urllib.error.HTTPError as e:
        print('[robots http]', e.code, file=log)
        rp.parse([])
    except Exception as e:
        print('[robots error]', type(e).__name__, e, file=log)
        log.flush(); continue
    if not rp.can_fetch(UA, url):
        print('robots 금지: 건너뜀', file=log); continue
    try:
        st, final, body = get(url)
        print('status', st, final, 'len', len(body), file=log)
        (out / (key + '.html.gz')).write_bytes(gzip.compress(body.encode()))
    except Exception as e:
        print('page error', type(e).__name__, e, file=log)
    log.flush()
