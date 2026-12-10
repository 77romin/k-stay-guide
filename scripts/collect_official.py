#!/usr/bin/env python3
"""Bounded official-source snapshotter. No credentials, execution of page JS, or API keys.

Run from the repository root. Originals are git-ignored. The manifest is the
authority for reuse; downloaded does NOT mean approved for RAG.
"""
import csv
import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, quote, urlencode
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/collection'
RAW = ROOT / 'data/raw/official'
AGENT = 'KStayResearchBot/0.1 (public official visa document research)'


class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self.text = []; self.a = None; self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style'): self.skip += 1
        if tag == 'a': self.a = [a.get('href', ''), '', a]
        if tag in ('p', 'div', 'tr', 'h1', 'h2', 'h3', 'li', 'br'): self.text.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style'): self.skip = max(0, self.skip - 1)
        if tag == 'a' and self.a:
            self.links.append(self.a); self.a = None

    def handle_data(self, text):
        if not self.skip: self.text.append(text)
        if self.a: self.a[1] += text


def decode(b):
    for encoding in ('utf-8', 'cp949'):
        try: return b.decode(encoding)
        except UnicodeDecodeError: pass
    return b.decode('utf-8', 'replace')


def fetch(url, stem, referer=None, form=None):
    headers = RAW / (stem + '.headers.txt'); body = RAW / (stem + '.response')
    cmd = ['curl', '-sS', '-L', '--max-redirs', '5', '--connect-timeout', '15',
           '--max-time', '55', '--max-filesize', '80000000', '-A', AGENT,
           '-b', str(RAW / 'session-cookies.txt'), '-c', str(RAW / 'session-cookies.txt'),
           '-D', str(headers), '-o', str(body), '-w', '%{http_code}\n%{url_effective}', quote(url, safe=':/?&=%+#'),]
    if referer: cmd += ['-e', referer]
    if form: cmd += ['--data', urlencode(form)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    parts = p.stdout.strip().split('\n')
    return body, headers, int(parts[0]) if parts and parts[0].isdigit() else 0, parts[-1] if parts else url, p.stderr.strip()


def kind(b):
    if b.startswith(b'%PDF-'): return 'pdf'
    if b.startswith(bytes.fromhex('d0cf11e0a1b11ae1')): return 'hwp'
    if b.startswith(b'PK\x03\x04'): return 'zip'
    t = b[:2000].lower()
    if b'<html' in t or b'<!doctype html' in t: return 'html'
    if b'<?xml' in t: return 'xml'
    if b.lstrip()[:1] in (b'{', b'['): return 'json'
    return 'bin'


def run():
    OUT.mkdir(parents=True, exist_ok=True); RAW.mkdir(parents=True, exist_ok=True)
    seeds = json.loads((OUT / 'seeds.json').read_text())
    manifest = OUT / 'manifest.json'
    records = json.loads(manifest.read_text()) if '--resume' in sys.argv and manifest.exists() else []
    def request_key(seed, url): return url + json.dumps(seed.get('post_form', {}), sort_keys=True)
    robots = {}; seen = {request_key(r, r['url']) for r in records}; hashes = {r['sha256']: r['id'] for r in records if r.get('sha256')}

    def collect(seed, url, label, parent=None, attachment=False):
        key = request_key(seed, url)
        if key in seen and '--retry-failed' not in sys.argv: return
        if key in seen:
            previous = next(r for r in records if request_key(r, r['url']) == key)
            if previous['status'] not in ('fetch_failed', 'error_page', 'attachment_returned_html', 'http_error'): return
            records.remove(previous)
        seen.add(key)
        host = urlsplit(url).netloc
        if not host.endswith(('.go.kr', '.or.kr')) and host != 'www.gov.kr': return
        if host not in robots:
            origin = urlsplit(url).scheme + '://' + host
            b, h, status, final, error = fetch(origin + '/robots.txt', 'robots-' + host)
            rp = None
            if status == 200 and b.exists() and kind(b.read_bytes()) not in ('html', 'bin'):
                rp = RobotFileParser(); rp.parse(decode(b.read_bytes()).splitlines())
            elif status == 200 and b.exists() and 'user-agent:' in decode(b.read_bytes()).lower():
                rp = RobotFileParser(); rp.parse(decode(b.read_bytes()).splitlines())
            robots[host] = rp
        ident = seed['id'] if parent is None else seed['id'] + '-' + hashlib.sha256(url.encode()).hexdigest()[:10]
        r = {**seed, 'id': ident, 'title': label, 'url': url, 'parent_id': parent,
             'collected_at': datetime.now(timezone.utc).isoformat(), 'status': 'pending',
             'rag_allowed': False, 'external_model_allowed': False,
             'conversion_allowed': False, 'effective_date': None, 'published_date': None,
             'version_status': 'needs_review', 'is_attachment': attachment}
        records.append(r)
        rp = robots[host]
        if rp and not rp.can_fetch(AGENT, url):
            r['status'] = 'robots_disallowed'; return
        time.sleep(0.6)
        bpath, hpath, status, final, error = fetch(url, ident, seed.get('discovered_from') or (seed['url'] if parent else None), seed.get('post_form'))
        r.update(http_status=status, final_url=final, headers_file=str(hpath.relative_to(ROOT)))
        if error: r['fetch_error'] = error
        if not bpath.exists(): r['status'] = 'fetch_failed'; return
        b = bpath.read_bytes(); typ = kind(b)
        name = ident + '.' + typ
        path = RAW / name; bpath.replace(path)
        r.update(file=str(path.relative_to(ROOT)), format=typ, size_bytes=len(b), sha256=hashlib.sha256(b).hexdigest())
        r['status'] = 'downloaded' if status == 200 and b else 'http_error'
        if r['sha256'] in hashes: r['duplicate_of'] = hashes[r['sha256']]
        else: hashes[r['sha256']] = ident
        print(ident, status, typ, len(b), flush=True)
        if typ != 'html' or status != 200: return
        page = Page(); page.feed(decode(b)); text = ''.join(page.text)
        if any(x in text for x in ('요청하신 페이지를 찾을 수', '비정상적인 접근', '접근이 차단', 'Access Denied', 'Request Rejected', '현재 사용자가 많거나 인터넷망')):
            r['status'] = 'error_page'; return
        if attachment:
            r['status'] = 'attachment_returned_html'; return
        for pattern in (r'제\s*4\s*유형', r'공공누리\s*4유형'):
            if re.search(pattern, text):
                r['license'] = 'KOGL-4'; r['license_evidence_url'] = url
        # Do not infer a license from footer links containing all four types.
        dates = re.findall(r'(?:작성일|수정일|등록일)\s*[:：]?\s*(20\d{2}[.\-/]\d{1,2}[.\-/]\d{1,2})', text)
        if dates: r['page_date_candidates'] = dates
        r['discovered_links'] = []
        for href, title, attrs in page.links:
            title = re.sub(r'\s+', ' ', title).strip()
            target = urljoin(final, href)
            isfile = bool(re.search(r'\.(pdf|hwp|hwpx|docx|xlsx|zip)(?:$|[?#])|/download\.do|fileDown|fileDownload|downloadFile', href, re.I))
            fdown = re.search(r"f_down\('([^']+)'\)", href)
            hikorea = re.search(r"fnNewFileDownLoad\(([^)]+)\)", attrs.get('onclick', ''))
            if fdown:
                target = urljoin(final, fdown.group(1))
                r['discovered_links'].append({'title': title, 'href': target, 'status': 'resolved_public_download'})
                collect(seed, target, title, ident, True)
            elif hikorea:
                values = re.findall(r"'([^']*)'", hikorea.group(1))
                names = ['spec', 'dir', 'apndFileNm', 'oriFileNm', 'NTCCTT_SEQ', 'BBS_SEQ', 'BBS_GB_CD', 'APND_SEQ', 'BBS_SKIN']
                target = urljoin(final, '/fileNewExistsChkAjax.pt') + '?' + urlencode(dict(zip(names, values)))
                r['discovered_links'].append({'title': title, 'href': target, 'status': 'resolved_public_download'})
                collect(seed, target, title, ident, True)
            elif href.startswith('javascript:') or 'fn_' in href:
                r['discovered_links'].append({'title': title, 'href': href, 'attributes': attrs, 'status': 'javascript_requires_resolution'})
            elif isfile and title and seed['topic'] != 'license_evidence' and urlsplit(target).netloc.endswith(('.go.kr', '.or.kr')):
                r['discovered_links'].append({'title': title, 'href': target, 'status': 'attachment_discovered'})
                collect(seed, target, title, ident, True)

    for seed in seeds:
        collect(seed, seed['url'], seed['title'])
        (OUT / 'manifest.json').write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n')
    keys = ['id', 'title', 'publisher', 'topic', 'jurisdiction', 'language', 'url', 'final_url', 'file', 'format', 'http_status', 'status', 'size_bytes', 'sha256', 'license', 'version_status', 'effective_date', 'collected_at', 'parent_id', 'rag_allowed', 'conversion_allowed', 'external_model_allowed']
    with (OUT / 'manifest.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, keys, extrasaction='ignore'); w.writeheader(); w.writerows(records)
    print('RECORDS', len(records), flush=True)


if __name__ == '__main__': run()
