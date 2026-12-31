import hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
import truststore

REPOS = {
    'sam': ('facebook/sam2.1-hiera-tiny', 'de431c4043854a71d8101e17995dfe596bf101a5'),
    'depth': ('depth-anything/Depth-Anything-V2-Small-hf','5426e4f0f36572d16453bbda7a8389317b1bef99'),
    'dino': ('IDEA-Research/grounding-dino-tiny','a2bb814dd30d776dcf7e30523b00659f4f141c71')
}
POSE = '9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f'

def fetch(path, url, digest=None):
    path.parent.mkdir(exist_ok=True,parents=True)
    if path.exists() and (not digest or hashlib.sha256(path.read_bytes()).hexdigest()==digest):
        return
    temp = path.with_suffix('.tmp')
    h = hashlib.sha256()
    with requests.get(url, stream=True,timeout=90) as r:
        r.raise_for_status()
        with temp.open('wb') as f:
            for b in r.iter_content(262144):
                h.update(b)
                f.write(b)
    if digest and h.hexdigest()!=digest:
        raise ValueError(str(path))
    temp.replace(path)
    print(path,h.hexdigest(),flush=True)

def download(name):
    repo, rev = REPOS[name]
    api = requests.get(f'https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true',timeout=60)
    api.raise_for_status()
    for item in api.json()['siblings']:
        file = item['rfilename']
        if file in ['model.safetensors','vocab.txt'] or (file.endswith('.json') and 'video' not in file):
            fetch(Path('models')/name/file,f'https://huggingface.co/{repo}/resolve/{rev}/{file}',item.get('lfs',{}).get('sha256'))

if __name__=='__main__':
    truststore.inject_into_ssl()
    fetch(Path('models/pose.onnx'),'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/pose_estimation_mediapipe/pose_estimation_mediapipe_2023mar.onnx',POSE)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(download,REPOS))
