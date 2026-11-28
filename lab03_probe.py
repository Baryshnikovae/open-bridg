import importlib.util
import os
import sys
import threading
from pathlib import Path

ROOT = Path.home() / 'LabBridge'
ROOT.mkdir(exist_ok=True)
LOG = ROOT / 'lab03_probe.log'

def log(*args):
    msg = ' '.join(map(str, args))
    print(msg, flush=True)
    with LOG.open('a', encoding='utf-8') as f:
        f.write(msg + '\n')

def timeout():
    log('TIMEOUT: Python probe stopped; inspect SimInTech for dialogs.')
    os._exit(124)

def main():
    import comtypes.client as c
    p = next((Path(c.__file__).parent.parent / 'gen').glob('_BDC713D0*.py'))
    spec = importlib.util.spec_from_file_location('comtypes.gen.' + p.stem, p)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    b = p.read_bytes().replace(b"(['out'], c_longlong, 'ProjectId')", b"(['in'], c_longlong, 'ProjectId')")
    exec(compile(b, str(p), 'exec'), m.__dict__)
    log('CONNECTING')
    s = c.CreateObject('mmain.MVTU_Server', interface=m.IMVTU_Server)
    log('CONNECTED')
    template = next(Path(r'C:\SimInTech64\bin\Template').glob('*общего*.prt'))
    log('OPEN TEMPLATE', template)
    project = s.OpenTemplate(str(template))
    log('PROJECT', project)
    if project <= 0:
        raise RuntimeError('Cannot open template')
    names = ['Кусочно-постоянная функция', 'Запаздывание на период квантования', 'XOR', 'Ключ-3', 'Ступенька', 'Временной график', 'Константа']
    for i, name in enumerate(names):
        log('CREATING', name)
        block = s.CreateBlock(project, 0, 0, name)
        log('BLOCK', block)
        if block > 0:
            log('POSITION', s.SetBlockPosition(block, 100+i*120, 100, 60, 40, 0))
    target = ROOT / 'lab03_blocks.xprt'
    log('SAVING', target)
    s.SaveProjectXML(project, str(target))
    log('SAVED', target.is_file())

if __name__ == '__main__':
    LOG.write_text('', encoding='utf-8')
    timer = threading.Timer(40, timeout)
    timer.daemon = True
    timer.start()
    try:
        main()
    finally:
        timer.cancel()
