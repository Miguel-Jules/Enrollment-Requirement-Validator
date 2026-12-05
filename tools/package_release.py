"""Package tracked source plus the compiled web app, excluding local data."""
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def main():
    git = ['git', '-c', f'safe.directory={ROOT.as_posix()}', '-C', str(ROOT)]
    revision = subprocess.check_output([*git, 'rev-parse', 'HEAD'], text=True).strip()
    tracked = subprocess.check_output([*git, 'ls-files', '-z']).decode().split('\0')
    files = [ROOT / name for name in tracked if name]
    build = ROOT / 'build/web'
    if not (build / 'main.dart.js').is_file():
        raise SystemExit('Build Flutter Web first.')
    files.extend(path for path in build.rglob('*') if path.is_file())
    output = ROOT / 'dist'
    output.mkdir(exist_ok=True)
    archive = output / 'enrollment-requirement-validator-v1.0.0.zip'
    with ZipFile(archive, 'w', ZIP_DEFLATED) as bundle:
        for path in files:
            relative = path.relative_to(ROOT)
            if path.suffix in ('.sqlite', '.db', '.pem') or 'local' in relative.parts or path.name == '.env':
                raise SystemExit(f'Refusing private/local file: {relative}')
            bundle.write(path, relative.as_posix())
        bundle.writestr('RELEASE.json', json.dumps({'version': 'v1.0.0', 'commit': revision}, indent=2))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.zip.sha256').write_text(f'{digest}  {archive.name}\n')
    print(f'Created {archive.name} ({archive.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
