import re,subprocess,sys,plistlib
from pathlib import Path
app=Path(sys.argv[1])
with (Path(__file__).parent/'Info.plist').open('rb') as f:
    plistlib.load(f)
for script in re.findall(r'<script>(.*?)</script>',(app/'index.html').read_text(),re.S):
    subprocess.run(['node','--check'],input=script,text=True,check=True)
assert (app/'data/ara-quranuthmanihaf.bin').stat().st_size>1000
