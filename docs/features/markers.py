import re,subprocess,collections,json,os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../..'))
fs=subprocess.run(['git','ls-files'],capture_output=True,text=True).stdout.split('\n')
skip=re.compile(r'third_party/|node_modules|/front/|\.(png|jpg|gz|tgz|run|zip|pdf|docx|pptx|so|exe|dll|jar|wav|ogg|bin|woff2?|ico|svg|tsv|csv)$|magnum_croakus/|/results|/evidence/|docs/spec/|docs/site-')
code=re.compile(r'\.(py|cpp|hpp|h|cc|c|java|kt|go|php|js|html|sh|bash|service|kts|cmd|css)$'); T=re.compile(r'\[([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+_V\d+[a-z]?)\]'); 
test=re.compile(r'(^|/)(tests?|simulation|qualify)/|(^|/)test[_-]|[_-](test|tier|oracle|check|sim)\.|netns-|_gate|conformance')
where=collections.defaultdict(lambda:{'code':[],'test':[],'doc':[]})
for f in fs:
    if not f or skip.search(f) or not os.path.isfile(f) or os.path.islink(f): continue
    try: s=open(f,encoding='utf-8').read()
    except Exception: continue
    base=os.path.basename(f); k='doc' if f.endswith(('.md','.txt')) else 'test' if test.search(f) else 'code' if (code.search(f) or ('.' not in base and s[:2]=='#!') or f.startswith('etc/')) else None
    if not k: continue
    for i,l in enumerate(s.split('\n')):
        for m in T.finditer(l): where[m.group(1)][k].append((f,i))
json.dump(where,open('/tmp/markers.json','w'))
C={k:v for k,v in where.items() if v['code']}
print('markers',len(where),'in code',len(C),'in a test',sum(bool(v['test']) for v in C.values()),'in a doc',sum(bool(v['doc']) for v in C.values()),'neither',sum(not v['test'] and not v['doc'] for v in C.values()))
c=collections.Counter()
for k,v in C.items(): c['/'.join(v['code'][0][0].split('/')[:5])]+=1
for a,b in c.most_common(45): print(b,a)
