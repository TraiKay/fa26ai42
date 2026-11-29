import importlib.util
import json
from pathlib import Path
import sys

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1]/'build_portable_handover.py'
SPEC = importlib.util.spec_from_file_location('portable_handover',MODULE_PATH)
bundle = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = bundle
SPEC.loader.exec_module(bundle)


@pytest.mark.parametrize('member',['../escape','/absolute','C:/Windows/file','source/.env',
    'source/.runtime/private.env','source/node_modules/x.js','backup.dump','secret-private.log',
    'source/frontend/src/customer.sqlite','source/frontend/src/database.sql'])
def test_archive_members_cannot_include_private_or_database_paths(member):
    with pytest.raises(bundle.BundleError):
        bundle.public_destination(member)


@pytest.mark.parametrize('name,content',[
    ('config.yaml','JWT_SECRET: "actual-sensitive-value-2911"'),
    ('config.yaml','DATABASE_PASSWORD: actual-sensitive-value-2911'),
    ('backend.Dockerfile','ENV DATABASE_PASSWORD=actual-sensitive-value-2911'),
    ('app.py','password = "actual-sensitive-value-2911"'),
    ('README.md','postgresql://user:actual-sensitive-value-2911@localhost/database'),
    ('key.txt','-----BEGIN RSA PRIVATE KEY-----'),
])
def test_content_scanner_rejects_credentials_without_echoing_the_value(tmp_path,name,content):
    path=tmp_path/name
    path.write_text(content,encoding='utf-8')
    with pytest.raises(bundle.BundleError) as error:
        bundle.scan_content(path)
    assert 'actual-sensitive-value-2911' not in str(error.value)


def test_content_scanner_preserves_environment_lookups_and_explicit_test_values(tmp_path):
    path=tmp_path/'app.py'
    path.write_text('password = "password-123"\nJWT_SECRET="${JWT_SECRET}"\nDATABASE_PASSWORD="YOUR_PASSWORD"\n'
                    'url = "postgresql://{user}:{password}@{host}/db"\n'
                    'prefix = "rtsp://["\n',encoding='utf-8')
    bundle.scan_content(path)
    path.write_text("('DATABASE_PASSWORD='+(New-RandomSecret))\n",encoding='utf-8')
    bundle.scan_content(path)


def test_ui_labels_and_explicit_camera_rejection_fixture_are_not_credentials(tmp_path):
    path=tmp_path/'messages.ts'
    path.write_text('password: "Mật khẩu"',encoding='utf-8')
    bundle.scan_content(path)
    path=tmp_path/'CameraDialog.test.tsx'
    path.write_text('const bad="rtsp://user:demo@camera/live"',encoding='utf-8')
    bundle.scan_content(path)
    path.write_text('JWT_SECRET="a4b5c6d7e8f901234567890123456789"',encoding='utf-8')
    with pytest.raises(bundle.BundleError):
        bundle.scan_content(path)


def test_regular_file_rejects_outside_root(tmp_path):
    outside=tmp_path/'outside.py'
    outside.write_text('pass',encoding='utf-8')
    anchor=tmp_path/'root'
    anchor.mkdir()
    with pytest.raises(bundle.BundleError):
        bundle.regular_file(outside,anchor)


def test_regular_file_rejects_symlink(tmp_path):
    target=tmp_path/'target.py'
    target.write_text('pass',encoding='utf-8')
    link=tmp_path/'link.py'
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip('Creating symlinks is not permitted on this Windows account')
    with pytest.raises(bundle.BundleError):
        bundle.regular_file(link,tmp_path)


def test_release_checksum_mismatch_and_duplicate_paths_fail_before_copy(tmp_path):
    path=tmp_path/'source.py'
    path.write_text('pass',encoding='utf-8')
    entry=bundle.Entry(path,bundle.PurePosixPath('source/app.py'),'release','0'*64)
    with pytest.raises(bundle.BundleError,match='checksum mismatch'):
        bundle.validate_entries([entry],tmp_path)
    entry=bundle.Entry(path,bundle.PurePosixPath('source/app.py'),'release')
    with pytest.raises(bundle.BundleError,match='Duplicate'):
        bundle.validate_entries([entry,entry],tmp_path)


def test_existing_artifact_is_never_overwritten_or_deleted(tmp_path):
    destination=tmp_path/'handover/KEEP'
    destination.mkdir(parents=True)
    sentinel=destination/'original.txt'
    sentinel.write_text('keep',encoding='utf-8')
    with pytest.raises(bundle.BundleError,match='already exists'):
        bundle.build_bundle(tmp_path/'missing-release',tmp_path,tmp_path/'missing-portable',destination)
    assert sentinel.read_text()=='keep'


def test_image_export_must_finish_before_package_creation(tmp_path,monkeypatch):
    metadata={'run':'a'*32}
    monkeypatch.setattr(bundle,'release_entries',lambda *_:([],metadata))
    images=tmp_path/'images.tar.gz'
    images.write_bytes(b'export in progress')
    original_digest=bundle.digest
    def concurrent_export(path):
        checksum=original_digest(path)
        with path.open('ab') as stream:
            stream.write(b'more image bytes')
        return checksum
    monkeypatch.setattr(bundle,'digest',concurrent_export)
    destination=tmp_path/'handover/incomplete-export'
    with pytest.raises(bundle.BundleError,match='still being written'):
        bundle.build_bundle(tmp_path,tmp_path,tmp_path,destination,images)
    assert not destination.exists()
    assert not destination.with_suffix('.zip').exists()


def test_runtime_and_cache_trees_are_not_walked(tmp_path):
    (tmp_path/'app.py').write_text('pass',encoding='utf-8')
    (tmp_path/'.runtime').mkdir()
    (tmp_path/'.runtime/private.env').write_text('do not copy',encoding='utf-8')
    assert [path.name for path in bundle.tree_files(tmp_path)]==['app.py']


def test_python_media_module_is_included_but_runtime_media_is_rejected():
    assert bundle.public_destination('portable/ai-app/media/video_writer.py')
    assert bundle.public_destination('source/ai-worker/app/media/video_writer.py')
    with pytest.raises(bundle.BundleError):
        bundle.public_destination('portable/media/alert.jpg')
    with pytest.raises(bundle.BundleError):
        bundle.public_destination('portable/ai-app/media/alert.jpg')


def test_bundle_writes_verified_zip_and_keeps_large_image_archive_separate(tmp_path,monkeypatch):
    entries=[]
    for name,content in (
            ('source/backend/uv.lock','[[package]]\nname="backend"\nversion="1.0"\n'),
            ('source/ai-worker/uv.lock','[[package]]\nname="ai"\nversion="1.0"\n'),
            ('source/frontend/package-lock.json','{"packages":{"node_modules/example":{"version":"1.0","license":"MIT"}}}'),
            ('portable/setup.ps1','Write-Output "setup"')):
        path=tmp_path/'input'/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content,encoding='utf-8')
        entries.append(bundle.Entry(path,bundle.PurePosixPath(name),'fixture',bundle.digest(path)))
    metadata={'run':'a'*32,'backend_image':'backend:1','backend_id':'sha256:'+'1'*64,
              'ai_image':'ai:1','ai_id':'sha256:'+'2'*64,'model_sha256':'3'*64}
    monkeypatch.setattr(bundle,'release_entries',lambda *_:(entries,metadata))
    images=tmp_path/'images.tar.gz'
    images.write_bytes(b'images are transferred separately')
    destination=tmp_path/'handover/fixture'
    result=bundle.build_bundle(tmp_path,tmp_path,tmp_path,destination,images)
    assert images.read_bytes()==b'images are transferred separately'
    manifest=json.loads((destination/'MANIFEST.json').read_text(encoding='utf-8'))
    assert manifest['image_archive']['sha256']==bundle.digest(images)
    assert not manifest['image_archive']['included_in_zip']
    with bundle.ZipFile(result['zip']) as archive:
        assert archive.testzip() is None
        assert all(name.startswith('fixture/') for name in archive.namelist())
        assert not any(name.endswith('.gz') for name in archive.namelist())
        for record in manifest['files']:
            assert bundle.sha256(archive.read('fixture/'+record['path'])).hexdigest()==record['sha256']
    licenses=json.loads((destination/'LICENSE-INVENTORY.json').read_text())
    assert licenses['python']['backend'][0]['license']=='UNKNOWN'
    assert licenses['frontend'][0]['license']=='MIT'
    assert (destination/'source/frontend/README.md').is_file()
