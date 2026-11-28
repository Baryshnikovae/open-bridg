import argparse
import importlib.util
import os
import sys
import threading
from pathlib import Path

ROOT = Path.home() / "LabBridge"
ROOT.mkdir(exist_ok=True)
LOG = ROOT / "lab03_build.log"

def log(*args):
    line = " ".join(map(str, args))
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)

def connect():
    import comtypes.client as c
    path = next((Path(c.__file__).parent.parent / "gen").glob("_BDC713D0*.py"))
    spec = importlib.util.spec_from_file_location("comtypes.gen." + path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    source = path.read_bytes().replace(
        b"(['out'], c_longlong, 'ProjectId')",
        b"(['in'], c_longlong, 'ProjectId')")
    exec(compile(source, str(path), "exec"), mod.__dict__)
    return c.CreateObject("mmain.MVTU_Server", interface=mod.IMVTU_Server)

def require_id(value, label):
    if not isinstance(value, int) or value <= 0:
        raise RuntimeError(f"{label}: invalid id {value!r}")
    return value

def matrix(values):
    return "[[" + " , ".join(map(str, values)) + "]]"

def expected_code(bits, r, polynomial):
    word = int(bits, 2) << r
    rem = word
    while rem.bit_length() >= polynomial.bit_length():
        rem ^= polynomial << (rem.bit_length() - polynomial.bit_length())
    return f"{word | rem:0{len(bits)+r}b}"

def build(s, bits, r, polynomial, run=False):
    n = len(bits) + r
    target = ROOT / f"lab03_encoder_{n}_{len(bits)}.xprt"
    template = next(Path(r"C:\SimInTech64\bin\Template").glob("*общего*.prt"))
    p = require_id(s.OpenTemplate(str(template)), "OpenTemplate")
    log("PROJECT", n, p, "EXPECTED", expected_code(bits, r, polynomial))
    blocks = {}
    wires = []
    def add(tag, cls, x, y, props=None, width=64, height=40):
        b = require_id(s.CreateBlock(p, 0, 0, cls), tag)
        blocks[tag] = b
        s.SetBlockPosition(b, x, y, width, height, 0)
        for name, value in (props or {}).items():
            result = s.SetBlockProp(b, name, value)
            log("PROP", tag, name, repr(s.GetBlockPropAsString(b, name)), "RESULT", result)
        if props:
            s.BlockAfterEdit(b)
        log("BLOCK", tag, b)
        return b
    def port(b, number, output):
        method = s.GetOutPort if output else s.GetInPort
        value = method(b, number)
        if not value:
            s.BlockAfterEdit(b)
            value = method(b, number)
        return require_id(value, f"PORT {b}:{number}")
    def wire(src, dst, index=0):
        a = port(blocks[src], 0, True)
        b = port(blocks[dst], index, False)
        w = require_id(s.CreateWire(p, 0, 0, 0, -1, a, b, 0),
                       f"WIRE {src}->{dst}:{index}")
        wires.append(w)
        log("WIRE", src, dst, index, w)
    try:
        log("ENDTIME", s.SetLayerProp(p, 0, "endtime", str(n+1)))
        data = [0] + [int(x) for x in bits] + [0]
        add("source", "Кусочно постоянная", 32, 48,
            {"t": matrix([1]*len(data)), "y": matrix(data)})
        add("step", "Ступенька", 32, 180, {"t": f"[{len(bits)+1}]", "y0": "[0]", "yk": "[1]"})
        add("zero", "Константа", 32, 288, {"a": "[0]"})
        add("feedback", "XOR", 160, 288)
        add("feedback_gate", "Ключ-3", 288, 288, {"k": "[0.5]"})
        for i in range(r):
            x = 450+i*210
            if i and (polynomial >> i) & 1:
                add(f"tap{i}", "XOR", x-100, 440)
            add(f"d{i}", "Запаздывание на период квантования", x, 440,
                {"tau": "[1]", "y0": "[0]", "u0": "[0]"})
        endx = 480+r*210
        add("output_key", "Ключ-3", endx, 48, {"k": "[0.5]"})
        add("input_plot", "Временной график", 160, 48)
        add("output_plot", "Временной график", endx+140, 48)
        wire("source", "input_plot")
        wire("source", "feedback", 0)
        wire(f"d{r-1}", "feedback", 1)
        wire("feedback", "feedback_gate", 0)
        wire("step", "feedback_gate", 1)
        wire("zero", "feedback_gate", 2)
        wire("feedback_gate", "d0")
        for i in range(1, r):
            if (polynomial >> i) & 1:
                wire(f"d{i-1}", f"tap{i}", 0)
                wire("feedback_gate", f"tap{i}", 1)
                wire(f"tap{i}", f"d{i}")
            else:
                wire(f"d{i-1}", f"d{i}")
        wire("source", "output_key", 0)
        wire("step", "output_key", 1)
        wire(f"d{r-1}", "output_key", 2)
        wire("output_key", "output_plot")
        for w in wires:
            s.NormalizeWire(w)
        s.RepaintEditor(p)
        s.SaveProjectXML(p, str(target))
        log("SAVED", target, target.exists(), "BLOCKS", len(blocks), "WIRES", len(wires))
        if run:
            log("START SIMULATION", n)
            s.ProjectStart(p)
            log("RUNTO", s.RunTo(p, float(n+1)))
            log("SIM TIME", s.GetProjectTime(p))
        return target
    except Exception:
        partial = target.with_name(target.stem + "_partial.xprt")
        try:
            s.SaveProjectXML(p, str(partial))
            log("PARTIAL", partial)
        except Exception as exc:
            log("PARTIAL SAVE FAILED", repr(exc))
        raise

def timeout():
    log("TIMEOUT: probe stopped; check SimInTech for dialogs")
    os._exit(124)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", choices=["7", "15", "both"], default="7")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    LOG.write_text("", encoding="utf-8")
    timer = threading.Timer(70, timeout)
    timer.daemon = True
    timer.start()
    try:
        s = connect()
        log("CONNECTED")
        if args.code in ("7", "both"):
            build(s, "1011", 3, 0b1101, args.run)
        if args.code in ("15", "both"):
            build(s, "10101101010", 4, 0b10011, args.run)
        log("DONE")
    finally:
        timer.cancel()
