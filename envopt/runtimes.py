"""Find language runtimes and SDKs (python, node, go, rust, .NET, java, ruby, android) and flag redundant ones."""
import glob
import json
import os
import re

from .core import HOME, LOCAL, ROAMING, WIN, Item, inside, is_link, key, on_path, run, vt, which

PY_PROBE = "import sys;print(sys.version.split()[0]);print(sys.base_prefix)"
SYSTEM_ROOTS = {"/", "/usr", "/usr/local", "/opt/homebrew", "/opt/local"}
SYSTEM_PREFIXES = ("/System", "/Library/Developer", "/Applications/Xcode")  # macOS OS/Xcode-bundled
# directory names used by mise/asdf/scoop -> our tool names
MANAGED = {"python": "python", "nodejs": "node", "nodejs-lts": "node", "node": "node", "golang": "go", "go": "go",
           "ruby": "ruby"}
J = os.path.join


class _Found:
    def __init__(self):
        self.items = {}

    def add(self, tool, root, version, source, fix=None, hint="", active=False):
        k = key(root)
        if not os.path.isdir(root):
            return None
        if k in self.items:
            self.items[k].active |= active
            return self.items[k]
        it = Item("runtime", tool, root, version, source, fix=fix, hint=hint or " ".join(fix or []), active=active)
        if (root.rstrip("/\\") or "/") in SYSTEM_ROOTS or (not WIN and root.startswith(SYSTEM_PREFIXES)):
            it.status, it.note, it.fix = "system", "OS-managed, not sized", None
        self.items[k] = it
        return it


def find_conda():
    exe = os.environ.get("CONDA_EXE") or which("conda")
    if exe:
        return exe
    for base in ("anaconda3", "miniconda3", "miniforge3", "mambaforge"):
        for root in (HOME, "C:/ProgramData", "/opt"):
            for sub in (("Scripts", "conda.exe"), ("bin", "conda")):
                p = J(root, base, *sub)
                if os.path.isfile(p):
                    return p
    return None


def conda_info():
    exe = find_conda()
    out = run([exe, "info", "--json"], timeout=120) if exe else None
    if not out:
        return None
    d = json.loads(out)
    d["exe"] = exe
    return d


def _conda_python(prefix):
    for f in glob.glob(J(prefix, "conda-meta", "python-[0-9]*.json")):
        m = re.match(r"python-(\d+\.\d+\.\d+)", os.path.basename(f))
        if m:
            return m[1]
    return ""


def _python(f, conda):
    # uv-managed interpreters; the minor-version aliases (cpython-3.13-...) are links, skipped
    uvdir = run(["uv", "python", "dir"])
    for d in sorted(glob.glob(J(uvdir, "*"))) if uvdir else []:
        m = re.match(r"[a-z]+-(\d+\.\d+\.\d+)", os.path.basename(d))
        if m and not is_link(d):
            f.add("python", d, m[1], "uv", fix=["uv", "python", "uninstall", os.path.basename(d)])

    for root in {os.environ.get("PYENV_ROOT") or J(HOME, ".pyenv"), J(HOME, ".pyenv", "pyenv-win")}:
        for d in glob.glob(J(root, "versions", "*")):
            if not is_link(d):
                v = os.path.basename(d)
                f.add("python", d, v, "pyenv", fix=["pyenv", "uninstall", "-f", v])

    if conda:
        f.add("python", conda["root_prefix"], _conda_python(conda["root_prefix"]), "conda-base",
              hint="conda base: keep, or uninstall Anaconda/Miniconda")

    cands = glob.glob(J(LOCAL, "Programs", "Python", "Python*")) + glob.glob(r"C:\Program Files\Python*") if WIN else []
    for d in cands:
        if not os.path.isfile(J(d, "python.exe")):  # uninstaller leaves Lib/site-packages behind
            it = f.add("python", d, "", "leftover")
            it.status, it.fix, it.hint, it.note = "orphan", ["<rmtree>"], "delete", "no interpreter left (uninstalled)"
    exes = [J(d, "python.exe") for d in cands]
    path_exes = on_path("python") + on_path("python3")
    for i, exe in enumerate(path_exes + exes):
        out = run([exe, "-c", PY_PROBE], timeout=20)
        lines = out.splitlines() if out else []
        if len(lines) >= 2:
            src = "python.org" if WIN and "Python" in os.path.basename(lines[1]) else "path"
            hint = "uninstall from Settings > Apps" if src == "python.org" else ""
            f.add("python", lines[1], lines[0], src, hint=hint, active=(i == 0 and exe in path_exes))


def _managers(f):
    """mise / asdf / scoop keep one folder per installed version."""
    data = os.environ.get("XDG_DATA_HOME") or J(HOME, ".local", "share")
    roots = [("mise", os.environ.get("MISE_DATA_DIR") or J(data, "mise")), ("mise", J(LOCAL, "mise")),
             ("asdf", os.environ.get("ASDF_DATA_DIR") or J(HOME, ".asdf"))]
    for mgr, root in roots:
        for d in glob.glob(J(root, "installs", "*", "*")):
            name, ver = os.path.basename(os.path.dirname(d)), os.path.basename(d)
            if name in MANAGED and re.match(r"\d+\.\d+\.\d+", ver) and not is_link(d):
                fix = ["mise", "uninstall", f"{name}@{ver}"] if mgr == "mise" else ["asdf", "uninstall", name, ver]
                f.add(MANAGED[name], d, ver, mgr, fix=fix)
    # scoop keeps every old version until `scoop cleanup <app>`; "current" is a junction to the newest
    for d in glob.glob(J(os.environ.get("SCOOP") or J(HOME, "scoop"), "apps", "*", "*")):
        app, ver = os.path.basename(os.path.dirname(d)), os.path.basename(d)
        tool = "python" if re.match(r"python\d*$", app) else MANAGED.get(app)
        if tool and re.match(r"\d+\.\d+\.\d+", ver) and not is_link(d):
            f.add(tool, d, ver, "scoop", fix=["scoop", "cleanup", app])


def _node(f):
    nvm_home = os.environ.get("NVM_HOME") or J(ROAMING, "nvm")
    for d in glob.glob(J(nvm_home, "v*")):
        v = os.path.basename(d)[1:]
        f.add("node", d, v, "nvm", fix=["nvm", "uninstall", v])
    for d in glob.glob(J(os.environ.get("NVM_DIR") or J(HOME, ".nvm"), "versions", "node", "v*")):
        f.add("node", d, os.path.basename(d)[1:], "nvm", hint=f"nvm uninstall {os.path.basename(d)[1:]}")
    fnm_dirs = [os.environ.get("FNM_DIR"), J(ROAMING, "fnm"), J(HOME, ".local", "share", "fnm"),
                J(HOME, "Library", "Application Support", "fnm"), J(HOME, ".fnm")]
    for base in filter(None, fnm_dirs):
        for d in glob.glob(J(base, "node-versions", "v*")):
            v = os.path.basename(d)[1:]
            f.add("node", J(d, "installation"), v, "fnm", fix=["fnm", "uninstall", v])
    for base in filter(None, [os.environ.get("VOLTA_HOME"), J(LOCAL, "Volta"), J(HOME, ".volta")]):
        for d in glob.glob(J(base, "tools", "image", "node", "*")):
            f.add("node", d, os.path.basename(d), "volta", hint=f"delete {d}")
    for i, exe in enumerate(on_path("node")):
        out = run([exe, "-p", "process.version+' '+process.execPath"], timeout=20)
        if out and " " in out:
            ver, real = out.split(" ", 1)
            root = os.path.dirname(real) if WIN else os.path.dirname(os.path.dirname(real))
            f.add("node", root, ver.lstrip("v"), "path", hint="uninstall from Settings > Apps" if WIN else "",
                  active=(i == 0))


def _go(f):
    roots = [(run([exe, "env", "GOROOT"]), i == 0) for i, exe in enumerate(on_path("go"))]
    roots += [(d, False) for d in glob.glob(J(HOME, "sdk", "go*"))]  # golang.org/dl downloads
    for root, active in roots:
        try:
            with open(J(root, "VERSION")) as fh:
                ver = fh.readline().strip().removeprefix("go")
        except (OSError, TypeError):
            continue
        src = "golang.org/dl" if inside(root, J(HOME, "sdk")) else "path"
        f.add("go", root, ver, src, hint=f"delete {root}" if src != "path" else "", active=active)


def _rust(f):
    for d in glob.glob(J(os.environ.get("RUSTUP_HOME") or J(HOME, ".rustup"), "toolchains", "*")):
        name = os.path.basename(d)
        f.add("rust", d, name, "rustup", hint=f"rustup toolchain uninstall {name}")


def _java_version(home):
    try:
        with open(J(home, "release"), encoding="utf-8", errors="replace") as fh:
            m = re.search(r'JAVA_VERSION="([^"]+)"', fh.read())
    except OSError:
        return ""
    return m[1].replace("1.8.0_", "8.0.") if m else ""  # Java 8 reports itself as 1.8.0_NNN


def _java(f):
    roots = [(J(HOME, ".jdks"), "IntelliJ"), (J(HOME, ".sdkman", "candidates", "java"), "sdkman"),
             (J(HOME, "Library", "Java", "JavaVirtualMachines"), "installer"), ("/Library/Java/JavaVirtualMachines", "installer")]
    if WIN:
        roots += [(rf"C:\Program Files\{v}", "installer") for v in
                  ("Java", "Eclipse Adoptium", "Microsoft", "Zulu", "Amazon Corretto", "BellSoft", "Semeru")]
    for root, src in roots:
        for d in glob.glob(J(root, "*")):
            home = J(d, "Contents", "Home") if os.path.isdir(J(d, "Contents", "Home")) else d
            ver = _java_version(home)
            if not ver or is_link(d):
                continue
            hint = {"sdkman": f"sdk uninstall java {os.path.basename(d)}", "IntelliJ": f"delete {d}"}.get(
                src, "uninstall from Settings > Apps" if WIN else f"sudo rm -rf \"{d}\"")
            f.add("java", d, ver, src, hint=hint)


def _ruby(f):
    for d in glob.glob(J(os.environ.get("RBENV_ROOT") or J(HOME, ".rbenv"), "versions", "*")):
        v = os.path.basename(d)
        if re.match(r"\d", v) and not is_link(d):
            f.add("ruby", d, v, "rbenv", fix=["rbenv", "uninstall", "-f", v])
    for d in glob.glob(J(HOME, ".rvm", "rubies", "ruby-*")):
        v = os.path.basename(d)[5:]
        f.add("ruby", d, v, "rvm", hint=f"rvm remove {v}")


def _flutter(f):
    """FVM keeps a full Flutter SDK per version; aliases are not separate installs."""
    root = os.environ.get("FVM_CACHE_PATH") or J(HOME, "fvm", "versions")
    for d in glob.glob(J(root, "*")):
        if is_link(d):
            continue
        try:
            with open(J(d, "version"), encoding="utf-8") as fh:
                version = fh.read().strip()
        except (OSError, UnicodeError):
            continue
        if re.fullmatch(r"\d+\.\d+\.\d+", version):
            f.add("flutter", d, version, "fvm", fix=["fvm", "remove", os.path.basename(d)])


def _android(f):
    """SDK components pile up: one NDK, build-tools and emulator image per version a project wanted."""
    sdks = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"), J(LOCAL, "Android", "Sdk"),
            J(HOME, "Library", "Android", "sdk"), J(HOME, "Android", "Sdk")]
    for sdk in dict.fromkeys(filter(None, sdks)):
        for d in glob.glob(J(sdk, "ndk", "*")):
            v = os.path.basename(d)
            f.add("android-ndk", d, v, "android-sdk", hint=f'sdkmanager --uninstall "ndk;{v}"')
        for d in glob.glob(J(sdk, "build-tools", "*")):
            v = os.path.basename(d)
            f.add("android-build-tools", d, v, "android-sdk", hint=f'sdkmanager --uninstall "build-tools;{v}"')
        for d in glob.glob(J(sdk, "system-images", "*", "*", "*")):
            api, tag, abi = d.replace("\\", "/").split("/")[-3:]
            f.add("android-image", d, f"{api} {tag} {abi}", "android-sdk",
                  hint=f'sdkmanager --uninstall "system-images;{api};{tag};{abi}"')


def _dotnet(f):
    for line in (run(["dotnet", "--list-sdks"]) or "").splitlines():
        m = re.match(r"(\S+) \[(.+)\]", line)
        if m:
            f.add("dotnet-sdk", J(m[2], m[1]), m[1], "dotnet",
                  hint=f"dotnet-core-uninstall remove --sdk {m[1]}")


def conda_envs(conda):
    out = []
    for prefix in (conda or {}).get("envs", []):
        if key(prefix) == key(conda["root_prefix"]) or not os.path.isdir(prefix):
            continue
        hist = J(prefix, "conda-meta", "history")
        out.append(Item("env", "conda-env", prefix, _conda_python(prefix), "conda",
                        mtime=os.path.getmtime(hist) if os.path.exists(hist) else 0,
                        hint=f'conda env remove -p "{prefix}"'))
    return out


def find_all(conda):
    f = _Found()
    for fn in (lambda: _managers(f), lambda: _python(f, conda), lambda: _node(f), lambda: _go(f), lambda: _rust(f), lambda: _dotnet(f),
               lambda: _java(f), lambda: _ruby(f), lambda: _flutter(f), lambda: _android(f)):
        fn()
    return list(f.items.values()) + conda_envs(conda)


SERIES = {
    "python": lambda t: t[:2],
    "go": lambda t: t[:2],
    "node": lambda t: t[:1],
    "dotnet-sdk": lambda t: (t[0], t[1], t[2] // 100),  # SDK feature band, e.g. 8.0.4xx
    "java": lambda t: t[:1],
    "ruby": lambda t: t[:2],
    "flutter": lambda t: t[:2],
    "android-ndk": lambda t: t[:1],
    "android-build-tools": lambda t: t[:1],
}


def analyze(items):
    """Mark redundant (same version twice / older patch from same manager) and overlapping installs."""
    groups = {}
    for it in items:
        t, series = vt(it.version), SERIES.get(it.tool)
        if it.kind == "runtime" and it.status == "ok" and series and len(t) >= 3:
            groups.setdefault((it.tool, series(t)), []).append(it)
    for g in groups.values():
        if len(g) < 2:
            continue
        keep = next((i for i in g if i.active), None) or max(g, key=lambda i: vt(i.version))
        for it in g:
            if it is keep:
                continue
            if it.version == keep.version:
                it.status, it.note = "redundant", f"same version also at {keep.path}"
            elif it.source == keep.source and vt(it.version) < vt(keep.version):
                it.status, it.note = "redundant", f"superseded by {keep.version} ({keep.source})"
            else:
                it.status, it.note, it.fix = "overlap", f"same series as {keep.version} ({keep.source})", None


def link_venvs(items, venv_homes):
    """Count venvs per base interpreter; never auto-remove an interpreter a venv still uses."""
    rts = [i for i in items if i.tool == "python" and i.kind == "runtime"]
    for home in venv_homes:
        for rt in rts:
            if inside(home, rt.path):
                rt.users += 1
    for rt in rts:
        if rt.users and rt.fix:
            rt.fix = None
            rt.note = (rt.note + "; " if rt.note else "") + f"used by {rt.users} venv(s), remove by hand"


def tool_venv_homes():
    """Base interpreters used by uv/pipx/poetry venvs (not under the project roots)."""
    poetry = run(["poetry", "config", "virtualenvs.path"])
    dirs = [run(["uv", "tool", "dir"]), J(HOME, ".local", "pipx", "venvs"), J(HOME, "pipx", "venvs"),
            J(LOCAL, "pipx", "pipx", "venvs"), poetry]
    return [h for d in filter(None, dirs) for h in map(venv_home, glob.glob(J(d, "*"))) if h]


def venv_home(venv):
    try:
        with open(J(venv, "pyvenv.cfg"), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                k, _, v = line.partition("=")
                if k.strip() == "home":
                    return v.strip()
    except OSError:
        pass
    return ""
