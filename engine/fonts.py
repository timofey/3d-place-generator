"""Bold font for signs (Latin + Cyrillic).  Set $SIGN_FONT to use another one, for example for other scripts."""
import os, shutil, subprocess, sys
CANDIDATES = [os.environ.get('SIGN_FONT', ''), '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/liberation/LiberationSans-Bold.ttf', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf', '/usr/share/fonts/noto/NotoSans-Bold.ttf', '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf',
    '/System/Library/Fonts/Supplemental/Arial Bold.ttf', '/Library/Fonts/Arial Bold.ttf', 'C:/Windows/Fonts/arialbd.ttf']
FONT = next((p for p in CANDIDATES if p and os.path.exists(p)), None)
if not FONT and shutil.which('fc-match'): FONT = subprocess.run(['fc-match', '-f', '%{file}', 'sans:bold'], capture_output=True, text=True).stdout or None
if not FONT: sys.exit('No bold font found. Install DejaVu Sans or set SIGN_FONT=/path/to/font.ttf')
