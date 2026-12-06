"""Fail closed before upload: size, ZIP integrity, identity, ABIs, signing and bundletool validation."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument('aab', type=Path)
parser.add_argument('--bundletool', required=True, type=Path)
parser.add_argument('--certificate-sha256', required=True, help='Expected Play upload certificate fingerprint')
args = parser.parse_args()

def run(cmd):
    return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT)

size = args.aab.stat().st_size
print(f'Artifact: {args.aab.resolve()}\nBytes: {size}')
if not 0 < size < 24_000_000:
    raise SystemExit('FAIL: AAB must be strictly below 24,000,000 bytes')
with zipfile.ZipFile(args.aab) as z:
    if z.testzip() is not None:
        raise SystemExit('FAIL: corrupt ZIP')
    names = z.namelist()
    if len(names) != len(set(names)):
        raise SystemExit('FAIL: duplicate ZIP paths')
    abis = {p.split('/')[2] for p in names if p.startswith('base/lib/') and p.endswith('.so')}
    print('Native ABIs:', ', '.join(sorted(abis)))
    if abis != {'arm64-v8a', 'armeabi-v7a'}:
        raise SystemExit('FAIL: supported ARM ABIs differ from audited default release')
    print('Native entries:')
    for p in names:
        if p.startswith('base/lib/') or p.startswith('base/assets/bin/'):
            print(p, z.getinfo(p).file_size, z.getinfo(p).compress_size)
verified = run(['jarsigner', '-verify', '-verbose', str(args.aab)])
if 'jar verified.' not in verified or 'unsigned entries' in verified:
    raise SystemExit('FAIL: signature verification or unsigned entries')
cert = run(['keytool', '-J-Duser.language=en', '-printcert', '-jarfile', str(args.aab)])
expected = args.certificate_sha256.replace(':', '').lower()
fingerprints = [line.split('SHA256:', 1)[1].strip().replace(':', '').lower() for line in cert.splitlines() if 'SHA256:' in line]
if fingerprints != [expected]:
    raise SystemExit('FAIL: certificate differs from expected upload key')
base = ['java', '-jar', str(args.bundletool)]
print(run(base + ['validate', '--bundle=' + str(args.aab)]))
manifest = run(base + ['dump', 'manifest', '--bundle=' + str(args.aab), '--module=base'])
m = ET.fromstring(manifest)
android = '{http://schemas.android.com/apk/res/android}'
if (m.get('package'), m.get(android+'versionCode'), m.get(android+'versionName')) != ('com.vinothboys.bossaikettvan', '159', '2.0.7'):
    raise SystemExit('FAIL: unexpected app/version; check Play version-code availability separately')
print(manifest)
print('SHA256:', hashlib.sha256(args.aab.read_bytes()).hexdigest())
print('PASS: local artifact checks. Play account, upload certificate registration, version-code availability and draft state still require Console verification.')
