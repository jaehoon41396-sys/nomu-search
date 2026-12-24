"""수집 도구가 함께 쓰는 요청·시간대·저장 함수. robots.txt에서 막은 주소는 받지 않는다."""
import datetime, gzip, html, http.cookiejar, json, os, pathlib, re, subprocess, time
import urllib.error, urllib.parse, urllib.request, urllib.robotparser

ROOT = pathlib.Path(__file__).resolve().parent.parent
KST = datetime.timezone(datetime.timedelta(hours=9))
UA = 'nomu-search-collector/1.0 (+https://github.com/%s)' % os.environ.get('GITHUB_REPOSITORY', '')
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_robots = {}


def _fetch(url, tries):
    for i in range(tries):
        time.sleep(1.0)
        try:
            with opener.open(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30) as r:
                raw = r.read(8_000_000)
                m = re.search(r'(?:charset|encoding)=["\']?([\w-]+)', raw[:3000].decode('ascii', 'ignore'))
                return raw.decode(r.headers.get_content_charset() or (m.group(1) if m else 'utf-8'), 'replace')
        except urllib.error.HTTPError:
            raise
        except Exception as e:
            print('  요청 실패', urllib.parse.urlsplit(url).netloc, type(e).__name__, flush=True)
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))


def allowed(url):
    sp = urllib.parse.urlsplit(url)
    host = sp.scheme + '://' + sp.netloc
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            body = _fetch(host + '/robots.txt', 3)
            rp.parse([] if '<html' in body.lower() else body.splitlines())
        except urllib.error.HTTPError as e:
            if e.code not in (404, 410):
                raise
            rp.parse([])
        _robots[host] = rp
    return _robots[host].can_fetch(UA, url)


def request(url, tries=3):
    if not allowed(url):
        raise PermissionError('robots.txt에서 막은 주소입니다: ' + url)
    return _fetch(url, tries)


def clean(fragment):
    """HTML 조각을 줄 단위 글자로 바꾼다."""
    text = re.sub(r'(?i)<br\s*/?>|</(p|div|li|tr|h\d|dd|dt)>', '\n', fragment)
    text = html.unescape(re.sub(r'<[^>]*>', '', text)).replace('\xa0', ' ')
    text = text.encode('utf-16', 'surrogatepass').decode('utf-16', 'replace')
    lines = (re.sub(r'[ \t\r]+', ' ', x).strip() for x in text.split('\n'))
    return '\n'.join(x for x in lines if x)


def wait_window():
    """WINDOW(예: 01:00-03:55, 한국시간)가 있으면 시작까지 기다리고 끝 시각을 돌려준다. 지났으면 None."""
    spec = os.environ.get('WINDOW', '')
    budget = time.time() + float(os.environ.get('BUDGET_MIN', '60')) * 60
    if not spec:
        return budget
    now = datetime.datetime.now(KST)
    day = now + datetime.timedelta(days=now.hour >= 20)
    start, end = [day.replace(hour=int(t[:2]), minute=int(t[3:]), second=0, microsecond=0) for t in spec.split('-')]
    if now >= end:
        print('정해진 시간이 지나 건너뜁니다')
        return None
    if now < start:
        time.sleep((start - now).total_seconds())
    return min(end.timestamp(), time.time() + float(os.environ.get('BUDGET_MIN', '170')) * 60)


def today():
    return datetime.datetime.now(KST).date().isoformat()


def now_text():
    return datetime.datetime.now(KST).strftime('%Y-%m-%d %H:%M')


def read_gz(path, default):
    return json.loads(gzip.decompress(path.read_bytes())) if path.exists() else default


def write_gz(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode()
    path.write_bytes(gzip.compress(raw, 9, mtime=0))


def publish(paths, message):
    if os.environ.get('GIT_PUSH') != '1':
        return
    def git(*a, check=True):
        return subprocess.run(['git', '-C', str(ROOT), *a], check=check).returncode
    git('add', '-A', *paths)
    if git('diff', '--cached', '--quiet', check=False) == 0:
        return
    git('commit', '-qm', message)
    for i in range(5):
        git('pull', '-q', '--rebase', '--autostash', check=False)
        if git('push', '-q', check=False) == 0:
            return
        time.sleep(10 * (i + 1))
    raise SystemExit('저장 실패')
