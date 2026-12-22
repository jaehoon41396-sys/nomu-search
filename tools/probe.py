import re, time, urllib.request, urllib.parse, http.cookiejar, os
B='https://nlrc.go.kr/nlrc/mainCase/judgment/search'
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders=[('User-Agent','nomu-search-collector/0.1 (+https://github.com/'+os.environ.get('GITHUB_REPOSITORY','')+')')]
for n in range(4):
    try:
        op.open(B+'/index.do',timeout=60).read(); print('index ok, attempt',n+1,flush=True); break
    except Exception as e:
        print('index failed',n+1,type(e).__name__,flush=True); time.sleep(60)
else:
    raise SystemExit('site not responding')
def count(cat,q):
    time.sleep(4)
    d=urllib.parse.urlencode({'searchGubn[]':cat,'currentPage':1,'pQuery':q,'key_comm_code':'',
        'key_end_fdate':'2026-09-01','key_end_tdate':'2026-09-30'}).encode()
    req=urllib.request.Request(B+'/list.do',data=d,headers={'X-Requested-With':'XMLHttpRequest','Referer':B+'/index.do'})
    s=op.open(req,timeout=90).read().decode('utf-8','replace')
    m=re.findall(r'class="pc_blue">([\d,]+)<',s)
    return m[0] if m else '-'
os.makedirs('out',exist_ok=True)
with open('out/status.txt','w') as f:
    for cat,qs in [('BH',['신청','구제','재심','부해','부노']),
                   ('DR',['신청','시정','차별']),('RP',['신청','결정','교섭']),('SP',['신청','결정','교섭']),
                   ('GJ',['신청','공정']),('ET',['신청','결정','판정'])]:
        for q in qs:
            t=time.time()
            try: r=count(cat,q)
            except Exception as e: r='ERR '+type(e).__name__
            line=f'{cat} {q} {r} ({time.time()-t:.0f}s)'
            print(line,flush=True); f.write(line+chr(10)); f.flush()
