#!/usr/bin/env python3
"""고용노동부 행정해석을 data/interps/에 모은다.

출처: 국가법령정보센터의 '중앙부처 1차 해석'(고용노동부), 고용노동부 누리집의 질의회신 게시판.
labor.moel.go.kr의 질의회시는 robots.txt에서 막고 있어 받지 않는다.
"""
import datetime, json, os, re, sys, time
from common import ROOT, KST, request, clean, wait_window, today, now_text, read_gz, write_gz, publish

OUT = ROOT / 'data' / 'interps'
INDEX = OUT / 'index.json'
LAW = 'https://www.law.go.kr/LSW/'
MOEL = 'https://www.moel.go.kr/info/publicdata/qnrinfo/'
PAGE = 50


def law_url(seq):
    return LAW + 'cgmExpcInfoP.do?mode=4&cgmExpcDatSeq=%s&ofiClsCd=350101' % seq


def law_list(n):
    page = request(LAW + 'cgmExpcSc.do?menuId=7&subMenuId=729&tabMenuId=733&outmax=%d&pg=%d'
                   '&ofiCls1=%%EB%%B6%%80&ofiCls2=350101' % (PAGE, n))
    total = re.search(r'<strong>\s*총\s*<span>\s*([\d,]+)|총\s*<span>\s*([1-9][\d,]*)\s*</span>', page)
    ids = list(dict.fromkeys(re.findall(r"cgmExpcView\('(\d+)',\s*'350101'", page)))
    return ids, int((total.group(1) or total.group(2)).replace(',', '')) if total else 0


def law_item(seq):
    page = request(LAW + 'cgmExpcInfoR.do?mode=4&cgmExpcDatSeq=%s&ofiClsCd=350101' % seq)
    text = clean(re.sub(r'(?s)<(script|style|head)\b.*?</\1>', '', page))
    text = text.split('【중앙부처 1차 해석에 대한 안내】')[0]
    # [고용노동부, 2026. 7. 30.] 또는 [고용노동부 근로기준정책과-2211, 2023. 7. 10.]
    m = re.search(r'\[고용노동부([^\]\n]*?),\s*(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.?\s*\]', text)
    if not m or '【' not in text:
        raise ValueError('본문을 읽지 못했습니다')
    head, body = text[:m.start()], text[text.index('【'):]
    title = ' '.join(head.split())
    dept = re.search(r'고용노동부\s*\(([^)\n]+)\)', text[m.end():m.end() + 200])
    ref = m.group(1).strip(' ,') or (dept.group(1) if dept else '')
    return {'id': 'L' + seq, 'src': 'law', 'date': '%s-%02d-%02d' % (m.group(2), int(m.group(3)), int(m.group(4))),
            'title': title or body.split('\n')[1][:100], 'ref': ref, 'text': body,
            'url': law_url(seq)}


def moel_list(n):
    page = re.sub(r'<!--.*?-->', '', request(MOEL + 'qnrInfoList.do?pageIndex=%d' % n), flags=re.S)
    return list(dict.fromkeys(re.findall(r'qnrInfoView\.do\?qnr_uid=(\d+)', page)))


def moel_item(uid):
    url = MOEL + 'qnrInfoView.do?qnr_uid=' + uid
    page = re.sub(r'<!--.*?-->', '', request(url), flags=re.S)
    info = {clean(k): clean(v) for k, v in re.findall(r'<dt>(.*?)</dt>\s*<dd>(.*?)</dd>', page, re.S)}
    body = re.search(r'class="b_content">(.*?)</div>', page, re.S)
    if not body or '제목' not in info:
        raise ValueError('본문을 읽지 못했습니다')
    date = (info.get('회시일자') or info.get('등록일') or '')[:10]
    ref = ' '.join(x for x in (info.get('문서번호', ''), info.get('담당부서', '')) if x)
    return {'id': 'M' + uid, 'src': 'moel', 'date': date, 'title': info['제목'], 'ref': ref,
            'text': clean(body.group(1)), 'url': url}


class Store:
    def __init__(self):
        OUT.mkdir(parents=True, exist_ok=True)
        self.index = json.loads(INDEX.read_text()) if INDEX.exists() else {'files': [], 'cursor': 1, 'complete': False}
        self.years, self.ids, self.dirty, self.added = {}, set(), set(), 0
        for f in self.index['files']:
            rows = read_gz(OUT / f, {'items': []})['items']
            self.years[f[:4]] = rows
            self.ids.update(x['id'] for x in rows)
        self.saved = time.time()

    def add(self, item):
        year = item['date'][:4] if item['date'][:4].isdigit() else '0000'
        self.years.setdefault(year, []).append(item)
        self.ids.add(item['id'])
        self.dirty.add(year)
        self.added += 1

    def save(self):
        for year in self.dirty:
            self.years[year].sort(key=lambda x: (x['date'], x['id']), reverse=True)
            write_gz(OUT / (year + '.json.gz'), {'items': self.years[year]})
        self.dirty = set()
        self.index.update(updated=now_text(), count=len(self.ids),
                          files=[y + '.json.gz' for y in sorted(self.years, reverse=True)])
        INDEX.write_text(json.dumps(self.index, ensure_ascii=False, indent=1))
        publish(['data/interps'], '행정해석 %s: 전체 %d건' % (today(), len(self.ids)))
        self.saved = time.time()


class Stop(Exception):
    pass


class Unreachable(Exception):
    """접속이 이어서 실패한 경우. 실패로 끝내 새 서버에서 다시 시도하게 한다."""


def fetch(store, ids, prefix, load, deadline, state):
    for i in ids:
        if prefix + i in store.ids:
            continue
        if time.time() > deadline:
            raise Stop('정한 시간이 끝났습니다')
        if state['limit'] and store.added >= state['limit']:
            raise Stop('이번에 받을 건수를 채웠습니다')
        try:
            store.add(load(i))
            state['streak'] = state['unread'] = 0
        except Exception as e:
            print(' ', prefix + i, type(e).__name__, e, flush=True)
            state['failed'] += 1
            if isinstance(e, ValueError):  # 형식이 다른 문서 몇 건 때문에 전체를 멈추지 않는다
                state['unread'] += 1
                if state['unread'] >= 30:
                    raise Unreachable('본문 형식이 이어서 맞지 않습니다')
            else:
                state['streak'] += 1
                if state['streak'] >= 5:
                    raise Unreachable('접속이 연달아 실패했습니다')
        if time.time() - store.saved > 900:
            store.save()


def main():
    deadline = wait_window()
    if deadline is None:
        return
    store = Store()
    sunday = datetime.datetime.now(KST).weekday() == 6
    state = {'streak': 0, 'unread': 0, 'failed': 0, 'limit': int(os.environ.get('LIMIT') or 0)}
    error = 0
    try:
        for n in range(1, 40):  # 노동부 질의회신 게시판
            ids = moel_list(n)
            new = [i for i in ids if 'M' + i not in store.ids]
            fetch(store, ids, 'M', moel_item, deadline, state)
            if not ids or (not new and not sunday) or len(ids) < 10:
                break
    except Stop as e:
        print('중단:', e)
    except Exception as e:
        print('노동부 게시판 실패:', type(e).__name__, e, flush=True)
        error = 1
    try:
        n, complete = 1, store.index.get('complete')
        while True:
            if time.time() > deadline:
                raise Stop('정한 시간이 끝났습니다')
            ids, total = law_list(n)
            if total:
                store.index['total_law'] = total
            if not ids:
                if n == 1:
                    raise ValueError('해석 목록이 비어 있습니다')
                store.index['complete'] = True
                break
            new = [i for i in ids if 'L' + i not in store.ids]
            fetch(store, ids, 'L', law_item, deadline, state)
            if len(ids) < PAGE:
                store.index['complete'] = True
                break
            if complete and not new and not sunday:
                break
            if not complete and not new:  # 앞쪽은 이미 받았으니 지난번 위치로 건너뛴다
                n = max(n + 1, store.index.get('cursor', 1))
                continue
            n += 1
            if not complete:
                store.index['cursor'] = max(n, store.index.get('cursor', 1))
    except Stop as e:
        print('중단:', e)
    except Exception as e:
        print('법령정보센터 실패:', type(e).__name__, e, flush=True)
        error = 1
    store.save()
    print('새로 받음 %d건, 전체 %d건, 실패 %d건' % (store.added, len(store.ids), state['failed']))
    sys.exit(error)


if __name__ == '__main__':
    main()
