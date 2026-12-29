"""Run every test in this repo, build the files for the flight FPGA and its fallback, and look for private things in what would be published.

    python check.py [--strict] [--addresses] [FOLDER or FILE ...]

Needs Python, git and a clone of the repo. The C tests need a C compiler, those of the web pages Node.js, three of the studies
numpy, the FPGA parts the open-source tools (yosys, nextpnr, icestorm). What cannot run here is listed as skipped; with
--strict it counts as failed.
--addresses reruns selected C tests under AddressSanitizer, which detects some out-of-bounds reads and writes but cannot catch every
invalid access. Tests on a computer show nothing about a real board, radio or balloon. The search for private things knows forms, such as
keys and positions. It cannot know names, places or prices, so read what you publish."""
import argparse
import hashlib
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "ground"))
from beacon import FIX, decode
from seal import found as seal_keys

BOARDS = "firmware/boards/icebreaker/build.sh", "firmware/boards/upduino/build.sh"
PROOFS = "firmware/timestamp/formal/prove.py"
ALLOWED = {("ground/test_inbox.py", "a modem number"): "the maker's own example"}  # false alarms of the search

# What must never be in a public repo. A report gives the file, the line and the kind, not the text that was found.
PRIVATE = {
    "a home folder": r"(?i:\b[a-z](?::|%3A)[\\/]+users[\\/]+\w|(?<![\w.])/(?:mnt/|cygdrive/)?[a-z]/users/\w)"  # the ways to write one on Windows
                     r"|[\\/]Users[\\/]+\w|-Users-\w|(?<![\w.])(?:-[ILF])?/home/\w|\\home\\+\w",
    "a network address": r"(?<![\d.])(?!127\.|\d(?:\.\d){3}(?!\d))\d{1,3}(?:\.\d{1,3}){3}(?![\d.]*\d)"  # 4.1.1.7 is a section of a datasheet
                         r"|\b(?:[0-9a-fA-F]{1,4}:){5,7}[0-9a-fA-F]{1,4}\b|\b(?:[0-9A-F]{2}-){5}[0-9A-F]{2}\b"
                         r"|(?i:(?<![\w:])(?:f[cde][0-9a-f]{2}|[23][0-9a-f]{3})(?::[0-9a-f]{1,4}){0,6}::[0-9a-f])"
                         r"|\b[\w-]+\.(?:ts\.net|local|lan|internal)\b(?!\()",
    "an e-mail address": r"(?<![\w.+-])(?!noreply@|git@)[\w.+-]+@(?!example\.|users\.noreply\.)(?:[\w-]+\.)+(?:[a-z]{2,}|[A-Z]{2,})\b",
    "a phone number": r"(?<![\w.+-])(?:(?:\+?1[ .-])?(?:\(\d{3}\) ?|\d{3}[ .-])\d{3}[ .-]\d{4}|\+1\d{10})(?![\w-])",
    "a key": r"-----BEGIN [A-Z ]*PRIVATE KEY|\bgh[a-z]_\w{30}|github_pat_\w{20}|\bsk[-_][\w-]{20}|\bxox[a-z]-[\w-]{10}|\bAKIA[0-9A-Z]{16}|\bAIza[\w-]{30}"
             r"|\bhf_\w{30}|\beyJ[\w-]{15,}\.eyJ|hooks\.slack\.com/services/\w|discord(?:app)?\.com/api/webhooks/\d"
             r"|\bASIA[0-9A-Z]{16}|\b\d{8,10}:AA[\w-]{33}|\btskey-\w+-\w{10}|\bxapp-\d-\w{10}|\bglpat-[\w-]{20}|\bnpm_\w{36}|\bpypi-\w{20}|\brk_live_\w{20}"
             r"|(?i:(?:token|secret|password|(?:api|access|secret|private)[_-]?key)\W{1,5}[\"'](?![A-Z_]+[\"'])[^\"'\s]{12,}[\"'])"  # not a name in capitals
             r"|(?m:^\s*(?:export )?[A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|KEY)=[^\s\"'$<(]{12})",
    "a modem number": r"\b300[24]3[34]\d{9}\b",  # the first digits of the satellite modems' numbers
    "a position": r"\d{2}°\s?\d{1,2}(?:\.\d+)?['′]|google\.[a-z.]+/maps|maps\.app\.goo\.gl|maps\.apple\.com|GPSLatitude\W{1,3}\d"
                  r"|\b(?:1[89]|[2-7]\d)\d\d\.\d+,N,(?:0[6-9]|1[0-7])\d{3}\.\d+,W",  # the last one is how a GPS receiver writes it
}
NUMBER = r"(-?\d{1,3}\.\d{3,}|-?\d(?:_?\d){8,9})"  # of degrees, or of 1e-7 degrees
PAIR = re.compile(rf"(?=(?<![\d.]){NUMBER}(?:\D|(?<=[A-Za-z_])\d){{0,40}}?{NUMBER}(?![\d.]))")
PHOTO_WITH_PLACE = b"\x88\x25\x00\x04\x00\x00\x00\x01", b"\x25\x88\x04\x00\x01\x00\x00\x00"  # the GPS entry in a photo's Exif data


def git(*command):
    if not shutil.which("git"):
        return None
    p = subprocess.run(["git", *command], cwd=ROOT, capture_output=True)
    return p.stdout if p.returncode == 0 else None


def files():
    """Files that git knows and new ones that it does not ignore: all that could be published."""
    names = git("ls-files", "-coz", "--exclude-standard")
    if names is None:
        sys.exit("needs git and a clone of the repo")
    return sorted(n for n in set(os.fsdecode(names).split("\0")) if n and ((ROOT / n).is_file() or (ROOT / n).is_symlink()))


def content(name):
    """What git publishes of it. Of a link that is the path to which it leads."""
    path = ROOT / name
    return os.fsencode(os.readlink(path)) if path.is_symlink() else path.read_bytes()


def new_commits():
    """The addresses and the message of each commit that is on no server yet."""
    log = git("log", "--format=%h%n%ae%n%ce%n%B%x00", "HEAD", "--not", "--remotes") or b""
    return {f"commit {c.split()[0].decode()}": c.strip() for c in log.split(b"\0") if c.strip()}


def new_versions():
    """Each version of a file in the commits that are on no server yet. A push publishes also what a later commit removed."""
    objects = (git("rev-list", "--objects", "HEAD", "--not", "--remotes") or b"").decode("utf-8", "replace").splitlines()
    named = (line.partition(" ") for line in objects)
    return {f"{name} in {sha[:7]}": raw for sha, _, name in named if name and (raw := git("cat-file", "blob", sha)) is not None}


def in_us(lat, lon):
    return 18 <= lat <= 72 and -180 <= lon <= -65  # with Alaska and Hawaii


def places(text):
    """The lines with a position inside the United States: as two numbers, or inside one of our beacons."""
    text = re.sub(r"(?<=\bW) ?(?=\d+\.\d{3,})|(?<![\d.])(?=\d+\.\d{3,} ?°? ?W(?:est)?\b)|−(?=\d)", "-", text)
    for m in PAIR.finditer(text):
        a, b = (float(v) / (1 if "." in v else 1e7) for v in m.groups())
        if in_us(a, b) or in_us(b, a):
            yield text.count("\n", 0, m.start()) + 1
    for m in re.finditer(r"[0-9a-fA-F]{90,}", text):
        if beacon_place(bytes.fromhex(m[0][: len(m[0]) // 2 * 2])):
            yield text.count("\n", 0, m.start()) + 1


def beacon_place(raw):
    return b"\xa5\x5b" in raw and any(b.valid & FIX and in_us(b.lat_e7 / 1e7, b.lon_e7 / 1e7) for b in decode(raw)[0])


def private(raw):
    """The (line, kind) of everything private in one file."""
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")
    found = {(text.count("\n", 0, m.start()) + 1, kind) for kind, pattern in PRIVATE.items() for m in re.finditer(pattern, text)}
    found |= {(line, "a position") for line in places(text)}
    found |= {(text.count("\n", 0, at) + 1, "the key of a seal") for at, _ in seal_keys(text)}     # its form and its CRC
    at = raw.find(b"\xa5\x5b") if beacon_place(raw) else min((raw.find(p) for p in PHOTO_WITH_PLACE if p in raw), default=-1)
    if at >= 0:
        found.add((raw.count(b"\n", 0, at) + 1, "a position"))
    return sorted(found)


def stop(p):
    """End the process and what it started. A child in a session of its own lives on, and on Windows one whose parent has ended."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):  # nothing is left (macOS gives the second one)
            pass
    p.wait()


def run(command, folder, limit, more={}):
    """The exit code (None: stopped at the time limit) and all that was printed. `more` is added to the environment."""
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    # A git hook sets GIT_DIR, and then a test that uses git would change the real repo. PYTHONOPTIMIZE switches every assert off.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHONOPTIMIZE"))}
    env |= {"NO_COLOR": "1", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", **more}  # unbuffered: the result has to come last
    with tempfile.TemporaryFile() as out:  # not a pipe: a child that is left behind would keep it open and us waiting
        p = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env, **group)
        try:
            code = p.wait(limit)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            stop(p)
        out.seek(0)
        return code, out.read().decode("utf-8", "replace").replace("\r\n", "\n")


def address_checker(folder):
    """What has to be in the environment so that AddressSanitizer can stop some out-of-bounds reads and writes, or None if it does not
    work here. Compilers of our own come first on the path. They call the real ones with two options more. The checker has to be loaded
    before the C code is, so it comes with Python, and Python has to take memory for each variable alone."""
    script = '#!/bin/sh\nunset LD_PRELOAD DYLD_INSERT_LIBRARIES\nexec %s -g -fsanitize=address "$@"\n'
    for name in "cc", "c++":
        if real := shutil.which(name):
            (folder / name).write_text(script % shlex.quote(real))
            (folder / name).chmod(0o755)
    env = {"PATH": os.pathsep.join(filter(None, (str(folder), os.environ.get("PATH", "")))), "PYTHONMALLOC": "malloc",
           # Python does not give everything back at its end, and a test may load two versions of the same program.
           "ASAN_OPTIONS": "detect_leaks=0:detect_odr_violation=0:strip_env=0"}
    for library, loads in ("libasan.so", "LD_PRELOAD"), ("libclang_rt.asan_osx_dynamic.dylib", "DYLD_INSERT_LIBRARIES"):
        at = run(["cc", f"-print-file-name={library}"], folder, 60)[1].strip() if shutil.which("cc") else ""
        if os.path.isabs(at) and os.path.exists(at):
            env[loads] = at
    (folder / "try.c").write_text("char f(const char *p, int i) { return p[i]; }\n")
    (folder / "try.py").write_text("import ctypes, subprocess, sys\n"
                                   "subprocess.run(['cc', '-shared', '-fPIC', 'try.c', '-o', 'try.so'], check=True)\n"
                                   "ctypes.CDLL('./try.so').f(ctypes.create_string_buffer(45), int(sys.argv[1]))\n")
    inside, outside = (run([sys.executable, "try.py", i], folder, 60, env) for i in ("44", "45"))
    return env if inside[0] == 0 and outside[0] and "heap-buffer-overflow" in outside[1] else None


def tool(path):
    """What this test cannot do without, if it is not Python alone."""
    source = path.read_text(encoding="utf-8-sig", errors="replace")
    return "yosys" if path.name == "prove.py" else "cc" if re.search(r"(?<!which\()[\"']cc[\"']|\bimport rig\b|\bfrom rig\b", source) else None


def test(path, limit, more={}):
    """Run one file. Returns passed, partly, failed or skipped, a few words, and what it printed."""
    needs = tool(path)
    if needs and not shutil.which(needs):
        return "skipped", f"no {needs}", ""
    if more is None:
        return "skipped", "the address checker does not work here", ""
    cases = re.search(r"^(import|from) .*\bunittest\b", path.read_text(encoding="utf-8-sig", errors="replace"), re.M)
    code, out = run([sys.executable, *(["-m", "unittest", "-v", path.stem] if cases else [path.name])], path.parent, limit, more)
    if code is None:
        return "failed", f"stopped after {limit} s", out
    if not cases:
        last = (out.strip().splitlines() or ["no result"])[-1]
        good = code == 0 and re.match(r"PASS(: |$)", last) and "FAIL" not in out
        return ("passed", last, out) if good else ("failed", f"{last} (exit code {code})", out)
    end = re.search(r"^Ran (\d+) tests? in .*\s+(OK|FAILED|NO TESTS RAN)\b(?:.*\bskipped=(\d+))?.*\s*\Z", out, re.M)
    if not end:
        return "failed", f"no result (exit code {code})", out
    count, word, skipped = int(end[1]), end[2], int(end[3] or 0)
    if "Failed to import test module" in out and "No module named 'numpy'" in out:
        return "skipped", "no numpy", out
    if word == "FAILED":
        return "failed", "FAILED", out
    if not count and not skipped:
        return "failed", "no test ran", out
    if code:
        return "failed", f"exit code {code}", out
    why = (re.findall(r"\.\.\. skipped (['\"])(.*)\1$", out, re.M) or [("", "it does not say why")])[0][1]
    if skipped >= count:
        return "skipped", why, out
    ran = f"{count - skipped} test{'s' * (count - skipped != 1)}"
    if known := re.search(r"expected failures=(\d+)", out):
        ran += f", {known[1]} of them known to fail"
    return ("partly", f"{ran}, {skipped} skipped: {why}", out) if skipped else ("passed", ran, out)


def flight_file(path, limit):
    """Build what is loaded into the flight FPGA. The same tools on the same kind of computer give the same file: compare the SHA-256."""
    tools = "yosys", "yosys-abc", "nextpnr-ice40", "icetime", "icepack", "iceunpack", "icebox_vlog", "sh"
    missing = [t for t in tools if not shutil.which(t)]
    if missing:
        return "skipped", f"no {missing[0]}", ""
    made = path.parent / "build" / "flight.bin"
    shutil.rmtree(made.parent, ignore_errors=True)  # nothing of an older build may be taken for this one
    code, out = run(["sh", path.name], path.parent, limit)
    speeds = [float(v) for v in re.findall(r"Max frequency.*?([\d.]+) MHz", out)]
    if code or code is None or "FAIL" in out or not speeds or not made.exists():
        return "failed", f"stopped after {limit} s" if code is None else f"exit code {code}", out
    versions = [subprocess.run([t, v], capture_output=True, text=True) for t, v in (("yosys", "-V"), ("nextpnr-ice40", "--version"))]
    names = "; ".join(" ".join((v.stdout + v.stderr).split()) for v in versions)
    return "passed", f"slowest estimate {min(speeds)} MHz, it runs at 12 MHz\n    SHA-256 {hashlib.sha256(made.read_bytes()).hexdigest()}\n    {names}", out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("path", nargs="*", help="run only the tests in these folders or files")
    a.add_argument("--strict", action="store_true", help="a test that cannot run here counts as failed")
    a.add_argument("--addresses", action="store_true", help="only selected C tests, with AddressSanitizer checking for some out-of-bounds accesses")
    a.add_argument("--limit", type=int, default=900, help="seconds for one test file (default 900: the proofs are the longest)")
    a = a.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    jobs = [n for n in files() if re.fullmatch(r"(.*/)?test_[^/]*\.py", n) or n in (PROOFS, *BOARDS)]
    if a.path:
        chosen = {p: [n for n in jobs if (ROOT / n).is_relative_to(pathlib.Path(p).resolve())] for p in a.path}
        for p, found in chosen.items():
            if not found:
                sys.exit(f"no test in {p}")
        jobs = sorted({n for found in chosen.values() for n in found})
    how = {}
    if a.addresses:
        # test_check.py has no C of its own, and it tries this very thing with tools that are missing or broken
        left_out = [n for n in jobs if n not in BOARDS and n != "test_check.py" and tool(ROOT / n) is None
                    and re.search(r"shutil\.which\(\s*['\"]cc['\"]\s*\)", (ROOT / n).read_text(encoding="utf-8-sig", errors="replace"))]
        if left_out:
            print("left out by --addresses (compiler checks are not recognized): " + ", ".join(left_out), flush=True)
        jobs = [n for n in jobs if n not in BOARDS and n != "test_check.py" and tool(ROOT / n) == "cc"]
        folder = tempfile.TemporaryDirectory()
        how = {"more": address_checker(pathlib.Path(folder.name))}
    if not jobs:
        print("no test found")
    count = dict.fromkeys(("passed", "partly", "failed", "skipped"), 0)
    for name in jobs:
        start = time.monotonic()
        state, note, out = flight_file(ROOT / name, a.limit) if name in BOARDS else test(ROOT / name, a.limit, **how)
        count[state] += 1
        print(f"{state:7} {time.monotonic() - start:4.0f} s  {name}: {note}", flush=True)
        if state == "failed":
            print("\n".join("    | " + line for line in out.splitlines()[-120:]), flush=True)
    texts = {n: content(n) for n in files()}  # only now: a test may have left something behind
    found = [(name, *f) for name, raw in {**texts, **new_versions(), **new_commits()}.items() for f in private(raw) if (name, f[1]) not in ALLOWED]
    for name, line, kind in found:
        print(f"private  {name}:{line}: {kind}")
    print(", ".join(f"{n} {state}" for state, n in count.items() if n or state in ("passed", "failed"))
          + f". Private things in {len(texts)} files: {len(found) or 'none found'}.")
    bad = count["failed"] + len(found) + (count["skipped"] + count["partly"] if a.strict else 0)
    return 1 if bad or not jobs else 0


if __name__ == "__main__":
    sys.exit(main())
