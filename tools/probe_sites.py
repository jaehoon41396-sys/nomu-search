import sys, pathlib, gzip, json, glob
sys.dont_write_bytecode = True
sys.path.insert(0, 'tools')
import interps
out = pathlib.Path('out'); out.mkdir(exist_ok=True)
log = open(out / 'sites.txt', 'w')
have = set()
for n in range(1, 4):
    try:
        ids, total = interps.law_list(n)
    except Exception as e:
        print('list', n, type(e).__name__, file=log); continue
    print('page', n, total, ids, file=log)
for i in ['16556', '17120', '16998', '16832', '16440']:
    try:
        page = interps.request(interps.LAW + 'cgmExpcInfoR.do?mode=4&cgmExpcDatSeq=%s&ofiClsCd=350101' % i)
        (out / ('f%s.html' % i)).write_text(page)
        print(i, len(page), file=log)
    except Exception as e:
        print(i, type(e).__name__, e, file=log)
