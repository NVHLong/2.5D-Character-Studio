"""Install the optional CPU pose checkpoint without changing the main models."""
from pathlib import Path
import truststore
from scripts.models import fetch

REV = '0c30b6534bb621af0162b481176742577264e36e'
SHA = 'f7bad8ed09eeeb2a7de6b38faaa8a88d07838e23e9c06a2a782099bca7467cb9'
ROOT = Path('models/vitpose')
if __name__=='__main__':
    truststore.inject_into_ssl()
    for name in ('config.json','preprocessor_config.json','README.md','model.safetensors'):
        fetch(ROOT/name, f'https://huggingface.co/usyd-community/vitpose-plus-small/resolve/{REV}/{name}',
              SHA if name=='model.safetensors' else None)
