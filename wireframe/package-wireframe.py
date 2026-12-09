"""Assemble the existing local-only prototype into a double-clickable HTML file."""
from pathlib import Path
root = Path(__file__).resolve().parent
html = (root / 'index.html').read_text()
html = html.replace('<link rel="stylesheet" href="styles.css">', '<style>\n' + (root / 'styles.css').read_text() + '\n</style>')
for filename in ('seed.js', 'scope.js', 'app.js'):
    source = (root / filename).read_text().replace('</script', '<\\/script')
    html = html.replace(f'<script src="{filename}"></script>', '<script>\n' + source + '\n</script>')
(root / 'AgentOps-Wireframe.html').write_text(html)
print('Packaged AgentOps-Wireframe.html with all CSS, demo data and JavaScript inline.')
