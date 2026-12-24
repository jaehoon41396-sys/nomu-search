#!/usr/bin/env python3
"""국가법령정보센터(law.go.kr)에서 현행 노동관계법령 본문을 받아 data/laws/에 조문 단위로 저장한다.

바뀐 법령(일련번호·시행일 기준)만 본문을 다시 받는다. 부칙은 담지 않는다.
"""
import datetime, gzip, html, http.cookiejar, json, os, pathlib, re, subprocess, sys, time
import urllib.parse, urllib.request

BASE = 'https://www.law.go.kr'
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'laws'
KST = datetime.timezone(datetime.timedelta(hours=9))

# 법률 이름. 시행령·시행규칙은 있으면 함께 받는다.
FAMILIES = [
    '근로기준법', '최저임금법', '근로자퇴직급여 보장법', '임금채권보장법',
    '남녀고용평등과 일ㆍ가정 양립 지원에 관한 법률', '기간제 및 단시간근로자 보호 등에 관한 법률',
    '파견근로자 보호 등에 관한 법률', '채용절차의 공정화에 관한 법률',
    '고용상 연령차별금지 및 고령자고용촉진에 관한 법률', '외국인근로자의 고용 등에 관한 법률',
    '장애인고용촉진 및 직업재활법', '직업안정법', '근로복지기본법', '가사근로자의 고용개선 등에 관한 법률',
    '건설근로자의 고용개선 등에 관한 법률', '노동조합 및 노동관계조정법', '노동위원회법',
    '근로자참여 및 협력증진에 관한 법률', '공무원의 노동조합 설립 및 운영 등에 관한 법률',
    '교원의 노동조합 설립 및 운영 등에 관한 법률', '산업안전보건법', '중대재해 처벌 등에 관한 법률',
    '산업재해보상보험법', '고용보험법', '고용보험 및 산업재해보상보험의 보험료징수 등에 관한 법률', '공인노무사법',
]
EXTRA_RULES = {'산업안전보건법': ['산업안전보건기준에 관한 규칙', '유해ㆍ위험작업의 취업 제한에 관한 규칙']}

opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
opener.addheaders = [('User-Agent', 'nomu-search-collector/1.0 (+https://github.com/%s)'
                      % os.environ.get('GITHUB_REPOSITORY', ''))]


def request(url, referer=None):
    headers = {'Referer': referer, 'X-Requested-With': 'XMLHttpRequest'} if referer else {}
    for wait in (5, 15, 30, None):
        time.sleep(1.5)
        try:
            return opener.open(urllib.request.Request(url, headers=headers), timeout=30).read().decode('utf-8', 'replace')
        except Exception as e:
            print('  요청 실패', type(e).__name__, flush=True)
            if wait is None:
                raise
            time.sleep(wait)


def clean(fragment):
    fragment = re.sub(r'<br\s*/?>', '\n', fragment)
    text = html.unescape(re.sub(r'<(?!개정|신설|삭제|시행일)[^>]*>', '', fragment)).replace('\xa0', ' ')
    lines = [x.rstrip() if any(c in x for c in '┌│└├') else re.sub(r'[ \t\r]+', ' ', x).strip() for x in text.split('\n')]
    return '\n'.join(x for x in lines if x)


def page_info(name):
    """법령 화면에서 현행본 식별값을 읽는다. 그런 법령이 없으면 None."""
    page = request(BASE + '/' + urllib.parse.quote('법령/' + name.replace(' ', '')))
    v = dict(re.findall(r'<input[^>]*id="([A-Za-z_]+)"[^>]*value="([^"]*)"', page))
    found = html.unescape(v.get('lsNm', ''))
    squash = lambda s: re.sub(r'[\s·ㆍ.]', '', s)
    if not v.get('lsiSeq') or squash(found) != squash(name):
        return None
    return {'name': found, 'lsiSeq': v['lsiSeq'], 'efYd': v.get('frm_efYd') or v.get('efYd', ''),
            'ancYd': v.get('ancYd', ''), 'ancNo': v.get('ancNo', ''), 'lsId': v.get('lsId', ''),
            'cls': v.get('lsBdyChrCls') or '010202'}


def parse_body(page):
    main = page.split('<div id="arDivArea"')[0]
    articles, chapter = [], ''
    for block in re.split(r'<div class="pgroup"[^>]*>', main)[1:]:
        heads = re.findall(r'<p class="gtit"[^>]*>(.*?)</p>', block, re.S)
        if heads:
            chapter = clean(heads[-1])
        if 'class="lawcon"' not in block:
            continue
        content = block.split('class="lawcon"', 1)[1]
        label = re.search(r'<span class="bl">\s*(?:<label[^>]*>)?(.*?)(?:</label>)?\s*</span>', content, re.S)
        if label:
            head = clean(label.group(1))
            content = content[:label.start()] + content[label.end():]
        else:
            head = ''
        lines = [clean(p) for p in re.findall(r'<p[^>]*>(.*?)</p>', content, re.S)]
        text = '\n'.join(x for x in lines if x)
        if not head:  # 표시가 없는 형태(삭제 조문 등)
            head, text = text.split(' ', 1) if ' ' in text else (text, '')
        m = re.match(r'(제\d+조(?:의\d+)?)\s*(?:\((.*)\))?\s*$', head, re.S)
        if not m:
            if articles and (head or text):
                articles[-1]['text'] += '\n' + (head + ' ' + text).strip()
            continue
        articles.append({'no': m.group(1), 'title': m.group(2) or '', 'text': text, 'chapter': chapter})
    tables = []
    for t in re.findall(r'<a[^>]*onclick="bylInfoDiv\([^)]*\);?"[^>]*>(.*?)</a>', page, re.S):
        t = ' '.join(clean(t).split()).replace('[별표 ]', '[별표]')
        if t.startswith('[') and t not in tables:
            tables.append(t)
    return articles, tables


def fetch_law(info):
    ref = BASE + '/LSW/lsInfoP.do?lsiSeq=' + info['lsiSeq']
    request(ref)
    q = urllib.parse.urlencode({'lsiSeq': info['lsiSeq'], 'efYd': info['efYd'], 'chrClsCd': info['cls'],
                                'urlMode': 'lsInfoP', 'viewCls': 'lsInfoP', 'ancYnChk': '0'})
    return parse_body(request(BASE + '/LSW/lsInfoR.do?' + q, ref))


def iso(d):
    return '%s-%s-%s' % (d[:4], d[4:6], d[6:]) if len(d) == 8 else d


def publish(message):
    if os.environ.get('GIT_PUSH') != '1':
        return
    def git(*a, check=True):
        return subprocess.run(['git', '-C', str(ROOT), *a], check=check).returncode
    git('add', 'data/laws')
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
    spec = os.environ.get('WINDOW', '')
    now = datetime.datetime.now(KST)
    if spec:
        day = now + datetime.timedelta(days=now.hour >= 20)  # 자정 전에 시작했으면 다음 날 새벽
        start, end = [day.replace(hour=int(t[:2]), minute=int(t[3:]), second=0, microsecond=0) for t in spec.split('-')]
        if now >= end:
            print('정해진 시간이 지나 건너뜁니다')
            return
        if now < start:
            time.sleep((start - now).total_seconds())
    today = datetime.datetime.now(KST).date().isoformat()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'index.json'
    index = json.loads(path.read_text()) if path.exists() else {'laws': []}
    if spec and index.get('checked') == today and not index.get('failed'):
        print('오늘은 이미 확인했습니다')
        return
    old = {m['key']: m for m in index['laws']}
    result, failed, changed, streak = [], [], 0, 0
    deadline = time.time() + float(os.environ.get('LAW_BUDGET_MIN', '40')) * 60

    last = index.get('checked', '')

    def save(rows, final=False):
        done = {r['key'] for r in rows}
        # 확인일은 모두 확인한 날만 바꾼다
        path.write_text(json.dumps({'checked': today if final and not failed else last, 'failed': failed,
                                    'laws': rows + [m for k, m in old.items() if k not in done]},
                                   ensure_ascii=False, indent=1))

    for family in FAMILIES:
        targets = [(family, '법'), (family + ' 시행령', '시행령'), (family + ' 시행규칙', '규칙')]
        targets += [(n, '규칙') for n in EXTRA_RULES.get(family, [])]
        for name, kind in targets:
            prev = old.get(name)
            if streak >= 2 or time.time() > deadline:  # 접속이 안 되거나 시간이 다 되면 다음 실행에 맡긴다
                failed.append(name)
                if prev:
                    result.append(prev)
                continue
            try:
                info = page_info(name)
                streak = 0
                if info is None:
                    if prev:
                        raise ValueError('법령 화면을 읽지 못했습니다')
                    print(name, '- 없음', flush=True)
                    continue
                if prev and prev['lsiSeq'] == info['lsiSeq'] and prev['efYd'] == info['efYd']:
                    result.append(prev)
                    continue
                articles, tables = fetch_law(info)
                if not articles or (prev and len(articles) < prev['count'] // 2):
                    raise ValueError('조문 %d개만 읽혔습니다' % len(articles))
                file = info['lsId'] + '.json.gz'
                raw = json.dumps({'articles': articles, 'tables': tables}, ensure_ascii=False, separators=(',', ':'))
                (OUT / file).write_bytes(gzip.compress(raw.encode(), 9, mtime=0))
                result.append({'key': name, 'name': info['name'], 'family': family, 'kind': kind, 'file': file,
                               'lsiSeq': info['lsiSeq'], 'efYd': info['efYd'], 'enforced': iso(info['efYd']),
                               'promulgated': iso(info['ancYd']), 'ancNo': info['ancNo'], 'count': len(articles),
                               'fetched': today})
                changed += 1
                print(name, '조문 %d개, 별표 %d개' % (len(articles), len(tables)), flush=True)
            except Exception as e:
                print(name, '실패:', type(e).__name__, e, flush=True)
                streak = streak + 1 if isinstance(e, OSError) else 0
                failed.append(name)
                if prev:
                    result.append(prev)
        save(result)
        if changed and streak < 2:
            publish('법령 반영 중 %s: %d개' % (today, len(result)))
    save(result, final=True)
    if result:
        publish('법령 확인 %s: %d개 (바뀜 %d, 실패 %d)' % (today, len(result), changed, len(failed)))
    print('법령 %d개, 새로 받음 %d, 실패 %d' % (len(result), changed, len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
