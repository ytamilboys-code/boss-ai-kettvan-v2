"""Archive available native symbols; never disguise stripped prebuilts as full debug data."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

root = Path('app/build/intermediates/merged_native_libs/release/mergeReleaseNativeLibs/out/lib')
libraries = sorted(root.rglob('*.so'))
if not libraries:
    raise SystemExit('No merged native libraries found')
sdk = Path(os.environ.get('ANDROID_HOME', os.environ.get('ANDROID_SDK_ROOT', '')))
bins = sorted(sdk.glob('ndk/*/toolchains/llvm/prebuilt/linux-x86_64/bin'), reverse=True)
def tool(name):
    return shutil.which(name) or next((str(p / name) for p in bins if (p / name).exists()), None)
readelf, objcopy = tool('llvm-readelf'), tool('llvm-objcopy')
if not readelf or not objcopy:
    raise SystemExit('NDK llvm-readelf and llvm-objcopy required')
output = Path('release_artifacts/native-debug-symbols.zip')
output.parent.mkdir(exist_ok=True)
report = [
    'Native symbol availability for this exact release',
    '',
    'Upstream JNI libraries may already be stripped. Stripped DWARF cannot be recovered.',
    '*.dbg contains preserved debug/symbol sections when available.',
    '*.dynsym.txt contains exported dynamic symbols only, NOT source-level debug symbols.',
    'This fallback inventory is NOT a full Google Play native debug-symbols upload.',
    'Full symbolication requires unstripped matching libraries from their original producers.',
    '',
]
with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
    for library in libraries:
        name = library.relative_to(root).as_posix()
        sections = subprocess.check_output([readelf, '--sections', '--wide', str(library)], text=True)
        symbols = subprocess.check_output([readelf, '--dyn-syms', '--notes', '--wide', str(library)], text=True)
        archive.writestr(name + '.dynsym.txt', symbols)
        available = '.debug_info' in sections or '.symtab' in sections
        if available:
            debug = Path(tmp) / 'native.dbg'
            subprocess.run([objcopy, '--only-keep-debug', str(library), str(debug)], check=True)
            archive.write(debug, name + '.dbg')
        report.append(f'{name}: {"debug/symbol sections preserved" if available else "upstream stripped; dynamic symbols only"}; sha256={hashlib.sha256(library.read_bytes()).hexdigest()}')
    archive.writestr('README.txt', '\n'.join(report) + '\n')
print('\n'.join(report))
print(f'Created {output}')
