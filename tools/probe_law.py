import re, time, http.cookiejar, urllib.request, urllib.parse, os
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders = [('User-Agent', 'nomu-search-collector/1.0')]
B = 'https://www.law.go.kr'
def get(url, ref=None):
    for n in range(6):
        time.sleep(2)
        try:
            req = urllib.request.Request(url, headers={'Referer': ref, 'X-Requested-With': 'XMLHttpRequest'} if ref else {})
            return op.open(req, timeout=40).read().decode('utf-8', 'replace')
        except Exception as e:
            print('retry', type(e).__name__, e, flush=True); time.sleep(10)
    raise SystemExit('failed ' + url)
os.makedirs('out', exist_ok=True)
page = get(B + '/' + urllib.parse.quote('법령/근로기준법'))
v = {i: x for i, x in re.findall(r'<input[^>]*id="([A-Za-z_]+)"[^>]*value="([^"]*)"', page)}
info = {k: v.get(k) for k in ('lsNm', 'lsiSeq', 'ancYd', 'ancNo', 'frm_efYd', 'efYd', 'lsId', 'lsBdyChrCls')}
print(info, flush=True)
ref = B + '/LSW/lsInfoP.do?lsiSeq=' + info['lsiSeq']
get(ref)
q = urllib.parse.urlencode({'lsiSeq': info['lsiSeq'], 'efYd': info['frm_efYd'] or info['efYd'] or '', 'chrClsCd': info['lsBdyChrCls'] or '010202',
                            'urlMode': 'lsInfoP', 'viewCls': 'lsInfoP', 'ancYnChk': '0'})
body = get(B + '/LSW/lsInfoR.do?' + q, ref)
open('out/body.html', 'w').write(body)
open('out/status.txt', 'w').write(str(info) + '\n' + str(len(body)))
