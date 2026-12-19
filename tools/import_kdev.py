"""Import the fixed prayer tables from Kurdish Developer's kdev.prayertimes 2.6.0.

Input: the unmodified prayer_times.db SQLite asset. Only prayer time rows and
associated place names/coordinates are used. No executable app assets required.
Run from repo root: python tools/import_kdev.py /path/to/prayer_times.db
Then bump the web build and run tools/swhash.py as for any HTML change.
"""
import base64
from collections import defaultdict
from datetime import date
import gzip
import json
from pathlib import Path
import re
import sqlite3
import sys

def normalized(s):
    return re.sub('[^a-z0-9]', '', s.lower())

def minutes(s):
    h, m = map(int, s.split(':'))
    assert 0 <= h < 24 and 0 <= m < 60
    return 60*h + m

def pack(cols):
    return [[c[0]] + [b-a for a,b in zip(c,c[1:])] for c in cols]

def unpack(cols):
    from itertools import accumulate
    return [list(accumulate(c)) for c in cols]

def calendar(db, table):
    assert re.fullmatch('[a-z_]+',table)
    rows = list(db.execute(f'SELECT id,month,day,time FROM "{table}" ORDER BY id'))
    slots = defaultdict(list)
    for rid, m, d, stamp in rows:
        day = (date(2024,int(m),int(d)) - date(2024,1,1)).days
        row = list(map(minutes,stamp.split('|')))
        assert len(row)==6
        if row not in slots[day]:
            slots[day].append(row)
    # Always use the recorded month and day. Some tables start in March.
    # A few repeat Feb 1 as row 60 or Feb 29 twice instead of a March date.
    conflicts = {i:v[1:] for i,v in slots.items() if len(v)>1}
    assert set(conflicts).issubset({31})
    missing = [i for i in range(366) if i not in slots]
    assert set(missing).issubset({59,90})
    all_days = [slots[i][0] if slots[i] else [0]*6 for i in range(366)]
    cols = list(map(list,zip(*all_days)))
    # Keep source minutes for auditing. Only replace a missing day or an
    # isolated spike >12 min away from a nine-day median. Interpolate only
    # affected cells using the closest clean times on both sides.
    repairs = defaultdict(dict)
    for j, col in enumerate(cols):
        spikes = {i for i,x in enumerate(col)
                  if abs(x-sorted(col[(i+k)%366] for k in range(-4,5))[4])>12}
        for i in spikes:
            a = next(k for k in range(1,5) if (i-k)%366 not in spikes)
            b = next(k for k in range(1,5) if (i+k)%366 not in spikes)
            left,right = col[(i-a)%366],col[(i+b)%366]
            assert abs(left-right) < 16, (table,i,j)
            repairs[i][j] = col[i] or None
            col[i] = round((left*b+right*a)/(a+b))
    for i,row in enumerate(zip(*cols)):
        assert 0<row[0] and row[-1]<1440 and all(a<b for a,b in zip(row,row[1:])),(table,i,row)
        assert all(abs(c[i]-c[i-1])<=12 for c in cols),(table,i)
    return cols,dict(repairs),conflicts,len(rows)

# The app also lists smaller localities assigned to a named base timetable.
# Synonyms point to an existing city in AlQuran; a city's own sheet takes priority.
aliases = {77407:'Suq Al-Shuyukh',77424:'Ali Al-Garbi',77438:'Numaniyah',
           77454:'Bald Ruz',77455:'Khalis',77488:'Tal Afar',77489:'Sumel',
           77491:'Sinjar',77495:'Akre',77498:'Penjwen',154872:'Samarra',
           154875:'Al-Hamdaniya',154884:'Najaf',154885:'Musayyib',
           154888:'Hindiyah',154894:'Hiran',7735412:'Qasre'}
syrian = {'aleppo':(121257,'Aleppo','حلب'), 'damascus':(121364,'Damascus','دمشق'),
          'deir_ez_zor':(121179,'Deir ez-Zor','دير الزور'), 'hama':(121198,'Hama','حماة'),
          'homs':(121304,'Homs','حمص'), 'latakia':(121148,'Latakia','اللاذقية')}

def build(db,data):
    db.execute('PRAGMA trusted_schema=OFF')
    old=data.pop('kdev',{})
    data['locs']=[l for l in data['locs'] if str(l[0]) not in old.get('extra',{})]
    data['t']={k:v for k,v in data['t'].items() if not k.startswith('kd')}
    data['tz']['SY']='Asia/Damascus'
    locs=data['locs']
    names={normalized(l[1]):l[0] for l in locs}
    names.update(dwkan=names['dokan'],qalatdizah=names['qaladiza'],shekhan=names['alshikhan'])
    src={'package':'kdev.prayertimes','version':'2.6.0','sheets':{},'refs':{},
         'original':{},'conflicts':{},'extra':{},'aliases':{},'rows':0}
    data['kdev']=src
    for t,(fid,city,arabic) in syrian.items():
        lat,lng=db.execute("SELECT latitude,longitude FROM cities WHERE country_code='SY' AND id=?",(fid,)).fetchone()
        names[normalized(t)]=fid
        locs.append([fid,city,'SY',lat,lng,0])
        src['extra'][fid]=fid
        src['aliases'][fid]=[arabic]
    tables=[t for t,sql in db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' ORDER BY name")
            if re.search(r'\btime\b',sql,re.I) and re.search(r'\bmonth\b',sql,re.I)]
    assert len(tables)==214
    # Deduplicate identical columns across both sources and reuse the app's
    # existing delta encoding. Keep a mapping for every named source sheet.
    raw={json.dumps(v):k for k,v in data['t'].items()}
    for t in tables:
        fid=names[normalized(t)]
        cols,repair,conflict,n=calendar(db,t)
        src['rows']+=n
        packed=pack(cols)
        assert unpack(packed)==cols
        signature=json.dumps(packed)
        key=raw.setdefault(signature,'kd'+str(fid))
        assert data['t'].setdefault(key,packed)==packed
        assert src['refs'].setdefault(fid,key)==key
        src['sheets'][t]=fid
        if repair: src['original'][fid]=repair
        if conflict: src['conflicts'][fid]=conflict
    assert src['rows']==94211 and len(src['refs'])==213
    ids={l[0] for l in locs}
    for i,city,base,lat,lng,ar,ku in db.execute(
            'SELECT id,city,lower(base),latitude,longitude,ar,ckb FROM cities WHERE iraq=1 ORDER BY id'):
        if i in aliases:
            i=names[normalized(aliases[i])]
        elif i not in ids:
            if normalized(city) in names:
                i=names[normalized(city)]
            else:
                ref=src['sheets'][base]
                src['extra'][i]=ref
                src['refs'][i]=src['refs'][ref]
                locs.append([i,city,'IQ',lat,lng,0])
                names[normalized(city)]=i
                ids.add(i)
        assert i in src['refs']
        alts=src['aliases'].setdefault(i,[])
        for value in (city,ar,ku):
            name=(value or '').replace('\u200e','').strip()
            if name and name not in alts and not (i==77463 and name=='البصرة'):
                alts.append(name)
    assert len(locs)==len(ids)
    print('Source sheets:',len(tables),'Total rows:',src['rows'],'Mapped places:',len(src['refs']),
          'Estimated dates:',sum(map(len,src['original'].values())))
    return data

if __name__=='__main__':
    file=Path('index.html')
    html=file.read_text()
    slot=re.search(r'id="pt-data">([^<]+)',html)
    old=json.loads(gzip.decompress(base64.b64decode(slot[1])))
    db=sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    new=build(db,old)
    binary=json.dumps(new,ensure_ascii=False,separators=(',',':')).encode()
    payload=base64.b64encode(gzip.compress(binary,mtime=0)).decode()
    file.write_text(html[:slot.start(1)]+payload+html[slot.end(1):])
