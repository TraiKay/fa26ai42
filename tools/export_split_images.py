"""Export pinned Docker images into checksummed gzip parts without a raw tar."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess

GIB=1024**3
CHUNK=1024**2


class PartWriter:
    def __init__(self,primary:Path,overflow:Path,prefix:str):
        self.roots=(primary,overflow)
        self.prefix=prefix
        self.parts=[]
        self.stream=None
        self.path=None
        self.count=0
        self.checksum=None
        self.root_index=0

    def _close_part(self):
        if self.stream is not None:
            self.stream.close()
            self.parts.append({'name':self.path.name,'bytes':self.count,'sha256':self.checksum.hexdigest(),
                               'location':'project' if self.root_index==0 else 'overflow'})
            self.stream=None

    def write(self,data):
        original=len(data)
        view=memoryview(data)
        while view:
            root=self.roots[self.root_index]
            minimum=512*CHUNK if self.root_index==0 else 96*CHUNK
            if shutil.disk_usage(root).free<minimum+min(len(view),CHUNK):
                self._close_part()
                if self.root_index==1:
                    raise OSError('Insufficient free space in both approved artifact roots')
                self.root_index=1
                continue
            if self.stream is None:
                self.path=root/(self.prefix+f'.part{len(self.parts)+1:03d}')
                self.stream=self.path.open('xb')
                self.count=0
                self.checksum=hashlib.sha256()
            take=min(len(view),GIB-self.count,CHUNK)
            chunk=view[:take]
            self.stream.write(chunk)
            self.checksum.update(chunk)
            self.count+=take
            view=view[take:]
            if self.count==GIB:
                self._close_part()
        return original

    def flush(self):
        if self.stream is not None:
            self.stream.flush()

    def close(self):
        self._close_part()


class JoinedReader(io.RawIOBase):
    def __init__(self,paths):
        self.paths=iter(paths)
        self.stream=None
    def readable(self):
        return True
    def read(self,size=-1):
        if size<0:
            raise ValueError('Bounded reads required')
        output=bytearray()
        while len(output)<size:
            if self.stream is None:
                try:
                    self.stream=next(self.paths).open('rb')
                except StopIteration:
                    break
            block=self.stream.read(size-len(output))
            if block:
                output.extend(block)
            else:
                self.stream.close()
                self.stream=None
        return bytes(output)
    def close(self):
        if self.stream is not None:
            self.stream.close()
        super().close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pins',type=Path,required=True)
    parser.add_argument('--primary',type=Path,required=True)
    parser.add_argument('--overflow',type=Path,required=True)
    parser.add_argument('--prefix',default='FA26AI42-20261129-images.tar.gz')
    args=parser.parse_args()
    for root in (args.primary,args.overflow):
        root.mkdir(parents=True,exist_ok=True)
        if root.is_symlink() or root.is_junction():
            raise RuntimeError('Artifact root must not be a symlink or junction')
    pins=json.loads(args.pins.read_text(encoding='utf-8'))['images']
    for pin in pins:
        actual=subprocess.check_output(['docker','image','inspect',pin['tag'],'--format','{{.Id}}'],text=True).strip()
        if actual!=pin['id']:
            raise RuntimeError('Image pin mismatch: '+pin['role'])
    manifest_path=args.primary/(args.prefix+'.manifest.json')
    if manifest_path.exists():
        raise RuntimeError('Manifest exists; choose a new prefix. No artifacts are overwritten.')
    writer=PartWriter(args.primary,args.overflow,args.prefix)
    process=subprocess.Popen(['docker','save',*[pin['tag'] for pin in pins]],stdout=subprocess.PIPE)
    raw_bytes=0
    try:
        with gzip.GzipFile(filename='',mode='wb',compresslevel=1,fileobj=writer,mtime=0) as compressed:
            while block:=process.stdout.read(CHUNK):
                raw_bytes+=len(block)
                compressed.write(block)
        if process.wait()!=0:
            raise RuntimeError('Docker image export failed; retained partial artifacts are not a completed export')
    except BaseException:
        process.terminate()
        raise
    finally:
        process.stdout.close()
        writer.close()
    paths=[(args.primary if p['location']=='project' else args.overflow)/p['name'] for p in writer.parts]
    verified=0
    with JoinedReader(paths) as joined, gzip.GzipFile(fileobj=joined,mode='rb') as compressed:
        while block:=compressed.read(CHUNK):
            verified+=len(block)
    if verified!=raw_bytes:
        raise RuntimeError('Gzip CRC/length validation did not match Docker output')
    manifest={'schema_version':'1.0.0','format':'gzip-concatenated-binary-parts','gzip_crc_verified':True,
              'docker_export_exit_code':0,'raw_tar_bytes':raw_bytes,'compressed_bytes':sum(p['bytes'] for p in writer.parts),
              'images':pins,'parts':writer.parts}
    with manifest_path.open('x',encoding='utf-8') as stream:
        json.dump(manifest,stream,indent=2)
        stream.write('\n')
    print(json.dumps({'status':'passed','manifest':str(manifest_path),'parts':len(writer.parts),
                      'compressed_bytes':manifest['compressed_bytes'],'gzip_crc_verified':True},indent=2),flush=True)


if __name__=='__main__':
    main()
