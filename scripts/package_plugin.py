from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

source = Path('dist/com.alebialowas.edendeck.sdPlugin')
with ZipFile('dist/EdenDeck.streamDeckPlugin', 'w', ZIP_DEFLATED) as archive:
    for path in sorted(source.rglob('*')):
        if path.is_file():
            archive.write(path, str(Path(source.name) / path.relative_to(source)))
