#!/usr/bin/env python3
"""Exercise the patched upstream baselayer factory and its configuration."""
import json, os, re, subprocess, tarfile, tempfile
from pathlib import Path
root = Path(__file__).resolve().parents[1]
assets = Path(os.environ['USHAHIDI_TEST_ASSETS'])
lib = root/'overlay/usr/local/lib/turnkey-ushahidi'
scaffold = lib/'release-files'
config = json.loads((scaffold/'config.json').read_text())
env = json.loads((scaffold/'env.json').read_text())
assert config['mapbox_api_key'] == env['mapbox_api_key'] == ''
assert config['client_secret'] == env['oauth_client_secret']
assert config['client_id'] == env['oauth_client_id']
assert env['tile_url'] == env['tile_attribution'] == ''
source = (root/'conf.d/main').read_text()
assert "'map', 'default_view'" in source and r'{\"baselayer\":\"hOSM\"}' in source
with tempfile.TemporaryDirectory(prefix='ushahidi-map-') as tmp:
    temp = Path(tmp)
    with tarfile.open(assets/'platform-client-mzima-v2025.07.0-bin.tar.gz') as archive:
        jsfiles = [m for m in archive.getmembers() if re.search(r'/main\.[a-f0-9]+\.js$',m.name)]
        assert len(jsfiles) == 1
        old_name = Path(jsfiles[0].name).name
        (temp/old_name).write_bytes(archive.extractfile(jsfiles[0]).read())
        (temp/'index.html').write_bytes(archive.extractfile('./index.html').read())
    subprocess.run([lib/'configure-map-tiles', temp], check=True)
    rendered_index = (temp/'index.html').read_text()
    assert rendered_index.count('id="turnkey-map-layout"') == 1
    assert rendered_index.index('id="turnkey-map-layout"') < rendered_index.index('</head>')
    entries = re.findall(r'main\.[a-f0-9]+\.js', rendered_index)
    assert len(entries) == 1 and entries[0] != old_name and not (temp/old_name).exists()
    js = (temp/entries[0]).read_text()
    start = js.index('r=(m,b,F,B=!0)=>({name:m,url:"https://api.mapbox.com/styles/')
    end = js.index('},34043:',start)
    snippet = js[start:end]
    program = ('const u={D:{ENV:{mapbox_api_key:process.argv[1],tile_url:process.argv[2],'
               'tile_attribution:process.argv[3]}}}; const '+snippet+'; console.log(JSON.stringify(v().baselayers))')
    def layers(key='', url='', attribution=''):
        result = subprocess.run(['node','-e',program,key,url,attribution],check=True,capture_output=True,text=True)
        return json.loads(result.stdout)
    default = layers()
    assert default['hOSM']['url'] == 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
    assert default['hOSM']['visible'] and default['hOSM']['code'] == 'hOSM'
    assert 'openstreetmap.org/copyright' in default['hOSM']['layerOptions']['attribution']
    custom = layers('owner-configured-test-key','https://tiles.example.invalid/{z}/{x}/{y}.png','Owner attribution')
    assert custom['streets']['layerOptions']['apikey'] == 'owner-configured-test-key'
    assert custom['hOSM']['url'] == 'https://tiles.example.invalid/{z}/{x}/{y}.png'
    assert custom['hOSM']['layerOptions']['attribution'] == 'Owner attribution'
print('PASS: OSM Standard default, configurable provider and retained login client settings')
