#!/usr/bin/env python3
"""중앙노동위원회 사이트의 판정·결정요지를 모아 data/cases/월별 파일로 저장한다.

순서: ① 최근 6개월에서 새로 올라온 사건 ② 남은 시간에는 과거 자료를 한 달씩 거슬러 수집.
사이트에 부담을 주지 않도록 요청은 한 번에 하나씩, 간격을 두고 보낸다.
"""
import datetime, gzip, html, http.cookiejar, json, os, pathlib, re, subprocess, sys, time
import urllib.parse, urllib.request

BASE = 'https://nlrc.go.kr/nlrc/mainCase/judgment/search'
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'cases'
CATS = {'BH': ['신청'], 'DR': ['신청'], 'RP': ['신청'], 'SP': ['신청'], 'GJ': ['신청'], 'ET': ['신청', '결정']}
DELAY = float(os.environ.get('DELAY', '1.2'))
BUDGET = float(os.environ.get('BUDGET_MIN', '300')) * 60
MAX_DETAILS = int(os.environ.get('MAX_DETAILS', '0'))
RECENT_MONTHS = int(os.environ.get('RECENT_MONTHS', '0'))  # 0이면 평일 3개월, 일요일 6개월
WINDOW = os.environ.get('WINDOW', '')  # 예: '01:00-03:55' (한국시간). 비우면 BUDGET_MIN 동안 실행
KST = datetime.timezone(datetime.timedelta(hours=9))
OLDEST = os.environ.get('OLDEST', '2014-01')
PUSH = os.environ.get('GIT_PUSH') == '1'
DEADLINE = time.time() + BUDGET
fetched = 0
fails_in_a_row = 0


class Stop(Exception):
    pass


opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
opener.addheaders = [('User-Agent', 'nomu-search-collector/1.0 (+https://github.com/%s)'
                      % os.environ.get('GITHUB_REPOSITORY', ''))]


def request(path, data=None):
    global fails_in_a_row
    body = urllib.parse.urlencode(data).encode() if data else None
    headers = {'Referer': BASE + '/index.do', 'X-Requested-With': 'XMLHttpRequest'} if data else {}
    for wait in (10, 30, 90, None):
        time.sleep(DELAY)
        try:
            req = urllib.request.Request(BASE + path, data=body, headers=headers)
            text = opener.open(req, timeout=30).read().decode('utf-8', 'replace')
            fails_in_a_row = 0
            return text
        except Exception as e:
            print('요청 실패', path, type(e).__name__, flush=True)
            if wait is None:
                fails_in_a_row += 1
                if fails_in_a_row >= 3:
                    raise Stop('사이트가 계속 응답하지 않아 중단합니다')
                raise
            time.sleep(wait)


def clean(fragment):
    return html.unescape(re.sub(r'<[^>]+>', '', fragment)).replace('\xa0', ' ').replace('\r', '').strip()


def parse_list(page):
    if 'searchForm' not in page:
        raise ValueError('목록 화면이 아닙니다')
    total = re.search(r'class="pc_blue">\s*([\d,]+)\s*<', page)
    items = []
    for block in re.findall(r'<dl class="C_Cts">(.*?)</dl>', page, re.S):
        k = {}
        for i in range(1, 9):
            m = re.search(r'data-k%d="([^"]*)"' % i, block)
            k['k%d' % i] = html.unescape(m.group(1)) if m else ''
        comm = re.search(r'<strong class="pc_yellow">(.*?)</strong>', block, re.S)
        spans = [clean(x) for x in re.findall(r'<span>(.*?)</span>', block.split('</dt>')[0], re.S)]
        ems = [clean(x).strip(' |') for x in re.findall(r'<em class="date">(.*?)</em>', block, re.S)]
        if not k['k2'] or len(spans) < 1:
            continue
        items.append({'comm': clean(comm.group(1)) if comm else '', 'caseNo': spans[0],
                      'caseNm': spans[1] if len(spans) > 1 else '',
                      'date': ems[0] if ems else '', 'result': ems[1] if len(ems) > 1 else '', 'k': k})
    return (int(total.group(1).replace(',', '')) if total else 0), items


def parse_detail(page):
    if '사례검색' not in page:
        raise ValueError('상세 화면이 아닙니다')

    def section(name):
        m = re.search(r'<th[^>]*>\s*%s\s*</th>.*?<pre[^>]*>(.*?)</pre>' % name, page, re.S)
        return clean(m.group(1)) if m else ''

    sahang, yoji = section('판정사항'), section('판정요지')
    if not sahang and not yoji:
        yoji = '\n'.join(clean(x) for x in re.findall(r'<pre[^>]*>(.*?)</pre>', page, re.S))
    return sahang, yoji


def key(c):
    k = c['k']
    return '%s|%s|%s' % (k['k1'], k['k2'], k['k3'])


def detail(c):
    k = c['k']
    sub = '05' if k['k3'] in ('NR30', 'NR31', 'NS30', 'NS31') else '06'
    return parse_detail(request('/detail.do', {
        'type': 'brjuPoin', 'subType': sub, 'even_gubn': k['k3'], 'comm_code': k['k1'],
        'even_numb': k['k2'], 'resu_yeno': k['k4'], 'midd_rscd': k['k5'], 'r_merge_yesno': k['k6'],
        'r_rep_merge_yesno': k['k7'], 'r_link_even_numb': k['k8'], 'detail_gubn': ''}))


def month_list(ym):
    y, m = map(int, ym.split('-'))
    first = datetime.date(y, m, 1)
    last = datetime.date(y + m // 12, m % 12 + 1, 1) - datetime.timedelta(days=1)
    found = {}
    for cat, queries in CATS.items():
        for q in queries:
            page, pages = 1, 1
            while page <= pages:
                check_time()
                total, items = parse_list(request('/list.do', {
                    'searchGubn[]': cat, 'currentPage': page, 'pQuery': q, 'key_comm_code': '',
                    'key_end_fdate': first.isoformat(), 'key_end_tdate': last.isoformat()}))
                if page == 1:
                    pages = (total + 9) // 10
                    print('  %s %s %s: %d건' % (ym, cat, q, total), flush=True)
                for it in items:
                    found.setdefault(key(it), it)
                if not items:
                    break
                page += 1
    return found


def window_times(now, spec):
    """now가 속한 날짜의 (시작, 종료) 시각."""
    day = now + datetime.timedelta(days=now.hour >= 20)  # 자정 전에 시작했으면 다음 날 새벽
    return [day.replace(hour=int(t[:2]), minute=int(t[3:]), second=0, microsecond=0) for t in spec.split('-')]


def check_time():
    if time.time() > DEADLINE:
        raise Stop('이번 실행에 정한 시간이 끝났습니다')


def read_month(ym):
    p = OUT / (ym + '.json.gz')
    if not p.exists():
        return {}
    return {key(c): c for c in json.loads(gzip.decompress(p.read_bytes()))['cases']}


def write_month(ym, cases):
    rows = sorted(cases.values(), key=lambda c: (c['date'], c['comm'], c['caseNo']), reverse=True)
    raw = json.dumps({'cases': rows}, ensure_ascii=False, separators=(',', ':')).encode()
    (OUT / (ym + '.json.gz')).write_bytes(gzip.compress(raw, 9, mtime=0))


def read_index():
    p = OUT / 'index.json'
    return json.loads(p.read_text()) if p.exists() else {}


def write_index(index):
    files = sorted((p.name for p in OUT.glob('????-??.json.gz')), reverse=True)
    index['files'] = files
    index['total'] = sum(len(read_month(f[:7])) for f in files)
    index['updated'] = today().isoformat()
    (OUT / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1))


def today():
    return datetime.datetime.now(KST).date()


def previous(ym):
    y, m = map(int, ym.split('-'))
    return '%04d-%02d' % (y - (m == 1), 12 if m == 1 else m - 1)


def publish(message):
    if not PUSH:
        return
    def git(*a, check=True):
        return subprocess.run(['git', '-C', str(ROOT), *a], check=check).returncode
    git('add', 'data/cases')
    if git('diff', '--cached', '--quiet', check=False) == 0:
        return
    git('commit', '-qm', message)
    git('pull', '-q', '--rebase')
    git('push', '-q')


def collect_month(ym, index):
    global fetched
    have = read_month(ym)
    listed = month_list(ym)
    new = [c for k, c in listed.items() if k not in have]
    changed, failed = 0, 0
    for k, c in listed.items():  # 결과 표기가 고쳐진 사건은 반영
        if k in have and c['result'] and have[k]['result'] != c['result']:
            have[k]['result'] = c['result']
            changed += 1
    print('  %s 목록 %d건, 새 사건 %d건' % (ym, len(listed), len(new)), flush=True)
    try:
        for c in new:
            check_time()
            if MAX_DETAILS and fetched >= MAX_DETAILS:
                raise Stop('시험용 건수 제한에 도달했습니다')
            try:
                c['sahang'], c['yoji'] = detail(c)
            except Stop:
                raise
            except Exception as e:
                failed += 1
                print('  본문 실패', c['caseNo'], type(e).__name__, flush=True)
                continue
            have[key(c)] = c
            fetched += 1
            changed += 1
            if fetched % 200 == 0:
                write_month(ym, have)
    finally:
        if changed:
            write_month(ym, have)
            write_index(index)
            publish('판정 자료 %s: %d건' % (ym, len(have)))
    return failed == 0 and bool(listed)


def main():
    global DEADLINE
    if WINDOW:
        now = datetime.datetime.now(KST)
        start, end = window_times(now, WINDOW)
        if now >= end:
            print('정해진 시간(%s)이 지나 이번 실행은 건너뜁니다' % WINDOW, flush=True)
            return
        if now < start:
            time.sleep((start - now).total_seconds())
        DEADLINE = end.timestamp()
    OUT.mkdir(parents=True, exist_ok=True)
    index = read_index()
    try:
        request('/index.do')
    except Exception:
        print('사이트에 연결하지 못했습니다. 다음 예약 실행에서 다시 시도합니다.', flush=True)
        sys.exit(1)
    recent = [today().strftime('%Y-%m')]
    months = RECENT_MONTHS or (6 if today().weekday() == 6 else 3)
    while len(recent) < months:
        recent.append(previous(recent[-1]))
    ok = True
    try:
        for ym in recent:
            collect_month(ym, index)  # 이번 달은 아직 0건일 수 있다
        cursor = index.get('next', previous(recent[-1]))
        while cursor and cursor >= OLDEST:
            if collect_month(cursor, index):
                index.pop('retry', None)
            else:
                index['retry'] = index.get('retry', 0) + 1
                if index['retry'] < 3:
                    ok = False
                    break
                # 세 번 실행해도 다 못 받은 달은 기록해 두고 넘어간다
                index.pop('retry')
                index.setdefault('gaps', []).append(cursor)
            cursor = previous(cursor)
            index['next'] = cursor if cursor >= OLDEST else None
            write_index(index)
            publish('과거 자료 수집 위치 %s' % cursor)
    except Stop as e:
        print('중단:', e, flush=True)
        ok = fails_in_a_row < 3
    except Exception as e:
        print('오류:', type(e).__name__, e, flush=True)
        ok = False
    write_index(index)
    publish('판정 자료 갱신 기록')
    print('이번에 새로 받은 사건 %d건, 전체 %d건' % (fetched, index['total']), flush=True)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
