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
 'labor': 'https://labor.moel.go.kr/cmmt/iqrs_list.do?gubun=ALL&searchVal=&stData=1937.12.01&edData=2026.12.24&sort=DATE&pageNum=40',
 'labor1': 'https://labor.moel.go.kr/cmmt/iqrs_list.do',
 'moelqna': 'https://www.moel.go.kr/info/publicdata/qnrinfo/qnrInfoList.do',
 'moelnews': 'https://www.moel.go.kr/news/enews/report/enewsList.do',
 'lawhome': 'https://www.law.go.kr/LSW/main.html',
 'rss_kctu': 'https://worknworld.kctu.org/rss/allArticle.xml',
 'rss_plus': 'https://cdn.laborplus.co.kr/rss/gn_rss_allArticle.xml',
 'rss_today': 'https://www.labortoday.co.kr/rss/allArticle.xml',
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
