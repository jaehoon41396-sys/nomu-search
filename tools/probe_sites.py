import urllib.request, urllib.robotparser, urllib.parse, re, pathlib, time, gzip, http.cookiejar
out = pathlib.Path('out'); out.mkdir(exist_ok=True)
log = open(out / 'sites.txt', 'w')
UA = 'nomu-search-collector/1.0 (+https://github.com/jaehoon41396-sys/nomu-search)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

def get(url):
    with op.open(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=40) as r:
        raw = r.read(3000000)
        cs = r.headers.get_content_charset()
        head = raw[:3000].decode('ascii', 'ignore')
        m = re.search(r'charset=["\']?([\w-]+)', head)
        return r.status, r.geturl(), raw.decode(cs or (m.group(1) if m else 'utf-8'), 'replace')

URLS = {
 'labor': 'https://labor.moel.go.kr/cmmt/iqrs_list.do?gubun=ALL&searchVal=&stData=1937.12.01&edData=2026.12.24&sort=DATE&pageNum=40',
 'moelqna': 'https://www.moel.go.kr/info/publicdata/qnrinfo/qnrInfoList.do',
 'moelnews': 'https://www.moel.go.kr/news/enews/report/enewsList.do',
 'lawexpc': 'https://www.law.go.kr/LSW/cgmExpcSc.do?menuId=13&subMenuId=553',
 'naver': 'https://news.naver.com/breakingnews/section/102/251',
 'kctu': 'https://worknworld.kctu.org/',
 'laborplus': 'https://www.laborplus.co.kr/',
 'labortoday': 'https://www.labortoday.co.kr/',
 'worklaw': 'https://www.worklaw.co.kr/',
}
robots = {}
for key, url in URLS.items():
    host = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url))
    print('=====', key, url, file=log)
    if host not in robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            st, _, body = get(host + '/robots.txt')
            rp.parse(body.splitlines())
            print('[robots]\n' + body[:1200], file=log)
            robots[host] = rp
        except Exception as e:
            code = getattr(e, 'code', None)
            print('[robots error]', type(e).__name__, e, file=log)
            if code in (404, 410):
                rp.parse([]); robots[host] = rp
            else:
                robots[host] = None
    rp = robots[host]
    if rp is None:
        print('robots 확인 실패: 건너뜀', file=log); continue
    if not rp.can_fetch(UA, url):
        print('robots 금지: 건너뜀', file=log); continue
    for i in range(3):
        try:
            st, final, body = get(url)
            body = re.sub(r'<(script|style)\b.*?</\1>', lambda m: m.group(0) if 'fn' in m.group(0)[:4000] and key in ('labor','moelqna','lawexpc') else '', body, flags=re.S)
            print('status', st, final, 'len', len(body), file=log)
            (out / (key + '.html.gz')).write_bytes(gzip.compress(body.encode()))
            break
        except Exception as e:
            print('page error', type(e).__name__, e, file=log)
            time.sleep(10)
    log.flush()
