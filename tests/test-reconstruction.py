#!/usr/bin/env python3
"""Exercise source identity and preserved files using verified component fixtures."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(os.environ['USHAHIDI_TEST_ASSETS'])
CLIENT = ASSETS / 'platform-client-mzima-v2025.07.0-bin.tar.gz'
API = ASSETS / 'ushahidi-platform-bundle-v2025.04.0.tar.gz'
OLD = '9dd9fdfdb563400d0bdc2ba991a2552661541c304c4cadfd79c29539315a8e4e'
CLIENT_SHA = '97517475105f5749cb21fb9ca6143580344dd9e29b608cf67f41b5572b005747'
API_SHA = 'c908dbaf6d6c1f317066aff71dd0d9dd6160d74e2e343a068be3396c5277efb7'
LOCK = 'cf38243e034da38b939ef548d8acd0531f26a8b5676d747b29d028000992440c'
COMMIT = '8b50289a360cd6a17d64f663dd7ec68369863f2f'
with tempfile.TemporaryDirectory(prefix='ushahidi-reconstruction-') as tmp:
    t = Path(tmp); web = t/'web'; state=t/'state'; state.mkdir(); bin=t/'bin';bin.mkdir()
    original_lib=ROOT/'overlay/usr/local/lib/turnkey-ushahidi'
    lib=t/'lib'; lib.mkdir()
    shutil.copy2(original_lib/'release-manifest',lib/'release-manifest')
    (lib/'release-files').symlink_to(original_lib/'release-files',target_is_directory=True)
    (lib/'configure-map-tiles').symlink_to(original_lib/'configure-map-tiles')
    assembler=(ROOT/'overlay/usr/local/sbin/turnkey-ushahidi-assemble').read_text().replace('/usr/local/lib/turnkey-ushahidi',str(lib))
    assemble=t/'assemble';assemble.write_text(assembler);assemble.chmod(0o755)
    bad=t/'bad.tar.gz';bad.write_bytes(b'not the pinned client')
    rejected=subprocess.run([assemble,bad,API,t/'rejected'],capture_output=True)
    assert rejected.returncode and not (t/'rejected').exists()
    subprocess.run([assemble,CLIENT,API,t/'release'],check=True)
    shutil.copytree(t/'release/html',web,symlinks=True)
    (web/'platform/.env').write_text('private\n'); (web/'config.json').write_text('site config\n');(web/'env.json').write_text('client config\n');(web/'platform/storage/app/public').mkdir(parents=True,exist_ok=True);(web/'platform/storage/app/public/upload').write_text('upload\n')
    sha=hashlib.sha256((web/'platform/composer.lock').read_bytes()).hexdigest(); assert sha==LOCK
    (state/'laravel-runtime').write_text('composer_lock_sha256='+sha+'\n')
    framework=web/'platform/vendor/laravel/framework'; framework_marker=framework/'turnkey-managed-marker'; framework_marker.write_text('managed framework\n')
    managed_sha=hashlib.sha256((web/'platform/vendor/composer/installed.json').read_bytes()).hexdigest()
    def exe(name,body): p=bin/name;p.write_text('#!/bin/bash\nset -e\n'+body+'\n');p.chmod(0o755)
    exe('curl',f'''case "$*" in
      *platform-client-mzima*) if [[ ${{USHAHIDI_TAMPER:-}} = client ]]; then printf tampered > "${{@: -1}}"; else cp '{CLIENT}' "${{@: -1}}"; fi ;;
      *ushahidi/platform/releases/download*) if [[ ${{USHAHIDI_TAMPER:-}} = api ]]; then printf tampered > "${{@: -1}}"; else cp '{API}' "${{@: -1}}"; fi ;;
      *) echo "unexpected URL" >&2; exit 91 ;;
    esac''')
    exe('git','echo "unexpected git discovery" >&2; exit 92')
    exe('id','echo 0');exe('chown',':');exe('turnkey-artisan',':')
    env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'])
    script=(ROOT/'overlay/usr/local/sbin/turnkey-ushahidi-update').read_text().replace('/var/www/ushahidi',str(web)).replace('/usr/local/share/turnkey-ushahidi',str(state)).replace('/usr/local/sbin/turnkey-ushahidi-assemble',str(assemble)).replace('/usr/local/lib/turnkey-ushahidi',str(lib))
    updater=t/'updater';updater.write_text(script);updater.chmod(0o755)
    def record(version='v6.0.17',commit=COMMIT,extra='archive_sha256='+OLD):
        (state/'source').write_text(f'version={version}\ntag_commit={commit}\n{extra}\nupstream_composer_lock_sha256={LOCK}\ncomposer_lock_sha256={sha}\n')
    def run(*args,ok=True):
        p=subprocess.run([updater,*args],env=env,capture_output=True,text=True)
        assert (p.returncode==0)==ok,(p.stdout,p.stderr);return p.stdout+p.stderr
    record();assert 'status=up-to-date' in run('--check')
    assert 'apply=no-op' in run('--apply')
    assert 'apply=dry-run verified exact candidate' in run('--apply', '--dry-run')
    for component in ('client','api'):
        env['USHAHIDI_TAMPER']=component
        run('--check',ok=False)
        assert (web/'config.json').read_text()=='site config\n'
    env.pop('USHAHIDI_TAMPER')
    manifest=lib/'release-manifest'; original_manifest=manifest.read_text()
    manifest.write_text(original_manifest.replace(LOCK,'0'*64))
    run('--check',ok=False)
    manifest.write_text(original_manifest)
    record(extra=f'package_kind=component-assembly-v1\nclient_sha256={CLIENT_SHA}\napi_sha256={API_SHA}');assert 'status=up-to-date' in run('--check')
    record(extra='archive_sha256='+'0'*64);assert 'unrecognized legacy archive' in run('--check',ok=False)
    record(commit='0'*40);assert 'unrecognized installed release' in run('--check',ok=False)
    record(version='v7.0.0');assert 'unrecognized installed release' in run('--check',ok=False)
    record(extra=f'package_kind=component-assembly-v1\nclient_sha256={CLIENT_SHA}\napi_sha256='+('0'*64));assert 'unrecognized component source' in run('--check',ok=False)
    record(version='v6.0.16',commit='c4bece4dc57d50409628be21079fe4018945cb1b',extra='archive_sha256=e3abced965cd8dbbea6f619eacc0a9d4363855c952f545bed47b8d53f3e05f2a')
    for component in ('client','api'):
        env['USHAHIDI_TAMPER']=component
        run('--apply',ok=False)
        assert 'version=v6.0.16' in (state/'source').read_text()
        assert (web/'config.json').read_text()=='site config\n'
        assert (web/'platform/storage/app/public/upload').read_text()=='upload\n'
    env.pop('USHAHIDI_TAMPER')
    assert 'apply=complete' in run('--apply')
    assert (web/'config.json').read_text()=='site config\n';assert (web/'env.json').read_text()=='client config\n';assert (web/'platform/.env').read_text()=='private\n';assert (web/'platform/storage/app/public/upload').read_text()=='upload\n'
    assert framework_marker.read_text()=='managed framework\n';assert hashlib.sha256((web/'platform/composer.lock').read_bytes()).hexdigest()==sha;assert hashlib.sha256((web/'platform/vendor/composer/installed.json').read_bytes()).hexdigest()==managed_sha
    assert 'package_kind=component-assembly-v1' in (state/'source').read_text()
    print('PASS: legacy and component records, mismatch refusal, update and preserved configuration/uploads')
