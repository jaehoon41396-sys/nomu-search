#!/usr/bin/env python3
"""노동 관련 새 소식의 제목·날짜·링크를 모아 data/issues.json.gz에 담는다. 기사 본문은 담지 않는다."""
import datetime, email.utils, html, os, re, sys
from common import ROOT, KST, request, clean, wait_window, today, now_text, read_gz, write_gz, publish

OUT = ROOT / 'data' / 'issues.json.gz'
KEEP_DAYS = 400
TOPICS = [
    ('산업안전', r'산재|산업재해|중대재해|산업안전|안전보건|추락|끼임|질식|사망사고|작업중지|위험성평가|폭염|직업병'),
    ('임금·퇴직', r'임금|최저임금|체불|수당|성과급|상여|퇴직급여|퇴직연금|퇴직금|연봉'),
    ('근로시간·휴가', r'근로시간|노동시간|연장근로|야간|휴게|휴일|휴가|연차|유연근|주4|주 4|52시간|포괄임금|육아휴직'),
    ('노사관계', r'노조|노동조합|교섭|파업|쟁의|단협|단체협약|노란봉투|부당노동|노사'),
    ('고용·해고', r'해고|정리해고|희망퇴직|채용|비정규|기간제|파견|도급|하청|원청|정년|계속고용|근로자성|플랫폼|특고'),
    ('괴롭힘·차별', r'괴롭힘|갑질|성희롱|성차별|차별'),
]


def topic(title):
    return next((name for name, pat in TOPICS if re.search(pat, title)), '기타')


def rss(url):
    out = []
    for item in re.findall(r'<item>(.*?)</item>', request(url), re.S):
        def tag(name):
            m = re.search(r'<%s>(.*?)</%s>' % (name, name), item, re.S)
            return html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m.group(1))).strip() if m else ''
        date = tag('pubDate')
        if not re.match(r'\d{4}-\d\d-\d\d', date):
            try:
                date = email.utils.parsedate_to_datetime(date).astimezone(KST).date().isoformat()
            except (TypeError, ValueError):
                date = today()
        out.append((date[:10], tag('title'), tag('link').replace('http://', 'https://')))
    return out


def moel(pages=3):
    out = []
    for n in range(1, pages + 1):
        page = request('https://www.moel.go.kr/news/enews/report/enewsList.do?pageIndex=%d' % n)
        page = re.sub(r'<!--.*?-->', '', page, flags=re.S)
        for row in re.findall(r'<tr>(.*?)</tr>', page, re.S):
            link = re.search(r'news_seq=(\d+)[^>]*title="([^"]*)"', row)
            date = re.search(r'aria-label="등록일">\s*([\d.]+)', row)
            if link and date:
                out.append((date.group(1).strip('.').replace('.', '-'), html.unescape(link.group(2)),
                            'https://www.moel.go.kr/news/enews/report/enewsView.do?news_seq=' + link.group(1)))
    return out


def worklaw():
    """첫 화면의 법률·정책·사회 기사. 날짜 표시가 없어 처음 본 날을 쓴다."""
    page = request('https://www.worklaw.co.kr/')
    page = re.sub(r'<!--.*?-->', '', page, flags=re.S)
    found = {}
    for m in re.finditer(r"/main2022/view/view\.asp','','(\?in_cate=12[234]&in_cate2=\d+&bi_pidx=(\d+))'[^>]*>", page):
        rest = page[m.end():m.end() + 1500].split('fn_Move(')[0]
        for chunk in clean(rest).split('\n'):
            title = re.sub(r'^\[[^\]]{1,6}\]\s*', '', chunk).strip()
            if len(title) >= 12 and '<' not in title:
                found.setdefault(m.group(2), (today(), title, 'https://www.worklaw.co.kr/main2022/view/view.asp' + m.group(1)))
                break
    return list(found.values())


SOURCES = [
    ('고용노동부 보도자료', moel),
    ('매일노동뉴스', lambda: rss('https://www.labortoday.co.kr/rss/allArticle.xml')),
    ('참여와혁신', lambda: rss('https://cdn.laborplus.co.kr/rss/gn_rss_allArticle.xml')),
    ('노동과세계', lambda: rss('https://worknworld.kctu.org/rss/allArticle.xml')),
    ('월간 노동법률', worklaw),
]


def main():
    if wait_window() is None:
        return
    old = read_gz(OUT, {'items': []})
    items = {x['url']: x for x in old['items']}
    failed, added = [], 0
    for source, load in SOURCES:
        try:
            rows = load()
            if not rows:
                raise ValueError('목록을 읽지 못했습니다')
        except Exception as e:
            print(source, '실패:', type(e).__name__, e, flush=True)
            failed.append(source)
            continue
        new = 0
        for date, title, url in rows:
            title = ' '.join(title.split())
            if url and title and url not in items:
                items[url] = {'date': date, 'title': title, 'source': source, 'url': url, 'category': topic(title)}
                new += 1
        added += new
        print(source, '%d건 중 새 %d건' % (len(rows), new), flush=True)
    cut = (datetime.datetime.now(KST) - datetime.timedelta(days=KEEP_DAYS)).date().isoformat()
    rows = sorted((x for x in items.values() if x['date'] >= cut), key=lambda x: (x['date'], x['url']), reverse=True)
    if len(failed) < len(SOURCES):
        write_gz(OUT, {'updated': now_text(), 'failed': failed, 'items': rows})
        publish(['data/issues.json.gz'], '노동이슈 %s: 새 %d건' % (today(), added))
    print('전체 %d건, 새 %d건, 실패 %d곳' % (len(rows), added, len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
