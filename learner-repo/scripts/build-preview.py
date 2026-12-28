from pathlib import Path
from shutil import copyfile

root = Path(__file__).resolve().parents[1]
source = root / 'app/src/main/resources/static/index.html'
html = source.read_text(encoding='utf-8')
html = html.replace('<script>', '<script>window.ONCALL_PREVIEW = true;</script>\n<script>', 1)
html = html.replace('<body>', '<body><div style="background:#e9efff;color:#243d87;text-align:center;padding:8px 14px;font:600 13px system-ui">Interactive preview · Orders are simulated in your browser</div>', 1)
html = html.replace('<div class="panel"><h2>Reference links</h2>', '<div class="panel" id="briefReferences"><h2>Reference links</h2>', 1)
html = html.replace("el('references').hidden=true;", "if(el('briefReferences'))el('briefReferences').hidden=true;el('references').hidden=true;", 1)
out = root / 'public'
out.mkdir(exist_ok=True)
(out / 'index.html').write_text(html, encoding='utf-8')
copyfile(source.with_name('practice.html'), out / 'practice.html')
print('Built public/index.html')
