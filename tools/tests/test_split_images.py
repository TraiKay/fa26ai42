import gzip
import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace

SPEC=importlib.util.spec_from_file_location('split_images',Path(__file__).resolve().parents[1]/'export_split_images.py')
split=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(split)


def test_gzip_parts_keep_order_hash_and_crc_without_joined_file(tmp_path,monkeypatch):
    monkeypatch.setattr(split,'GIB',23)
    monkeypatch.setattr(split,'CHUNK',17)
    writer=split.PartWriter(tmp_path,tmp_path,'images.tar.gz')
    payload=bytes(range(256))*4
    with gzip.GzipFile(filename='',fileobj=writer,mode='wb',mtime=0) as output:
        output.write(payload)
    writer.close()
    assert len(writer.parts)>1
    for part in writer.parts:
        assert 0<part['bytes']<=23
        assert hashlib.sha256((tmp_path/part['name']).read_bytes()).hexdigest()==part['sha256']
    with split.JoinedReader([tmp_path/part['name'] for part in writer.parts]) as joined,gzip.GzipFile(fileobj=joined) as archive:
        assert archive.read()==payload
    assert not (tmp_path/'images.tar.gz').exists()


def test_low_primary_space_switches_to_overflow_before_writing(tmp_path,monkeypatch):
    primary=tmp_path/'primary'
    overflow=tmp_path/'overflow'
    primary.mkdir()
    overflow.mkdir()
    monkeypatch.setattr(split,'CHUNK',1)
    monkeypatch.setattr(split.shutil,'disk_usage',lambda path:SimpleNamespace(free=512 if path==primary else 1024))
    writer=split.PartWriter(primary,overflow,'images')
    writer.write(b'approved overflow artifact')
    writer.close()
    assert all(part['location']=='overflow' for part in writer.parts)
    assert not list(primary.iterdir())
    assert (overflow/'images.part001').read_bytes()==b'approved overflow artifact'
