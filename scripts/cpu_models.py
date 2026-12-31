"""Fetch only the optional M0.5 CPU checkpoints. Inference never calls this."""
from pathlib import Path

ROOT = Path('models/cpu-extra')
MODELS = {
    'dwpose': ('yzd-v/DWPose','1a7144101628d69ee7a3768d1ee3a094070dc388',
               'dw-ll_ucoco_384.onnx','724f4ff2439ed61afb86fb8a1951ec39c6220682803b4a8bd4f598cd913b1843'),
    'parsing': ('mattmdjaga/segformer_b2_clothes','584abc1e1d260e23c0fc627c5217a09b2b461046',
                'onnx/model.onnx','a93a8dac171b5c1fcc53632a8bfc180bfd9759ea69a3e207451bb07f76add54f'),
    'matting': ('Xenova/modnet','fa2fa546052fba4c08921230a26cc69a333fca12',
                'onnx/model.onnx','07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9'),
}


def install(name):
    from scripts.models import fetch
    repo,rev,file,sha = MODELS[name]
    url = f'https://huggingface.co/{repo}/resolve/{rev}/'
    fetch(ROOT/name/'model.onnx',url+file,sha)
    if name!='dwpose':
        for filename in ['config.json','preprocessor_config.json']:
            fetch(ROOT/name/filename,url+filename)


if __name__=='__main__':
    import truststore
    from concurrent.futures import ThreadPoolExecutor
    truststore.inject_into_ssl()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(install,MODELS))
