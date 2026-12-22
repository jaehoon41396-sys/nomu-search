import re, time, urllib.request, urllib.parse, http.cookiejar, os
B='https://nlrc.go.kr/nlrc/mainCase/judgment/search'
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders=[('User-Agent','nomu-search-collector/0.1 (+https://github.com/'+os.environ.get('GITHUB_REPOSITORY','')+')')]
op.open(B+'/index.do',timeout=60).read()
def count(cat,q):
    time.sleep(2)
    d=urllib.parse.urlencode({'searchGubn[]':cat,'currentPage':1,'pQuery':q,'key_comm_code':'',
        'key_end_fdate':'2026-09-01','key_end_tdate':'2026-09-30'}).encode()
    req=urllib.request.Request(B+'/list.do',data=d,headers={'X-Requested-With':'XMLHttpRequest','Referer':B+'/index.do'})
    s=op.open(req,timeout=90).read().decode('utf-8','replace')
    m=re.findall(r'class="pc_blue">([\d,]+)<',s)
    return m[0] if m else '-'
os.makedirs('out',exist_ok=True)
with open('out/status.txt','w') as f:
    for cat,qs in [('BH',['구제신청','판정','여부','해고','근로자','사용자','다','부해','2026']),
                   ('DR',['신청','시정','차별','판정','근로자','다']),
                   ('RP',['신청','결정','교섭','노동조합','다']),
                   ('SP',['신청','결정','교섭','노동조합','다']),
                   ('GJ',['신청','판정','공정','노동조합','다']),
                   ('ET',['신청','결정','판정','노동조합','다'])]:
        for q in qs:
            line=f'{cat} {q} {count(cat,q)}'
            print(line); f.write(line+'\n')
