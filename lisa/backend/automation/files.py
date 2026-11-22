"""Sandbox-aware file intelligence: search, read, write, organize, dedupe."""

from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path

from backend.security.paths import PathAccessError, describe, is_sensitive, safe

TEXT_SUFFIXES = {
    '.txt', '.md', '.markdown', '.py', '.js', '.ts', '.tsx', '.jsx', '.json', '.yaml',
    '.yml', '.toml', '.ini', '.cfg', '.csv', '.log', '.html', '.css', '.xml', '.sql',
    '.ps1', '.cmd', '.bat', '.sh', '.java', '.c', '.cpp', '.h', '.cs', '.go', '.rs',
}
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', '.venv-runtime', '.pytest_cache', 'dist', 'build'}

CATEGORIES = {
    'Images': {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.svg', '.tif', '.tiff'},
    'Documents': {'.pdf', '.doc', '.docx', '.txt', '.md', '.rtf', '.odt'},
    'Spreadsheets': {'.xls', '.xlsx', '.csv', '.ods'},
    'Presentations': {'.ppt', '.pptx', '.odp'},
    'Audio': {'.mp3', '.wav', '.flac', '.m4a', '.aac', '.ogg'},
    'Video': {'.mp4', '.mkv', '.avi', '.mov', '.webm'},
    'Archives': {'.zip', '.7z', '.rar', '.tar', '.gz'},
    'Code': {'.py', '.js', '.ts', '.tsx', '.jsx', '.java', '.c', '.cpp', '.cs', '.go', '.rs', '.html', '.css'},
}


def _category(suffix: str) -> str:
    lowered = suffix.casefold()
    for name, suffixes in CATEGORIES.items():
        if lowered in suffixes:
            return name
    return 'Other'


def _collision_free(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(1, 500):
        candidate = path.with_name(f'{path.stem} ({index}){path.suffix}')
        if not candidate.exists():
            return candidate
    raise FileExistsError(path)


class SafeFiles:
    def __init__(self, policy) -> None:
        self.policy = policy

    @property
    def read_roots(self) -> list[Path]:
        return list(self.policy.read_roots)

    @property
    def write_roots(self) -> list[Path]:
        return list(self.policy.write_roots)

    def resolve_read(self, raw: str | Path, *, must_exist: bool = True) -> Path:
        return safe(raw, self.read_roots, must_exist=must_exist, label='File')

    def resolve_write(self, raw: str | Path) -> Path:
        return safe(raw, self.write_roots, label='Destination')

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------
    def list_dir(self, raw: str | Path) -> list[dict]:
        path = self.resolve_read(raw)
        if not path.is_dir():
            raise NotADirectoryError(path)
        items = []
        for entry in sorted(path.iterdir())[:300]:
            if is_sensitive(entry):
                continue
            items.append(
                {
                    'name': entry.name,
                    'path': str(entry),
                    'dir': entry.is_dir(),
                    'size': entry.stat().st_size if entry.is_file() else 0,
                }
            )
        return items

    def read_text(self, raw: str | Path, *, max_bytes: int = 200_000) -> str:
        path = self.resolve_read(raw)
        if not path.is_file():
            raise FileNotFoundError(path)
        data = path.read_bytes()[:max_bytes]
        return data.decode('utf-8', errors='replace')

    def read_document(self, raw: str | Path, *, max_chars: int = 20_000) -> dict:
        path = self.resolve_read(raw)
        suffix = path.suffix.casefold()
        note = ''
        text = ''
        if suffix in TEXT_SUFFIXES or suffix == '':
            text = self.read_text(path, max_bytes=max_chars * 4)
        elif suffix == '.pdf':
            try:
                from pypdf import PdfReader

                reader = PdfReader(str(path))
                pages = reader.pages[:50]
                text = '\n'.join((page.extract_text() or '') for page in pages)
                note = f'Read {len(pages)} page(s).'
            except ImportError:
                note = 'PDF reading needs the optional pypdf package.'
        elif suffix == '.docx':
            try:
                import docx

                document = docx.Document(str(path))
                text = '\n'.join(paragraph.text for paragraph in document.paragraphs)
                note = f'Read {len(document.paragraphs)} paragraph(s).'
            except ImportError:
                note = 'DOCX reading needs the optional python-docx package.'
        elif suffix in ('.xlsx', '.xlsm'):
            try:
                import openpyxl

                workbook = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
                blocks = []
                for sheet in workbook.worksheets[:10]:
                    rows = []
                    for index, row in enumerate(sheet.iter_rows(values_only=True)):
                        if index >= 40:
                            break
                        rows.append(', '.join('' if cell is None else str(cell) for cell in row))
                    blocks.append(f'Sheet {sheet.title}:\n' + '\n'.join(rows))
                text = '\n\n'.join(blocks)
                note = f'Read {len(workbook.worksheets)} sheet(s).'
            except ImportError:
                note = 'Spreadsheet reading needs the optional openpyxl package.'
        elif suffix == '.pptx':
            try:
                from pptx import Presentation

                presentation = Presentation(str(path))
                blocks = []
                for slide in presentation.slides[:60]:
                    pieces = [shape.text for shape in slide.shapes if hasattr(shape, 'text') and shape.text.strip()]
                    if pieces:
                        blocks.append('\n'.join(pieces))
                text = '\n\n---\n\n'.join(blocks)
                note = f'Read {len(presentation.slides)} slide(s).'
            except ImportError:
                note = 'PPTX reading needs the optional python-pptx package.'
        else:
            return {
                'path': str(path),
                'text': '',
                'note': f'Unsupported document type {suffix or "(none)"}.',
                'chars': 0,
            }
        cleaned = re.sub(r'\n{3,}', '\n\n', text).strip()
        return {
            'path': str(path),
            'text': cleaned[:max_chars],
            'note': note or 'Read as UTF-8 text.',
            'chars': len(cleaned),
        }

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def search(self, query: str, *, root: str | Path | None = None, limit: int = 40, content: bool = False) -> list[dict]:
        needle = str(query or '').strip().casefold()
        if not needle:
            return []
        roots = [self.resolve_read(root)] if root else [item for item in self.read_roots if Path(item).exists()]
        results: list[dict] = []
        pattern = None
        if content:
            try:
                pattern = re.compile(needle, re.I)
            except re.error:
                pattern = None
        for base in roots:
            if not base.is_dir():
                continue
            for current, dirs, files in os.walk(base):
                dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not name.startswith('.')][:80]
                for name in files[:1500]:
                    path = Path(current) / name
                    if is_sensitive(path):
                        continue
                    matched = needle in name.casefold()
                    snippet = ''
                    if not matched and pattern is not None and path.suffix.casefold() in TEXT_SUFFIXES:
                        try:
                            if path.stat().st_size <= 400_000:
                                haystack = path.read_text(encoding='utf-8', errors='replace')
                                found = pattern.search(haystack)
                                if found:
                                    start = max(0, found.start() - 60)
                                    snippet = haystack[start:found.end() + 120].replace('\n', ' ')
                                    matched = True
                        except OSError:
                            continue
                    if matched:
                        try:
                            stat = path.stat()
                        except OSError:
                            continue
                        results.append(
                            {
                                'path': str(path),
                                'name': name,
                                'size': stat.st_size,
                                'modified': stat.st_mtime,
                                'snippet': snippet,
                            }
                        )
                        if len(results) >= limit:
                            return results
        return results

    def recent_files(self, *, limit: int = 20, minutes: int = 180) -> list[dict]:
        cutoff = time.time() - minutes * 60
        found: list[dict] = []
        for base in [item for item in self.read_roots if Path(item).exists()]:
            for current, dirs, files in os.walk(base):
                dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not name.startswith('.')][:60]
                for name in files:
                    path = Path(current) / name
                    if is_sensitive(path):
                        continue
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    if stat.st_mtime >= cutoff:
                        found.append({'path': str(path), 'name': name, 'modified': stat.st_mtime, 'size': stat.st_size})
        found.sort(key=lambda item: item['modified'], reverse=True)
        return found[:limit]

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def write_text(self, raw: str | Path, content: str, *, overwrite: bool = False) -> dict:
        path = self.resolve_write(raw)
        if path.exists() and not overwrite:
            raise FileExistsError(f'{path} already exists; ask to overwrite explicitly.')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(content), encoding='utf-8')
        return {'path': str(path), 'bytes': len(str(content).encode('utf-8'))}

    def organize(self, folder: str | Path, *, dry_run: bool = False) -> dict:
        path = self.resolve_write(folder)
        if not path.is_dir():
            raise NotADirectoryError(path)
        moves: list[dict] = []
        for entry in sorted(path.iterdir()):
            if not entry.is_file() or entry.name.startswith('.') or is_sensitive(entry):
                continue
            target_dir = path / _category(entry.suffix)
            target = _collision_free(target_dir / entry.name)
            moves.append({'from': str(entry), 'to': str(target), 'category': target_dir.name})
            if not dry_run:
                target_dir.mkdir(exist_ok=True)
                entry.replace(target)
        return {'folder': str(path), 'moved': moves, 'dry_run': dry_run}

    def find_duplicates(self, folder: str | Path, *, limit: int = 40) -> list[list[dict]]:
        root = self.resolve_read(folder)
        by_size: dict[int, list[Path]] = {}
        for current, dirs, files in os.walk(root):
            dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not name.startswith('.')][:60]
            for name in files:
                path = Path(current) / name
                if is_sensitive(path):
                    continue
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                if size <= 0:
                    continue
                by_size.setdefault(size, []).append(path)
        groups: list[list[dict]] = []
        for size, paths in by_size.items():
            if len(paths) < 2:
                continue
            by_hash: dict[str, list[Path]] = {}
            for path in paths[:200]:
                digest = hashlib.sha256()
                try:
                    with path.open('rb') as handle:
                        for block in iter(lambda: handle.read(65536), b''):
                            digest.update(block)
                except OSError:
                    continue
                by_hash.setdefault(digest.hexdigest(), []).append(path)
            for digest, matches in by_hash.items():
                if len(matches) > 1:
                    groups.append([{'path': str(item), 'size': size, 'sha256': digest} for item in matches])
                    if len(groups) >= limit:
                        return groups
        return groups


def summarize_paths(paths: list[dict], limit: int = 15) -> str:
    lines = []
    for item in paths[:limit]:
        lines.append(f'- {describe(Path(item["path"]))}' + (f' — {item["snippet"][:100]}' if item.get('snippet') else ''))
    return '\n'.join(lines)


__all__ = ['PathAccessError', 'SafeFiles', 'summarize_paths']
