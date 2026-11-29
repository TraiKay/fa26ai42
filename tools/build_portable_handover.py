"""Build an allowlisted, secret-free portable release without deleting anything."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RELEASE = ROOT/'infra/.runtime/individual-alerts-release/bc969106db2146c1ae0da443480765af'
FORBIDDEN_PARTS = frozenset(('.git','.venv','venv','node_modules','check2delete','__pycache__','.runtime',
                             '.pytest_cache','.uv-cache','.npm-cache','evidence'))
PRODUCTION_SCRIPTS = frozenset(('bootstrap_admin.py','convert_config_v2.py','convert_config_v3.py',
    'export_openapi.py','export_worker_config.py','run_alert_worker.py','run_event_consumer.py',
    'backfill_event_groups.py'))
PORTABLE_FILES = ('compose.yaml','image-pins.json','setup.ps1','start.ps1','import-images.ps1','README.md')
FRONTEND_FILES = ('package.json','package-lock.json','index.html','tsconfig.json','vite.config.ts','.env.example')
INFRA_FILES = ('backend.Dockerfile','ai-worker.Dockerfile','frontend.Dockerfile','check_health.py','nginx.conf')
TEXT_EXTENSIONS = frozenset(('.py','.toml','.lock','.json','.yaml','.yml','.md','.ps1','.conf','.ini',
    '.ts','.tsx','.js','.mjs','.css','.html','.svg','.mako','.txt','.example','.dockerfile'))
SAFE_SECRET_VALUES = frozenset(('', 'test', 'unused', 'password-123', 'test-password', 'behavior-password',
    'test-jwt-secret-that-is-longer-than-32-bytes', 'change-me', 'changeme', 'your-password',
    'your-token', 'placeholder', 'secret_ref', 'JWT_SECRET', 'Password', 'Mật khẩu', 'Token'))


class BundleError(RuntimeError):
    """A guard rejected input. Messages must never contain a secret value."""


@dataclass(frozen=True)
class Entry:
    source: Path
    destination: PurePosixPath
    provenance: str
    expected_hash: str | None = None


def digest(path: Path) -> str:
    checksum = sha256()
    with path.open('rb') as stream:
        while block := stream.read(1024*1024):
            checksum.update(block)
    return checksum.hexdigest()


def regular_file(path: Path, anchor: Path) -> Path:
    anchor = anchor.absolute()
    path = path.absolute()
    try:
        relative = path.relative_to(anchor)
    except ValueError:
        raise BundleError('Source path leaves the approved root') from None
    cursor = anchor
    for part in (None, *relative.parts):
        if part is not None:
            cursor = cursor/part
        if cursor.is_symlink() or (hasattr(cursor,'is_junction') and cursor.is_junction()):
            raise BundleError('Symlink or junction is forbidden in a package source')
        if cursor.exists() and getattr(cursor.stat(), 'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0):
            raise BundleError('Reparse point is forbidden in a package source')
    if not path.is_file() or not path.resolve().is_relative_to(anchor.resolve()):
        raise BundleError('Expected a regular file inside the approved root')
    return path


def public_destination(value: str | PurePosixPath) -> PurePosixPath:
    destination = PurePosixPath(value)
    if destination.is_absolute() or '..' in destination.parts or '\\' in str(value) or ':' in str(value):
        raise BundleError('Unsafe archive member path')
    for part in destination.parts:
        lower = part.lower()
        code_media = (destination.parts[:4]==('source','ai-worker','app','media')
                      or destination.parts[:3]==('portable','ai-app','media')) and destination.suffix=='.py'
        if lower=='media' and not code_media:
            raise BundleError('Runtime media is forbidden in the bundle')
        if lower in FORBIDDEN_PARTS or lower == '.env' or lower.startswith('.env.') and lower != '.env.example':
            raise BundleError('Private or runtime directory is forbidden in the bundle')
        if ('private' in lower or lower.endswith(('.dump','.log','.pem','.key','.pfx','.p12','.pyc',
                    '.db','.sqlite','.sqlite3','.sql','.backup','.bak','.zip','.gz','.tar','.7z','.rar'))
                or lower.startswith(('id_rsa','id_ed25519'))):
            raise BundleError('Private filename is forbidden in the bundle')
    return destination


def relative_member(value: str) -> PurePosixPath:
    member = PurePosixPath(value)
    if member.is_absolute() or '..' in member.parts or '\\' in value or ':' in value:
        raise BundleError('Unsafe release member path')
    return member


def scan_content(path: Path) -> None:
    # Model bytes and synthetic base64 runtime resources are allowlisted by file
    # identity/hash, not interpreted as text or copied from media folders.
    if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in ('Dockerfile',):
        return
    content = path.read_text(encoding='utf-8-sig')
    if re.search(r'-----BEGIN (?:[A-Z ]* )?PRIVATE KEY-----',content):
        raise BundleError('Private key material detected')
    if re.search(r'(?:gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16})',content):
        raise BundleError('Credential token pattern detected')
    # Literal credentials in URL userinfo are never required for runtime source.
    for url in re.findall(r'[A-Za-z][A-Za-z0-9+.-]*://[^\s<>\"\']+',content):
        authority = url.partition('://')[2].split('/',1)[0]
        userinfo = authority.rsplit('@',1)
        if len(userinfo)==2 and ':' in userinfo[0] and not any(mark in userinfo[0] for mark in ('{','$','<')):
            password = userinfo[0].split(':',1)[1]
            fixture = any(marker in path.name for marker in ('.test.','.spec.'))
            if fixture and password in ('secret','secret123','pass','testpass','password123','test-password'):
                continue
            if fixture and len(password)<8 and any(marker in userinfo[1] for marker in ('example','test','camera','localhost','host')):
                continue
            if password.lower() not in {value.lower() for value in SAFE_SECRET_VALUES}:
                raise BundleError('Literal credential URL detected')
    assignments = re.findall(r'''(?ix)\b(?:[a-z0-9_]*(?:password|token|jwt_secret|secret_key|private_key))\b
        ["']?\s*[:=]\s*["']([^"'\r\n]*)["']''',content)
    assignments += [value.strip('\"\'') for value in re.findall(r'''(?m)^\s*(?:ENV\s+)?
        (?:JWT_SECRET|DATABASE_PASSWORD|REDIS_PASSWORD|BOOTSTRAP_ADMIN_PASSWORD|TELEGRAM_BOT_TOKEN|GMAIL_SMTP_APP_PASSWORD)
        \s*[:=]\s*([^\s\r\n#]+)''',content,re.VERBOSE)]
    for value in assignments:
        if (value in SAFE_SECRET_VALUES or any(mark in value for mark in ('{','$','<'))
                or value.lower().startswith(('test-','test_','fake-','sample-','example-','your_','your-'))
                or value.startswith('+') and 'New-RandomSecret' in value):
            continue
        fixture = any(marker in path.name for marker in ('.test.','.spec.'))
        if fixture and re.search(r'(?i)(test|fake|mock|password|token)',value):
            # Browser test literals are intentionally non-provider tokens. Strong
            # provider/PEM/userinfo patterns were still rejected above.
            continue
        # Environment-variable names and APIs are identifiers, not literal secrets.
        if re.fullmatch(r'[A-Z][A-Z0-9_]*',value):
            continue
        if len(value)>=8:
            raise BundleError('Possible hardcoded credential detected')


def tree_files(directory: Path):
    if not directory.is_dir() or directory.is_symlink():
        raise BundleError('Approved source tree is missing or is a symlink')
    for current, directories, filenames in os.walk(directory,followlinks=False):
        directories[:] = sorted(name for name in directories if name.lower() not in FORBIDDEN_PARTS)
        current = Path(current)
        for name in directories:
            folder = current/name
            if folder.is_symlink() or (hasattr(folder,'is_junction') and folder.is_junction()):
                raise BundleError('Symlink or junction is forbidden in a package tree')
        for name in sorted(filenames):
            path = current/name
            regular_file(path,directory)
            yield path


def release_entries(release: Path, root: Path, portable: Path) -> tuple[list[Entry],dict]:
    release = release.resolve()
    if not release.is_relative_to((root/'infra/.runtime/individual-alerts-release').resolve()):
        raise BundleError('Release must be an approved immutable release snapshot')
    manifest = json.loads(regular_file(release/'manifest.json',release).read_text(encoding='utf-8'))
    if manifest.get('run') != release.name or not re.fullmatch(r'[a-f0-9]{32}',release.name):
        raise BundleError('Release identifier does not match the snapshot manifest')
    entries = []
    for field, source_folder, destination in (
            ('frontend_files','frontend','portable/frontend'),
            ('worker_files','worker-app','portable/ai-app'),
            ('config_files','config','portable/config')):
        for relative, checksum in manifest[field].items():
            member = relative_member(relative)
            entries.append(Entry(release/source_folder/Path(*member.parts),PurePosixPath(destination)/member,
                                 'tested_release',checksum))
            if field=='worker_files':
                entries.append(Entry(release/source_folder/Path(*member.parts),PurePosixPath('source/ai-worker/app')/member,
                                     'tested_release',checksum))
            elif field=='config_files':
                entries.append(Entry(release/source_folder/Path(*member.parts),PurePosixPath('source/config')/member,
                                     'tested_release',checksum))
    context = release/'build-context'
    for relative, checksum in manifest['build_context_files'].items():
        member = relative_member(relative)
        include = (relative.startswith(('backend/src/','backend/migrations/','docs/contracts/'))
                   or relative in ('backend/pyproject.toml','backend/uv.lock','backend/alembic.ini')
                   or relative.startswith('backend/scripts/') and member.name in PRODUCTION_SCRIPTS)
        if include:
            entries.append(Entry(context/Path(*member.parts),PurePosixPath('source')/member,'tested_release',checksum))
    # Hatchling README is generated below without old machine/test instructions.
    for name in ('pyproject.toml','uv.lock'):
        entries.append(Entry(root/'ai-worker'/name,PurePosixPath('source/ai-worker')/name,'working_tree_rebuild_source'))
    for name in PORTABLE_FILES:
        entries.append(Entry(portable/name,PurePosixPath('portable')/name,'portable_bootstrap'))
    for name in INFRA_FILES:
        entries.append(Entry(root/'infra'/name,PurePosixPath('source/infra')/name,'working_tree_rebuild_source'))
        entries.append(Entry(root/'infra'/name,PurePosixPath('portable/infra')/name,'working_tree_rebuild_source'))
    for name in FRONTEND_FILES:
        entries.append(Entry(root/'frontend'/name,PurePosixPath('source/frontend')/name,'working_tree_rebuild_source'))
    for path in tree_files(root/'frontend/src'):
        entries.append(Entry(path,PurePosixPath('source/frontend/src')/path.relative_to(root/'frontend/src').as_posix(),
                             'working_tree_rebuild_source'))
    for path in tree_files(root/'docs/handover'):
        entries.append(Entry(path,PurePosixPath('docs/handover')/path.relative_to(root/'docs/handover').as_posix(),
                             'handover_documentation'))
    entries.append(Entry(root/'requirement.txt',PurePosixPath('requirement.txt'),'verified_environment_inventory'))
    entries.append(Entry(root/'models/yolov10n.pt',PurePosixPath('portable/models/yolov10n.pt'),'owner_model',manifest['model_sha256']))
    return entries, manifest


def validate_entries(entries: list[Entry], root: Path) -> list[dict]:
    seen = set()
    records = []
    for entry in entries:
        destination = public_destination(entry.destination)
        if destination.as_posix().casefold() in seen:
            raise BundleError('Duplicate archive path')
        seen.add(destination.as_posix().casefold())
        path = regular_file(entry.source,root)
        checksum = digest(path)
        if entry.expected_hash is not None and checksum != entry.expected_hash:
            raise BundleError('Release checksum mismatch for '+destination.as_posix())
        try:
            scan_content(path)
        except BundleError as error:
            raise BundleError(str(error)+' in '+destination.as_posix()) from None
        records.append({'path':destination.as_posix(),'sha256':checksum,'bytes':path.stat().st_size,
                        'provenance':entry.provenance})
    return records


def dependency_inventory(destination: Path) -> dict:
    result = {'license_note':'UNKNOWN means no license value was supplied by the copied lock metadata. No legal conclusion is inferred.',
              'python':{},'frontend':[],'model':{'file':'portable/models/yolov10n.pt','license':'UNKNOWN','source':'owner-provided model'},
              'base_os_packages':'UNKNOWN: not enumerated from image layers'}
    for kind in ('backend','ai-worker'):
        lock = tomllib.loads((destination/f'source/{kind}/uv.lock').read_text(encoding='utf-8'))
        result['python'][kind] = [{'name':package['name'],'version':package['version'],
                                  'license':package.get('license','UNKNOWN'),'source':f'source/{kind}/uv.lock'}
                                 for package in lock.get('package',[])]
    lock = json.loads((destination/'source/frontend/package-lock.json').read_text(encoding='utf-8'))
    for location, package in lock.get('packages',{}).items():
        if location:
            result['frontend'].append({'package_path':location,'version':package.get('version','UNKNOWN'),
                                       'license':package.get('license','UNKNOWN'),'source':'source/frontend/package-lock.json'})
    image_pins = destination/'portable/image-pins.json'
    result['images'] = [{**image,'license':'UNKNOWN','source':'portable/image-pins.json'}
                        for image in json.loads(image_pins.read_text(encoding='utf-8')).get('images',[])] if image_pins.exists() else []
    return result


def build_bundle(release: Path, root: Path, portable: Path, destination: Path, image_archive: Path | None = None,
                 image_manifest: Path | None = None, frontend: Path | None = None,
                 frontend_manifest: Path | None = None, video_manifest: Path | None = None,
                 video_root: Path | None = None) -> dict:
    root = root.resolve()
    destination = destination.absolute()
    handover_root = (root/'handover').resolve()
    if (not handover_root.is_relative_to(root) or not destination.resolve().is_relative_to(handover_root)
            or destination.resolve()==handover_root):
        raise BundleError('Destination must be a new child directory under handover')
    archive_path = destination.with_suffix('.zip')
    if destination.exists() or archive_path.exists():
        raise BundleError('Destination or ZIP already exists. Existing artifacts are never overwritten or deleted.')
    entries, release_manifest = release_entries(release,root,portable)
    preset=portable/'preset-layout.json'
    if preset.exists():
        entries.append(Entry(preset,PurePosixPath('portable/preset-layout.json'),'owner_approved_camera_preset'))
    demo_import=portable/'import-demo-setup.ps1'
    if demo_import.exists():
        entries.append(Entry(demo_import,PurePosixPath('portable/import-demo-setup.ps1'),'owner_approved_camera_preset'))
    if video_manifest is not None:
        video_manifest=regular_file(video_manifest,root)
        video_records=json.loads(video_manifest.read_text(encoding='utf-8'))
        if not isinstance(video_records,list) or not video_records:
            raise BundleError('Explicit test video manifest is empty')
        for video in video_records:
            member=relative_member(video['relative'])
            if member.suffix.lower()!='.mp4' or not re.fullmatch('[a-f0-9]{64}',video.get('sha256','')):
                raise BundleError('Invalid owner-approved test video record')
            source=regular_file((video_root or root/'media')/Path(*member.parts),root)
            if source.stat().st_size!=video['bytes']:
                raise BundleError('Owner-approved test video size mismatch')
            entries.append(Entry(source,PurePosixPath('portable/videos')/member,'owner_approved_test_video',video['sha256']))
    if bool(frontend)!=bool(frontend_manifest):
        raise BundleError('Frontend override requires its SHA256 file manifest')
    frontend_record=None
    if frontend is not None:
        frontend_manifest=regular_file(frontend_manifest,root)
        override=json.loads(frontend_manifest.read_text(encoding='utf-8'))
        override=override.get('frontend_files',override.get('files',override))
        if not isinstance(override,dict) or not override or not all(isinstance(value,str) and re.fullmatch('[a-f0-9]{64}',value) for value in override.values()):
            raise BundleError('Frontend override manifest must map relative paths to SHA256')
        paths={path.relative_to(frontend).as_posix():path for path in tree_files(frontend)}
        if set(paths)!=set(override):
            raise BundleError('Frontend override files do not match the supplied manifest')
        entries=[entry for entry in entries if entry.destination.parts[:2]!=('portable','frontend')]
        entries.extend(Entry(paths[name],PurePosixPath('portable/frontend')/relative_member(name),'tested_frontend_override',checksum)
                       for name,checksum in override.items())
        frontend_record={'manifest_sha256':digest(frontend_manifest),'files':len(override)}
    records = validate_entries(entries,root)
    image_record = None
    if image_archive is not None and image_manifest is not None:
        raise BundleError('Choose a complete archive or split-image manifest')
    if image_manifest is not None:
        image_manifest=regular_file(image_manifest,root)
        split=json.loads(image_manifest.read_text(encoding='utf-8'))
        parts=split.get('parts',[])
        if (split.get('format')!='gzip-concatenated-binary-parts' or split.get('docker_export_exit_code')!=0
                or split.get('gzip_crc_verified') is not True or not parts):
            raise BundleError('Split image export is not complete and verified')
        for index,part in enumerate(parts,1):
            member=relative_member(part['name'])
            if (len(member.parts)!=1 or not member.name.endswith(f'.part{index:03d}')
                    or not re.fullmatch('[a-f0-9]{64}',part.get('sha256','')) or part.get('bytes',0)<=0):
                raise BundleError('Invalid split-image part record')
        if sum(part['bytes'] for part in parts)!=split.get('compressed_bytes'):
            raise BundleError('Split image byte total mismatch')
        image_record={'format':split['format'],'manifest_filename':image_manifest.name,
                      'manifest_sha256':digest(image_manifest),'manifest_bytes':image_manifest.stat().st_size,
                      'bytes':split['compressed_bytes'],'parts':parts,'included_in_zip':False}
    if image_archive is not None:
        image_archive = regular_file(image_archive,root)
        before = image_archive.stat()
        image_checksum = digest(image_archive)
        after = image_archive.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            raise BundleError('Image archive is still being written; wait for export completion')
        image_record = {'filename':image_archive.name,'bytes':after.st_size,'sha256':image_checksum,
                        'included_in_zip':False}
    destination.mkdir(parents=True)
    for entry, record in zip(entries,records,strict=True):
        target = destination/Path(*entry.destination.parts)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(entry.source,target)
        if digest(target)!=record['sha256']:
            raise BundleError('Source changed while packaging; incomplete artifacts are retained for review')
    inventory = dependency_inventory(destination)
    (destination/'LICENSE-INVENTORY.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    readme = '''# FA26AI42 — Bàn giao sang máy khác

Bản này chứa mã nguồn có chọn lọc, frontend đã build, model và công cụ khởi động Docker. Không chứa DB, tài khoản/mật khẩu thật, lịch sử ảnh/clip, video nguồn hoặc dữ liệu camera riêng của máy cũ.

1. Giải nén toàn bộ ZIP vào thư mục bất kỳ trên máy đích.
2. Đọc `portable/README.md` rồi chạy các lệnh tại đó từ chính thư mục `portable`.
3. `portable/setup.ps1` tạo môi trường riêng. `portable/start.ps1` khởi động theo Compose của bộ này.
4. File Docker images `.tar.gz` được bàn giao riêng để tránh sao chép hai lần. Dùng đúng tham số đường dẫn ảnh trong README portable. SHA256/size của archive có trong MANIFEST.json khi archive đã được cung cấp lúc đóng gói.
5. Tự chọn và copy video thử vào vị trí hướng dẫn, rồi thêm camera/ROI trên hệ thống mới. Dữ liệu camera và lịch sử máy cũ không được tự mang sang.

`source/` dùng khi cần xây dựng lại. Việc dựng sạch từ Internet trên một máy mới chưa được suy ra từ thử nghiệm local. Các image đã pin và frontend đã build là đường chạy chính của bộ bàn giao này.

`MANIFEST.json` ghi SHA256 từng file và nguồn xuất xứ. `LICENSE-INVENTORY.json` ghi versions và license có trong lock metadata, UNKNOWN khi chưa có dữ liệu. Model là file do chủ dự án cung cấp, custom CoordAttn có trong AI source.
'''
    if video_manifest is not None:
        readme=readme.replace('video nguồn hoặc dữ liệu camera riêng của máy cũ','dữ liệu camera có thông tin xác thực của máy cũ. Có video thử do chủ dự án chấp thuận, được đối chiếu hash riêng')
        readme=readme.replace('5. Tự chọn và copy video thử vào vị trí hướng dẫn, rồi thêm camera/ROI trên hệ thống mới. Dữ liệu camera và lịch sử máy cũ không được tự mang sang.',
            '5. Các video thử được duyệt nằm trong portable/videos. Nếu có preset-layout.json, đây là bản thiết lập tham khảo, chưa có công cụ import tự động được nghiệm thu. Fresh install vẫn có DB trống; thêm camera/ROI theo hướng dẫn hoặc thực hiện quy trình import được duyệt riêng. Không có lịch sử cảnh báo hoặc tài khoản cũ trong gói.')
    (destination/'README.md').write_text(readme,encoding='utf-8')
    (destination/'source/backend/README.md').write_text(
        '# FA26AI42 backend\n\nFastAPI backend cho bản bàn giao. Hướng dẫn triển khai tương đối với thư mục bộ bàn giao nằm tại `../../docs/handover/DEPLOYMENT_GUIDE.md`. Dependency được ghim trong pyproject.toml và uv.lock. Không dùng cấu hình hoặc tài khoản của máy cũ.\n',encoding='utf-8')
    (destination/'source/frontend/README.md').write_text(
        '# FA26AI42 frontend\n\nMã nguồn React/TypeScript và dependency được ghim trong package-lock.json. Môi trường đã dùng: Node.js 24 và npm 11.6.2. Từ thư mục `source/frontend`, chạy:\n\n```powershell\nnpm ci --ignore-scripts --no-audit --no-fund\nnpm run build\n```\n\n`.env.example` là mẫu công khai. Biến `VITE_*` được nhúng vào trình duyệt, không được chứa mật khẩu hoặc token bí mật. API được tích hợp qua `/api/v1`. Hướng dẫn chạy toàn hệ thống nằm tại `../../docs/handover/DEPLOYMENT_GUIDE.md`. Các image đã pin và frontend đã build là đường chạy chính; chưa xác nhận dựng sạch từ Internet trên máy khác.\n',encoding='utf-8')
    (destination/'portable/videos').mkdir(parents=True,exist_ok=True)
    (destination/'portable/videos/README.md').write_text(
        '# Video của máy đích\n\n'+('Có các video thử do chủ dự án duyệt, giữ nguyên đường dẫn tương đối trong manifest. Không chứa ảnh/clip bằng chứng lịch sử.\n' if video_manifest is not None else 'Copy video thử được phép sử dụng vào đây. Bộ bàn giao không chứa video hoặc bằng chứng của máy cũ.\n'),encoding='utf-8')
    for name in ('README.md','LICENSE-INVENTORY.json','portable/videos/README.md','source/backend/README.md','source/frontend/README.md'):
        path = destination/name
        records.append({'path':name,'sha256':digest(path),'bytes':path.stat().st_size,'provenance':'generated_handover_document'})
    manifest = {'schema_version':'1.0.0','created_at':datetime.now(UTC).isoformat(),'release_id':release_manifest['run'],
                'backend_image':release_manifest['backend_image'],'backend_image_id':release_manifest['backend_id'],
                'ai_image':release_manifest['ai_image'],'ai_image_id':release_manifest['ai_id'],
                'model_sha256':release_manifest['model_sha256'],'image_archive':image_record,
                'frontend_override':frontend_record,
                'contains_database_export':False,'contains_media_evidence':False,'contains_real_environment':False,
                'contains_owner_approved_test_videos':video_manifest is not None,'contains_optional_camera_preset':preset.exists(),
                'files':sorted(records,key=lambda item:item['path'])}
    (destination/'MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for path in tree_files(destination):
        public_destination(path.relative_to(destination).as_posix())
        scan_content(path)
    with ZipFile(archive_path,'x',compression=ZIP_DEFLATED,compresslevel=6) as archive:
        for path in tree_files(destination):
            member = PurePosixPath(destination.name)/path.relative_to(destination).as_posix()
            archive.write(path,member.as_posix())
    with ZipFile(archive_path) as archive:
        if archive.testzip() is not None:
            raise BundleError('ZIP integrity check failed')
    return {'status':'passed','release_id':release_manifest['run'],'folder':str(destination),'zip':str(archive_path),
            'zip_sha256':digest(archive_path),'zip_bytes':archive_path.stat().st_size,'files':len(records)+1,
            'image_archive_included':False,'secrets_scan':'passed','runtime_deployed_by_builder':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path,default=DEFAULT_RELEASE)
    parser.add_argument('--portable',type=Path,default=ROOT/'portable')
    parser.add_argument('--destination',type=Path)
    parser.add_argument('--image-archive',type=Path)
    parser.add_argument('--image-manifest',type=Path)
    parser.add_argument('--frontend',type=Path)
    parser.add_argument('--frontend-manifest',type=Path)
    parser.add_argument('--video-manifest',type=Path)
    parser.add_argument('--video-root',type=Path)
    arguments = parser.parse_args()
    destination = arguments.destination or ROOT/'handover'/('FA26AI42-20261129-'+arguments.release.name[:10])
    result = build_bundle(arguments.release,ROOT,arguments.portable,destination,arguments.image_archive,
                          arguments.image_manifest,arguments.frontend,arguments.frontend_manifest,arguments.video_manifest,arguments.video_root)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
