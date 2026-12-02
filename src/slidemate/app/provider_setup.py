"""One-time administrator setup. Credentials never travel through a browser or argv."""
import getpass
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit

from slidemate.paths import PROJECT_ROOT
from .config import WEB_ROOT

DEFAULT_CONFIG = Path.home() / '.config/slidemate/config.json'
DEFAULT_BASE = 'https://hpc-api.westlake.edu.cn/v1'
DEFAULT_MODEL = 'deepseek-flash'


def save_provider_config(path, *, base_url, model, kind, key, allow_empty=False):
    path = Path(path).expanduser()
    if path.is_symlink():
        raise ValueError('Choose a regular private configuration file, not a symlink.')
    path = path.resolve()
    if path.is_relative_to(PROJECT_ROOT.resolve()) or path.is_relative_to(WEB_ROOT.resolve()):
        raise ValueError('Store the provider configuration outside the repository and web root.')
    parsed = urlsplit(base_url)
    if (parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1'))
            or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError('Use an HTTPS API base URL, or HTTP on loopback for local testing.')
    if kind not in ('openai_compat', 'responses') or not isinstance(model, str) or not model.strip() or len(model) > 300:
        raise ValueError('Choose a supported API kind and model.')
    if not isinstance(key, str) or (not key and not allow_empty) or len(key) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in key):
        raise ValueError('Enter a valid server API key without whitespace.')
    data = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError('The private configuration must contain a JSON object.')
    data.update(PPT_AI_MODE='operator', SLIDEMATE_APP_API_KIND=kind,
                OPENAI_API_BASE=base_url.rstrip('/'), OPENAI_MODEL=model.strip(), OPENAI_API_KEY=key)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            os.chmod(temporary, 0o600)
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return path


def configure(args):
    key = os.environ.get(args.key_env, '') if args.key_env else getpass.getpass('Server API key (hidden): ')
    path = save_provider_config(args.config, base_url=args.base_url, model=args.model, kind=args.kind, key=key)
    print(f'Saved the shared server provider to {path}. Restart SlideMate to apply it.')
    return 0
