"""Stream verified local Docker images into one gzip archive; no raw tar copy."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]

def main():
    pins=json.loads((ROOT/'portable/image-pins.json').read_text(encoding='utf-8'))['images']
    for pin in pins:
        actual=subprocess.run(['docker','image','inspect',pin['tag'],'--format','{{.Id}}'],capture_output=True,check=True).stdout.decode().strip()
        if actual!=pin['id']:raise RuntimeError('Image differs: '+pin['role'])
    folder=ROOT/'handover';folder.mkdir(exist_ok=True)
    target=folder/'FA26AI42-20261129-images.tar.gz'
    if target.exists():raise RuntimeError('Archive already exists; retained, never overwritten')
    started=time.monotonic()
    process=subprocess.Popen(['docker','image','save',*[pin['tag'] for pin in pins]],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    total=0
    try:
        with target.open('xb') as raw, gzip.GzipFile(filename='',mode='wb',compresslevel=1,fileobj=raw,mtime=0) as archive:
            while chunk:=process.stdout.read(4*1024*1024):
                if shutil.disk_usage(folder).free<384*1024*1024:raise RuntimeError('Insufficient space; partial archive retained')
                archive.write(chunk);total+=len(chunk)
        if process.wait()!=0:raise RuntimeError('Docker image export failed; archive retained')
    except BaseException:
        process.terminate();raise
    digest=hashlib.sha256()
    with target.open('rb') as stream:
        while chunk:=stream.read(8*1024*1024):digest.update(chunk)
    receipt={'status':'passed','archive':target.name,'compressed_bytes':target.stat().st_size,'raw_bytes':total,
             'sha256':digest.hexdigest(),'seconds':round(time.monotonic()-started,2),'images':pins,'raw_tar_created':False}
    (folder/'images-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt,indent=2))

if __name__=='__main__':main()
