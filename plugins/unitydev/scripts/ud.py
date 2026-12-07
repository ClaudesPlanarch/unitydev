#!/usr/bin/env python3
"""UnityDev Core: deterministic memory, context, guard and diagnostics tooling.

Standard library only, Python 3.8+. Called through scripts/ud.sh by the plugin's
hooks and skills. `ud.py help` lists the commands. Hook handlers always exit 0,
so a failure here can never block a Claude Code session.
"""
import datetime as _dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

VERSION = "1.0.0"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
UD_SH = PLUGIN_ROOT / "scripts" / "ud.sh"
MEM_REL = Path(".claude") / "unity-memory"
TIER1_TOKEN_BUDGET = 800
TIER1_CHAR_CAP = 3400
ENTRY_CHAR_CAP = 400
LARGE_SERIALIZED_BYTES = 256 * 1024
REWRITE_NUDGE_LINES = 150
HANDOFF_MAX_AGE = 14 * 86400

GENERATED_DIRS = {"library", "temp", "logs", "obj", "build", "builds", "usersettings",
                  ".vs", ".git", ".idea", ".gradle", ".utmp"}
BINARY_EXT = {".fbx", ".obj", ".blend", ".max", ".ma", ".mb", ".3ds", ".dae", ".psd", ".tga",
              ".tif", ".tiff", ".exr", ".hdr", ".dds", ".ktx", ".wav", ".mp3", ".ogg", ".aif",
              ".aiff", ".flac", ".mp4", ".mov", ".webm", ".dll", ".so", ".a", ".dylib", ".bundle",
              ".unitypackage", ".ttf", ".otf", ".bank", ".bytes", ".zip", ".7z", ".pdb", ".mdb",
              ".lib", ".jar", ".aar", ".exe"}
SERIALIZED_EXT = {".unity", ".prefab", ".asset", ".anim", ".controller", ".overridecontroller",
                  ".mat", ".lighting", ".mask", ".playable", ".signal", ".spriteatlas",
                  ".terrainlayer", ".shadergraph", ".shadersubgraph", ".vfx", ".physicmaterial",
                  ".cubemap", ".flare", ".guiskin", ".brush", ".mixer", ".preset"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
MEMORY_FILES = ["project.md", "architecture.md", "systems.md", "decisions.md", "bugs.md",
                "progress.md", "preferences.md"]
AUTO_BEGIN = "<!-- unitydev:auto:begin (regenerated from project files; edit outside this block) -->"
AUTO_END = "<!-- unitydev:auto:end -->"

TEMPLATES = {
    "architecture.md": "# Architecture\n<!-- Systems layout, assemblies, patterns, data flow, scene/prefab "
                       "dependencies. One bullet per fact. Loaded only for cross-system work. -->\n",
    "systems.md": "# Systems\n<!-- One bullet per system: name: purpose · key scripts (paths) · "
                  "entry points · depends on. -->\n",
    "decisions.md": "# Decisions\n<!-- - YYYY-MM-DD: topic: decision (reason). Newest last. -->\n",
    "bugs.md": "# Bugs\n\n## Open\n\n## Resolved\n",
    "progress.md": "# Progress\n\n## Planned\n\n## Done\n",
    "preferences.md": "# Preferences\n<!-- Coding conventions, performance budgets, target platforms, "
                      "user preferences. Format: topic: rule. -->\n",
}

# kind -> (file, section, operation, dated)
KINDS = {
    "goal": ("project.md", "Goal", "replace", False),
    "constraint": ("project.md", "Constraints", "upsert", False),
    "note": ("project.md", "Notes", "upsert", False),
    "arch": ("architecture.md", None, "upsert", False),
    "system": ("systems.md", None, "upsert", False),
    "decision": ("decisions.md", None, "upsert", True),
    "bug": ("bugs.md", "Open", "append", True),
    "fixed": ("bugs.md", "Resolved", "resolve", True),
    "todo": ("progress.md", "Planned", "append", False),
    "done": ("progress.md", "Done", "done", True),
    "pref": ("preferences.md", None, "upsert", False),
}
ALIASES = {"architecture": "arch", "systems": "system", "decisions": "decision", "bugs": "bug",
           "fix": "fixed", "resolved": "fixed", "plan": "todo", "planned": "todo",
           "progress": "done", "preference": "pref", "preferences": "pref", "convention": "pref",
           "perf": "pref", "constraints": "constraint", "notes": "note"}

MODE_RULES = {
    "eco": "Mode ECO: brief replies, minimal context and tool calls, no subagents, focused checks. "
           "Escalate to BALANCED for multi-file features or MAX for cross-system/architecture/hard bugs; "
           "return to ECO afterwards.",
    "balanced": "Mode BALANCED: check dependencies of touched systems, keep architecture consistent, "
                "focused review of the diff and appropriate checks. Subagents only for clearly parallel work.",
    "max": "Mode MAX: deep cross-system analysis, plan before large changes, advanced debugging and "
           "comprehensive validation. When this task is done run `ud mode eco` unless MAX was kept.",
}

RULES = """UnityDev rules (quality per token):
1. Locate before reading: Grep/Glob or `ud find <Symbol>`; read only needed ranges of large files; don't re-read unchanged files.
2. Skip Library/ Temp/ Logs/ obj/ Build(s)/ UserSettings/ and binary assets; grep big .unity/.prefab/.asset YAML by name or GUID.
3. Patch with Edit; never rewrite whole scripts or echo saved code in chat; reuse existing systems and conventions.
4. Keep .meta files, GUIDs and serialized field names ([FormerlySerializedAs] on renames); no package or project-setting changes unless asked.
5. Errors: `ud errors` (deduplicated) instead of reading Editor.log; stop once fixed and verified.
6. Say "static check" vs "tested in Unity"; never claim untested behaviour works.
7. {mode}
8. Memory in .claude/unity-memory is a hint; current source wins. Save durable facts: `ud remember <goal|constraint|arch|system|decision|bug|fixed|todo|done|pref> "<text>"`.
9. Load unitydev domain skills only for the task at hand. Finish with: Implemented / Changed / Validation / Next."""

COMPACT_INSTRUCTIONS = (
    "UnityDev Core: end the summary with a 'Handoff' block covering: current task and acceptance "
    "criteria; completed changes; modified files (paths only); unresolved errors (deduplicated, one "
    "line each); critical requirements and constraints; architectural decisions made; next "
    "implementation steps; testing status (static check vs tested in Unity). Omit file contents and "
    "code already saved to disk, full logs, repeated errors and abandoned approaches.")

SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
]
SECRET_KV = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|auth[_-]?token|token|"
    r"client[_-]?secret|private[_-]?key|connection[_-]?string)(\s*[:=]\s*|\s+is\s+)([\"']?)([^\s\"']{4,})\3")

TYPE_RE = re.compile(
    r"^[ \t]*(?:namespace[ \t]+[\w.]+[ \t]*\{[ \t]*)?(?:\[[^\]\n]*\][ \t]*)*(?:(?:public|internal|private|protected|static|sealed|abstract|"
    r"partial|readonly|unsafe|new|ref|file)[ \t]+)*(class|struct|interface|enum|record)"
    r"(?:[ \t]+(?:class|struct))?[ \t]+([A-Za-z_]\w*)(?:[ \t]*<[^>\n{]*>)?(?:[ \t]*\([^)\n]*\))?"
    r"(?:[ \t]*:[ \t]*([A-Za-z_][\w.]*))?", re.M)
NS_RE = re.compile(r"^[ \t]*namespace[ \t]+([\w.]+)", re.M)
COMPILE_RE = re.compile(
    r"(?P<file>(?:[A-Za-z]:)?[^\s:(\[][^():\n]*?\.cs)\((?P<line>\d+),(?P<col>\d+)\):\s*"
    r"(?P<sev>error|warning)\s+(?P<code>[A-Z]{2,}\d+):\s*(?P<msg>.+?)\s*(?:\[[^\]\n]*\])?\s*$")
EXC_RE = re.compile(r"^(?P<type>[A-Za-z_][\w.]*(?:Exception|Error)):\s*(?P<msg>.*)$")
AT_RE = re.compile(r"\(at (?P<loc>(?:Assets|Packages)/[^)]+?:\d+)\)")
SHADER_RE = re.compile(r"^Shader error in '(?P<shader>[^']+)': (?P<msg>.+)$")
RELOAD_MARKERS = ("Begin MonoManager ReloadAssembly", "Reloading assemblies after finishing script compilation",
                  "- Completed reload, in")


# ---------------------------------------------------------------------------- utilities

def now() -> float:
    return time.time()


def today() -> str:
    return _dt.date.today().isoformat()


def est_tokens(text: str) -> int:
    return (len(text) + 3) // 4


def ago(ts) -> str:
    if not ts:
        return "never"
    s = max(0, int(now() - float(ts)))
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return "%d%s ago" % (s // n, unit)
    return "just now"


def read_text(p, limit=None) -> str:
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read(limit) if limit else f.read()
    except OSError:
        return ""


def read_json(p, default):
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def write_text(p, text: str) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name("%s.tmp%d" % (p.name, os.getpid()))
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(str(tmp), str(p))


def write_json(p, data, compact=False) -> None:
    if compact:
        write_text(p, json.dumps(data, separators=(",", ":"), ensure_ascii=False))
    else:
        write_text(p, json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: max(0, n - 1)].rstrip() + "…"


def scrub(text: str):
    """Redact secret-like values. Returns (text, count)."""
    count = 0
    for pat in SECRET_PATTERNS:
        text, n = pat.subn("[REDACTED]", text)
        count += n

    def kv(m):
        return "%s%s%s[REDACTED]%s" % (m.group(1), m.group(2), m.group(3), m.group(3))
    text, n = SECRET_KV.subn(kv, text)
    return text, count + n


def norm(s: str) -> str:
    s = re.sub(r"^\s*[-*]\s*", "", s)
    s = re.sub(r"^\d{4}-\d{2}-\d{2}:\s*", "", s)
    s = re.sub(r"\s*\((?:fixed|done|since) \d{4}-\d{2}-\d{2}\)\s*$", "", s)
    s = re.sub(r"\s*→ fixed:.*$", "", s)
    return re.sub(r"[\W_]+", " ", s.lower()).strip()


def bullet_key(s: str):
    s = re.sub(r"^\s*[-*]\s*", "", s)
    s = re.sub(r"^\d{4}-\d{2}-\d{2}:\s*", "", s)
    m = re.match(r"^([A-Za-z0-9][\w ./+#&-]{0,40}?):\s+\S", s)
    return m.group(1).strip().lower() if m else None


def strip_date(s: str) -> str:
    return re.sub(r"^\d{4}-\d{2}-\d{2}:\s*", "", re.sub(r"^\s*[-*]\s*", "", s)).strip()


# ---------------------------------------------------------------------------- project

def is_unity(d) -> bool:
    try:
        return (Path(d) / "ProjectSettings" / "ProjectVersion.txt").is_file()
    except OSError:
        return False


def find_root(start=None):
    env = os.environ.get("UNITYDEV_PROJECT")
    if env and is_unity(env):
        return Path(env).resolve()
    starts = []
    for s in (start, os.environ.get("CLAUDE_PROJECT_DIR"), os.getcwd()):
        if s and s not in starts:
            starts.append(s)
    for s in starts:
        p = Path(s).resolve()
        for d in [p] + list(p.parents)[:5]:
            if is_unity(d):
                return d
    for s in starts:
        p = Path(s).resolve()
        for pat in ("*/ProjectSettings/ProjectVersion.txt", "*/*/ProjectSettings/ProjectVersion.txt"):
            try:
                hits = sorted(h for h in p.glob(pat)
                              if not any(x.startswith(".") for x in h.relative_to(p).parts))
            except OSError:
                hits = []
            if hits:
                return hits[0].parent.parent.resolve()
    return None


class Ctx:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.mem = self.root / MEM_REL
        self.state = self.mem / ".state"

    def initialized(self) -> bool:
        return (self.mem / "project.md").is_file()

    def st(self, name: str) -> Path:
        return self.state / name

    def ensure_state(self) -> None:
        self.state.mkdir(parents=True, exist_ok=True)
        gi = self.state / ".gitignore"
        if not gi.exists():
            write_text(gi, "*\n")

    def ensure_mem_gitignore(self) -> None:
        gi = self.mem / ".gitignore"
        if not gi.exists():
            write_text(gi, ".state/\nfile-index.json\n")

    def abspath(self, p, cwd=None) -> Path:
        p = Path(p)
        if not p.is_absolute():
            p = Path(cwd or os.getcwd()) / p
        return p

    def rel(self, p, cwd=None):
        p = self.abspath(p, cwd)
        try:
            return p.resolve().relative_to(self.root.resolve()).as_posix()
        except (ValueError, OSError):
            a = os.path.normcase(os.path.abspath(str(p)))
            r = os.path.normcase(os.path.abspath(str(self.root)))
            if a.startswith(r + os.sep):
                return a[len(r) + 1:].replace("\\", "/")
            return None


def unity_support(v: str):
    m = re.match(r"(\d+)\.(\d+)", v or "")
    if not m:
        return "Unity (version unknown)", "unknown"
    major, minor = int(m.group(1)), int(m.group(2))
    if major >= 6000:
        return "Unity 6.%d" % minor, "supported"
    if (major, minor) in ((2022, 3), (2021, 3)):
        return "Unity %d LTS" % major, "supported"
    if major >= 2020:
        return "Unity %d.%d" % (major, minor), "older: verify API availability (no Unity 6 APIs)"
    return "Unity %d.%d" % (major, minor), "legacy: many current packages and APIs unavailable"


def short_version(v: str) -> str:
    if v.startswith("file:"):
        return "local"
    if "://" in v or v.startswith("git") or v.endswith(".git"):
        return "git"
    return v


def package_versions(root: Path):
    manifest = read_json(root / "Packages" / "manifest.json", {})
    deps = manifest.get("dependencies") or {}
    lock = read_json(root / "Packages" / "packages-lock.json", {}).get("dependencies") or {}
    versions = {}
    for name, info in lock.items():
        if isinstance(info, dict) and info.get("version"):
            versions[name] = short_version(str(info["version"]))
    for name, val in deps.items():
        if name not in versions:
            versions[name] = short_version(str(val))
    return versions, list(deps.keys())


NOISE_PREFIX = ("com.unity.modules.", "com.unity.ide.", "com.unity.feature.", "com.unity.toolchain.")
NOISE_EXACT = {"com.unity.ugui", "com.unity.collab-proxy", "com.unity.visualscripting",
               "com.unity.multiplayer.center", "com.unity.timeline"}


def detect(root: Path) -> dict:
    d = {}
    pv = read_text(root / "ProjectSettings" / "ProjectVersion.txt")
    m = re.search(r"m_EditorVersion:\s*(\S+)", pv)
    d["unity"] = m.group(1) if m else "unknown"
    d["unity_label"], d["support"] = unity_support(d["unity"])
    ps = read_text(root / "ProjectSettings" / "ProjectSettings.asset", 600000)
    m = re.search(r"^\s*productName:\s*(.+?)\s*$", ps, re.M)
    d["product"] = m.group(1).strip("'\"") if m else root.name
    versions, direct = package_versions(root)
    d["direct_packages"] = {k: versions.get(k, "") for k in direct}

    gs = read_text(root / "ProjectSettings" / "GraphicsSettings.asset")
    qs = read_text(root / "ProjectSettings" / "QualitySettings.asset")
    assigned = bool(re.search(r"m_CustomRenderPipeline:\s*\{fileID:\s*-?[1-9]", gs)
                    or re.search(r"customRenderPipeline:\s*\{fileID:\s*-?[1-9]", qs))
    rp_key = None
    if "com.unity.render-pipelines.high-definition" in versions:
        rp, rp_key = "HDRP", "com.unity.render-pipelines.high-definition"
    elif "com.unity.render-pipelines.universal" in versions:
        rp, rp_key = "URP", "com.unity.render-pipelines.universal"
    else:
        rp = "Built-in"
    d["pipeline_short"] = rp
    d["pipeline"] = ("%s %s" % (rp, versions.get(rp_key, ""))).strip() if rp_key else "Built-in"
    if rp_key and not assigned:
        d["pipeline"] += " (no pipeline asset assigned in Graphics/Quality settings: Built-in may be active)"

    m = re.search(r"activeInputHandler:\s*(\d)", ps)
    handler = {"0": "old Input Manager", "1": "Input System", "2": "both"}.get(m.group(1)) if m else None
    isv = versions.get("com.unity.inputsystem")
    if isv:
        d["input"] = "Input System %s" % isv + (" (active handler: %s)" % handler if handler else "")
        d["input_short"] = "Input System" if handler in (None, "Input System") else "Input: both"
    else:
        d["input"] = "old Input Manager"
        d["input_short"] = "old Input Manager"

    backends = {}
    lines = ps.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip() == "scriptingBackend:":
            ind = len(ln) - len(ln.lstrip())
            for nxt in lines[i + 1:]:
                if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= ind:
                    break
                k, _, v = nxt.strip().partition(":")
                backends[k.strip()] = "IL2CPP" if v.strip() == "1" else "Mono"
            break
    d["backends"] = backends

    ebs = read_text(root / "ProjectSettings" / "EditorBuildSettings.asset")
    d["scenes"] = [p.strip() for en, p in re.findall(r"-\s*enabled:\s*(\d)\s*\n\s*path:\s*(.+)", ebs)
                   if en == "1"]
    bp = root / "Assets" / "Settings" / "Build Profiles"
    d["build_profiles"] = sorted(p.stem for p in bp.glob("*.asset")) if bp.is_dir() else []
    pk = root / "Packages"
    try:
        d["embedded"] = sorted(p.name for p in pk.iterdir() if p.is_dir() and (p / "package.json").is_file())
    except OSError:
        d["embedded"] = []
    d["has"] = {
        "netcode_go": "com.unity.netcode.gameobjects" in versions,
        "netcode_entities": "com.unity.netcode" in versions,
        "entities": "com.unity.entities" in versions,
        "addressables": "com.unity.addressables" in versions,
        "cinemachine": versions.get("com.unity.cinemachine", ""),
        "navigation": "com.unity.ai.navigation" in versions,
        "burst": "com.unity.burst" in versions,
    }
    return d


def key_packages(d: dict, cap=14):
    items = []
    for name, ver in sorted(d.get("direct_packages", {}).items()):
        if name.startswith(NOISE_PREFIX) or name in NOISE_EXACT:
            continue
        if name in ("com.unity.render-pipelines.universal", "com.unity.render-pipelines.high-definition",
                    "com.unity.inputsystem"):
            continue
        short = name[len("com.unity."):] if name.startswith("com.unity.") else name
        items.append("%s %s" % (short, ver) if ver else short)
    extra = len(items) - cap
    return ", ".join(items[:cap]) + (" (+%d more)" % extra if extra > 0 else "")


def render_auto_block(d: dict, idx=None) -> str:
    out = ["- Engine: %s (%s, %s)" % (d["unity"], d["unity_label"], d["support"]),
           "- Render pipeline: %s" % d["pipeline"],
           "- Input: %s" % d["input"]]
    kp = key_packages(d)
    if kp:
        out.append("- Key packages: " + kp)
    if d.get("embedded"):
        out.append("- Embedded packages: " + ", ".join(d["embedded"][:8]))
    if d.get("backends"):
        out.append("- Scripting backend overrides: " + ", ".join("%s=%s" % kv for kv in sorted(d["backends"].items())))
    if d.get("build_profiles"):
        out.append("- Build profiles: " + ", ".join(d["build_profiles"][:8]))
    if d.get("scenes"):
        names = [Path(s).stem for s in d["scenes"]]
        out.append("- Build scenes (%d): %s" % (len(names), ", ".join(names[:8]) + (" …" if len(names) > 8 else "")))
    if idx and idx.get("files"):
        files = idx["files"]
        tops = {}
        for rel in files:
            parts = rel.split("/")
            key = ("/".join(parts[1:-1][:2]) or "Assets") if parts[0] == "Assets" else "/".join(parts[:2])
            tops[key] = tops.get(key, 0) + 1
        top = sorted(tops.items(), key=lambda kv: -kv[1])[:6]
        out.append("- C# scripts: %d (largest folders: %s)" % (len(files), ", ".join("%s %d" % kv for kv in top)))
        asm = [a for a in idx.get("asmdefs", [])][:10]
        if asm:
            out.append("- Assemblies (%d): %s" % (len(idx.get("asmdefs", [])), ", ".join(asm)))
    return "\n".join(out)


def detect_signature(root: Path):
    sig = []
    for rel in ("ProjectSettings/ProjectVersion.txt", "Packages/manifest.json", "Packages/packages-lock.json",
                "ProjectSettings/ProjectSettings.asset", "ProjectSettings/GraphicsSettings.asset",
                "ProjectSettings/QualitySettings.asset", "ProjectSettings/EditorBuildSettings.asset"):
        try:
            sig.append(int((root / rel).stat().st_mtime))
        except OSError:
            sig.append(0)
    return sig


def replace_auto_block(text: str, block: str) -> str:
    new = "%s\n%s\n%s" % (AUTO_BEGIN, block, AUTO_END)
    if AUTO_BEGIN in text and AUTO_END in text:
        a = text.index(AUTO_BEGIN)
        b = text.index(AUTO_END) + len(AUTO_END)
        return text[:a] + new + text[b:]
    lines = text.split("\n", 1)
    return lines[0] + "\n" + new + "\n" + (lines[1] if len(lines) > 1 else "")


def refresh_auto_block(ctx: Ctx, force=False) -> dict:
    cache = read_json(ctx.st("detect.json"), {})
    sig = detect_signature(ctx.root)
    if not force and cache.get("sig") == sig and cache.get("d"):
        return cache["d"]
    d = detect(ctx.root)
    idx = read_json(ctx.mem / "file-index.json", {})
    p = ctx.mem / "project.md"
    if p.is_file():
        text = read_text(p)
        new = replace_auto_block(text, render_auto_block(d, idx))
        if new != text:
            write_text(p, new)
    ctx.ensure_state()
    write_json(ctx.st("detect.json"), {"sig": sig, "d": d, "t": now()})
    return d


# ---------------------------------------------------------------------------- code index

def walk_sources(root: Path):
    bases = [root / "Assets"]
    pk = root / "Packages"
    if pk.is_dir():
        bases += [p for p in sorted(pk.iterdir()) if p.is_dir() and (p / "package.json").is_file()]
    for base in bases:
        if not base.is_dir():
            continue
        for dp, dns, fns in os.walk(str(base)):
            dns[:] = sorted(x for x in dns if not x.startswith(".") and not x.endswith("~")
                            and x.lower() not in ("library", "temp", "obj", "logs", "node_modules", "cvs"))
            yield dp, fns


def parse_cs(path: Path, mtime: int) -> dict:
    text = read_text(path, 400000)
    m = NS_RE.search(text)
    types = []
    for tm in TYPE_RE.finditer(text):
        types.append([tm.group(2), tm.group(1), (tm.group(3) or "").split(".")[-1]])
        if len(types) >= 30:
            break
    return {"m": mtime, "ns": m.group(1) if m else "", "t": types}


def assembly_for(rel_dir: str, asmdirs: dict) -> str:
    parts = rel_dir.split("/")
    for i in range(len(parts), 0, -1):
        k = "/".join(parts[:i])
        if k in asmdirs:
            return asmdirs[k]
    if parts[0] == "Packages":
        return "(package without asmdef)"
    first = len(parts) > 1 and parts[1] in ("Plugins", "Standard Assets", "Pro Standard Assets")
    editor = "Editor" in parts[1:]
    return "Assembly-CSharp" + ("-Editor" if editor else "") + ("-firstpass" if first else "")


def index_refresh(ctx: Ctx, full=False):
    path = ctx.mem / "file-index.json"
    idx = {} if full else read_json(path, {})
    if idx.get("v") != 1:
        idx = {"v": 1, "files": {}}
    files = idx["files"]
    asmdirs, guid_names, asmrefs, cs_list = {}, {}, {}, []
    root = ctx.root
    for dp, fns in walk_sources(root):
        rel_dir = Path(dp).relative_to(root).as_posix()
        for fn in fns:
            low = fn.lower()
            if low.endswith(".asmdef"):
                name = read_json(Path(dp) / fn, {}).get("name") or fn[:-7]
                asmdirs[rel_dir] = name
                gm = re.search(r"guid:\s*([0-9a-f]{32})", read_text(Path(dp) / (fn + ".meta"), 4000))
                if gm:
                    guid_names[gm.group(1)] = name
            elif low.endswith(".asmref"):
                asmrefs[rel_dir] = str(read_json(Path(dp) / fn, {}).get("reference") or "")
            elif low.endswith(".cs"):
                cs_list.append((rel_dir, fn))
    for rel_dir, ref in asmrefs.items():
        name = guid_names.get(ref[5:]) if ref.startswith("GUID:") else ref
        if name:
            asmdirs[rel_dir] = name
    seen, changed = set(), 0
    for rel_dir, fn in cs_list:
        rel = "%s/%s" % (rel_dir, fn)
        seen.add(rel)
        try:
            mt = int((root / rel).stat().st_mtime)
        except OSError:
            continue
        e = files.get(rel)
        if not e or e.get("m") != mt:
            e = parse_cs(root / rel, mt)
            files[rel] = e
            changed += 1
        e["a"] = assembly_for(rel_dir, asmdirs)
    removed = [k for k in files if k not in seen]
    for k in removed:
        del files[k]
    idx["asmdirs"] = asmdirs
    idx["asmdefs"] = sorted(set(asmdirs.values()))
    if changed or removed or not path.exists():
        idx["updated"] = now()
        ctx.ensure_mem_gitignore()
        write_json(path, idx, compact=True)
    return idx, changed, len(removed)


def index_update_file(ctx: Ctx, rel: str) -> None:
    path = ctx.mem / "file-index.json"
    if not path.is_file() or not rel.endswith(".cs"):
        return
    if not (rel.startswith("Assets/") or rel.startswith("Packages/")):
        return
    idx = read_json(path, {})
    if idx.get("v") != 1:
        return
    try:
        mt = int((ctx.root / rel).stat().st_mtime)
    except OSError:
        idx["files"].pop(rel, None)
    else:
        e = parse_cs(ctx.root / rel, mt)
        e["a"] = assembly_for(rel.rsplit("/", 1)[0], idx.get("asmdirs", {}))
        idx["files"][rel] = e
    write_json(path, idx, compact=True)


def find_matches(idx: dict, terms, cap=25):
    scored = []
    for rel, e in idx.get("files", {}).items():
        ns = e.get("ns") or ""
        types = e.get("t", [])

        def label(t):
            name, kind, base = t
            return "%s %s%s%s" % (kind, ns + "." if ns else "", name, " : %s" % base if base else "")
        best, hit = None, None
        for term in terms:
            t = term.lower()
            if t.startswith("base:"):
                b = t[5:]
                for ty in types:
                    if ty[2].lower() == b:
                        best, hit = 0, ty
                        break
                continue
            for ty in types:
                n = ty[0].lower()
                sc = 0 if n == t else 1 if n.startswith(t) else 2 if t in n else None
                if sc is not None and (best is None or sc < best):
                    best, hit = sc, ty
            if best is None and t in rel.lower():
                best = 3
        if best is not None:
            hit = hit or (types[0] if types else None)
            scored.append((best, rel, "%s — %s [%s]" % (rel, label(hit) if hit else "(no types)", e.get("a", "?"))))
    scored.sort(key=lambda x: (x[0], x[1]))
    lines = [x[2] for x in scored[:cap]]
    if len(scored) > cap:
        lines.append("(+%d more; refine the term)" % (len(scored) - cap))
    return lines


# ---------------------------------------------------------------------------- memory files

def project_template(d: dict, idx=None) -> str:
    return ("# %s: UnityDev project summary (Tier 1, keep under ~%d tokens)\n%s\n%s\n%s\n\n"
            "## Goal\n- (unset: `ud remember goal \"...\"`)\n\n## Constraints\n\n## Notes\n"
            % (d.get("product", "Project"), TIER1_TOKEN_BUDGET, AUTO_BEGIN, render_auto_block(d, idx), AUTO_END))


def section_range(lines, name):
    """Return (start, end) line indices of the body of '## name', or None."""
    want = "## " + name.lower()
    for i, ln in enumerate(lines):
        if ln.strip().lower() == want:
            j = i + 1
            while j < len(lines) and not lines[j].startswith("## ") and not lines[j].startswith("<!-- unitydev:auto"):
                j += 1
            return i + 1, j
    return None


def body_range(lines, section):
    if section is None:
        start = 1 if lines and lines[0].startswith("# ") else 0
        return start, len(lines)
    r = section_range(lines, section)
    if r is None:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", "## " + section]
        return len(lines), len(lines)
    return r


def insert_bullet(lines, rng, bullet):
    start, end = rng
    pos = end
    while pos > start and not lines[pos - 1].strip():
        pos -= 1
    lines.insert(pos, bullet)
    if pos + 1 < len(lines) and lines[pos + 1].startswith("## "):
        lines.insert(pos + 1, "")


def load_mem(ctx: Ctx, name: str):
    p = ctx.mem / name
    if not p.is_file():
        write_text(p, TEMPLATES.get(name, "# %s\n" % name))
    return p, read_text(p).rstrip("\n").split("\n")


def save_mem(p: Path, lines) -> None:
    text = "\n".join(lines).rstrip("\n") + "\n"
    write_text(p, re.sub(r"\n{3,}", "\n\n", text))


def ensure_initialized(ctx: Ctx, quiet=False) -> bool:
    if ctx.initialized():
        return False
    d = detect(ctx.root)
    ctx.mem.mkdir(parents=True, exist_ok=True)
    ctx.ensure_mem_gitignore()
    idx, _, _ = index_refresh(ctx)
    write_text(ctx.mem / "project.md", project_template(d, idx))
    for name, tpl in TEMPLATES.items():
        if not (ctx.mem / name).exists():
            write_text(ctx.mem / name, tpl)
    ctx.ensure_state()
    write_json(ctx.st("detect.json"), {"sig": detect_signature(ctx.root), "d": d, "t": now()})
    if not quiet:
        print("(memory initialized at %s)" % MEM_REL.as_posix())
    return True


def remember(ctx: Ctx, kind: str, text: str) -> str:
    kind = ALIASES.get(kind.lower(), kind.lower())
    if kind not in KINDS:
        return "Unknown kind '%s'. Use one of: %s" % (kind, ", ".join(KINDS))
    text = one_line(text)
    if not text:
        return "Nothing to remember (empty text)."
    notes = []
    text, n = scrub(text)
    if n:
        notes.append("redacted %d secret-like value(s): credentials are never stored" % n)
    if len(text) > ENTRY_CHAR_CAP:
        text = clip(text, ENTRY_CHAR_CAP)
        notes.append("entry clipped to %d chars: keep memory entries short" % ENTRY_CHAR_CAP)
    ensure_initialized(ctx, quiet=True)
    fname, section, op, dated = KINDS[kind]
    p, lines = load_mem(ctx, fname)
    stamp = "%s: " % today() if dated else ""
    result = ""

    if op == "replace":
        rng = body_range(lines, section)
        start, end = rng
        lines[start:end] = ["- %s (since %s)" % (text, today()), ""]
        result = "Goal set."
    elif op == "resolve":
        match, _, fixnote = text.partition("::")
        match, fixnote = match.strip(), fixnote.strip()
        o = section_range(lines, "Open")
        moved = None
        if o and len(norm(match)) >= 3:
            for i in range(o[0], o[1]):
                if lines[i].lstrip().startswith("-") and norm(match) in norm(lines[i]):
                    moved = strip_date(lines.pop(i))
                    break
        entry = moved or match
        bullet = "- %s%s" % (stamp, entry) + (" → fixed: %s" % fixnote if fixnote else "")
        insert_bullet(lines, body_range(lines, "Resolved"), bullet)
        result = "Bug moved to Resolved." if moved else "No matching open bug; recorded under Resolved."
    else:
        rng = body_range(lines, section)
        nt = norm(text)
        existing = [i for i in range(rng[0], rng[1]) if lines[i].lstrip().startswith("-")]
        if any(norm(lines[i]) == nt for i in existing):
            return "Already stored in %s." % fname
        if op == "done":
            pl = section_range(lines, "Planned")
            if pl and len(nt) >= 6:
                for i in range(pl[1] - 1, pl[0] - 1, -1):
                    np_ = norm(lines[i])
                    if lines[i].lstrip().startswith("-") and np_ and (np_ in nt or nt in np_):
                        lines.pop(i)
                        notes.append("removed matching Planned item")
                        break
            rng = body_range(lines, section)
            insert_bullet(lines, rng, "- %s%s" % (stamp, text))
            result = "Recorded as done."
        elif op == "upsert" and bullet_key(text):
            key = bullet_key(text)
            hit = [i for i in existing if bullet_key(lines[i]) == key]
            if hit:
                old = lines[hit[-1]]
                lines[hit[-1]] = "- %s%s" % (stamp, text)
                result = "Updated existing '%s' entry in %s (was: %s)." % (key, fname, clip(strip_date(old), 120))
            else:
                insert_bullet(lines, rng, "- %s%s" % (stamp, text))
                result = "Saved to %s." % fname
        else:
            insert_bullet(lines, rng, "- %s%s" % (stamp, text))
            result = "Saved to %s." % fname
    save_mem(p, lines)
    if fname == "project.md":
        tok = est_tokens(read_text(p))
        if tok > TIER1_TOKEN_BUDGET:
            notes.append("project.md ~%d tokens exceeds the %d-token Tier-1 budget: move detail to "
                         "architecture.md/systems.md or run /unitydev:cleanup" % (tok, TIER1_TOKEN_BUDGET))
    return result + "".join("\nNote: " + x for x in notes)


def mem_bullets(ctx: Ctx, name: str, section=None):
    lines = read_text(ctx.mem / name).split("\n")
    if section:
        r = section_range(lines, section)
        if not r:
            return []
        lines = lines[r[0]:r[1]]
    return [ln.strip() for ln in lines if ln.lstrip().startswith("- ")]


def forget(ctx: Ctx, needle: str, dry=False) -> str:
    needle = needle.strip().lower()
    if len(needle) < 3:
        return "Give at least 3 characters to match."
    removed = []
    for name in MEMORY_FILES:
        p = ctx.mem / name
        if not p.is_file():
            continue
        lines = read_text(p).split("\n")
        keep, in_auto = [], False
        for ln in lines:
            if ln.startswith(AUTO_BEGIN[:24]):
                in_auto = True
            if not in_auto and ln.lstrip().startswith("-") and needle in ln.lower():
                removed.append("%s: %s" % (name, ln.strip()))
                continue
            if ln.startswith(AUTO_END):
                in_auto = False
            keep.append(ln)
        if len(keep) != len(lines) and not dry:
            save_mem(p, keep)
    if not removed:
        return "No memory entries match '%s'." % needle
    return ("Would remove" if dry else "Removed") + " %d entr%s:\n" % (len(removed), "y" if len(removed) == 1 else "ies") + "\n".join(removed)


def tier1_text(ctx: Ctx) -> str:
    text = read_text(ctx.mem / "project.md")
    out = []
    for ln in text.split("\n"):
        s = ln.strip()
        if s.startswith("<!--") and s.endswith("-->"):
            continue
        out.append(ln)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    if len(text) > TIER1_CHAR_CAP:
        text = text[:TIER1_CHAR_CAP].rstrip() + "\n… (project.md over budget: run /unitydev:cleanup)"
    return text


# ---------------------------------------------------------------------------- session state

def get_mode(ctx: Ctx) -> dict:
    m = read_json(ctx.st("mode.json"), {})
    if m.get("mode") not in MODE_RULES:
        m = {"mode": "eco", "sticky": False}
    return m


def set_mode(ctx: Ctx, mode: str, sticky: bool) -> dict:
    ctx.ensure_state()
    m = {"mode": mode, "sticky": bool(sticky), "t": now()}
    write_json(ctx.st("mode.json"), m)
    return m


def record_session(ctx: Ctx, inp: dict, source=None) -> None:
    sid = inp.get("session_id")
    if not sid:
        return
    ctx.ensure_state()
    cur = read_json(ctx.st("session.json"), {})
    tp = inp.get("transcript_path") or cur.get("transcript_path")
    if cur.get("session_id") == sid and cur.get("transcript_path") == tp and source is None:
        return
    write_json(ctx.st("session.json"), {"session_id": sid, "transcript_path": tp,
                                        "source": source or cur.get("source"), "t": now()})


def prune_sessions(d: dict, keep=4) -> dict:
    if len(d) <= keep:
        return d
    items = sorted(d.items(), key=lambda kv: kv[1].get("t", 0) if isinstance(kv[1], dict) else 0)
    return dict(items[-keep:])


def session_files(ctx: Ctx, sid: str):
    e = read_json(ctx.st("edits.json"), {}).get(sid) or {}
    return list(e.get("files", []))


def add_edit(ctx: Ctx, sid: str, rel: str) -> None:
    ctx.ensure_state()
    data = read_json(ctx.st("edits.json"), {})
    e = data.get(sid) or {"files": []}
    if rel not in e["files"]:
        e["files"].append(rel)
        e["files"] = e["files"][-200:]
    e["t"] = now()
    data[sid] = e
    write_json(ctx.st("edits.json"), prune_sessions(data))


def reads_key(inp: dict) -> str:
    return "%s|%s" % (inp.get("session_id") or "", inp.get("agent_id") or "main")


def clear_reads(ctx: Ctx, sid: str) -> None:
    p = ctx.st("reads.json")
    data = read_json(p, {})
    keys = [k for k in data if k.split("|", 1)[0] == sid]
    if keys:
        for k in keys:
            del data[k]
        write_json(p, data, compact=True)


# ---------------------------------------------------------------------------- transcript

def iter_jsonl(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except (OSError, TypeError):
        return


def prompt_text(entry: dict):
    if (entry.get("type") != "user" or entry.get("isMeta") or entry.get("isSidechain")
            or entry.get("isCompactSummary") or entry.get("isVisibleInTranscriptOnly")):
        return None
    c = (entry.get("message") or {}).get("content")
    if isinstance(c, list):
        texts = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
        if not texts:
            return None
        c = "\n".join(texts)
    if not isinstance(c, str):
        return None
    c = c.strip()
    m = re.search(r"<command-name>([^<]+)</command-name>", c)
    if m:
        a = re.search(r"<command-args>([^<]*)</command-args>", c)
        return one_line(m.group(1) + " " + (a.group(1) if a else ""))
    if not c or c.startswith("<") or c.startswith("Caveat:") or c.startswith("This session is being continued from a previous conversation"):
        return None
    return c


def transcript_digest(path, n_prompts=3):
    prompts, files = [], []
    for e in iter_jsonl(path):
        t = prompt_text(e)
        if t:
            prompts.append(clip(one_line(scrub(t)[0]), 280))
            prompts = prompts[-n_prompts:]
        if e.get("type") == "assistant" and not e.get("isSidechain"):
            content = (e.get("message") or {}).get("content")
            if isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in EDIT_TOOLS:
                        inp = b.get("input") or {}
                        fp = inp.get("file_path") or inp.get("notebook_path")
                        if fp and fp not in files:
                            files.append(fp)
    return prompts, files


def transcript_usage(path) -> dict:
    by_id, boundaries, summaries = {}, 0, 0
    for e in iter_jsonl(path):
        if e.get("subtype") == "compact_boundary":
            boundaries += 1
        elif e.get("isCompactSummary"):
            summaries += 1
        if e.get("type") != "assistant":
            continue
        msg = e.get("message") or {}
        u = msg.get("usage")
        if not isinstance(u, dict):
            continue
        key = msg.get("id") or e.get("uuid") or str(len(by_id))
        by_id[key] = (u, bool(e.get("isSidechain")))
    reqs = list(by_id.values())
    main = [u for u, side in reqs if not side]
    sidechain = len(reqs) - len(main)
    out = {"requests": len(reqs), "sidechain": sidechain, "compactions": boundaries or summaries}
    if not reqs:
        return out

    def g(u, k):
        try:
            return int(u.get(k) or 0)
        except (TypeError, ValueError):
            return 0
    out["output"] = sum(g(u, "output_tokens") for u, _ in reqs)
    inp = sum(g(u, "input_tokens") for u, _ in reqs)
    cr = sum(g(u, "cache_read_input_tokens") for u, _ in reqs)
    cw = sum(g(u, "cache_creation_input_tokens") for u, _ in reqs)
    out["input_total"] = inp + cr + cw
    out["cache_hit"] = (cr / float(inp + cr + cw)) if (inp + cr + cw) else 0.0
    if main:
        last = main[-1]
        out["last"] = {"uncached": g(last, "input_tokens"), "cache_read": g(last, "cache_read_input_tokens"),
                       "cache_write": g(last, "cache_creation_input_tokens")}
    return out


def newest_transcript(root: Path):
    base = Path.home() / ".claude" / "projects"
    if not base.is_dir():
        return None
    cands = []
    for s in {os.getcwd(), str(root), os.environ.get("CLAUDE_PROJECT_DIR") or ""}:
        if s:
            cands.append(base / re.sub(r"[^A-Za-z0-9]", "-", str(Path(s).resolve())))
    files = []
    for d in cands:
        if d.is_dir():
            files += list(d.glob("*.jsonl"))
    if not files:
        return None
    return str(max(files, key=lambda p: p.stat().st_mtime))


# ---------------------------------------------------------------------------- handoff

def bridge_snapshot(ctx: Ctx):
    p = ctx.st("console.json")
    if not p.is_file():
        return None, 0
    data = read_json(p, {})
    try:
        mt = p.stat().st_mtime
    except OSError:
        mt = 0
    return data, mt


def snapshot_error_lines(data: dict, cap=5):
    out = []
    seen = set()
    for c in data.get("compile") or []:
        if str(c.get("type", "")).lower().startswith("error"):
            line = "%s:%s %s" % (c.get("file", "?"), c.get("line", "?"), one_line(c.get("message", "")))
            if line not in seen:
                seen.add(line)
                out.append(clip(line, 200))
    for lg in data.get("logs") or []:
        if str(lg.get("type", "")) in ("Error", "Exception", "Assert"):
            line = "%s ×%s @ %s" % (clip(one_line(lg.get("message", "")), 140), lg.get("count", 1), lg.get("where", "?"))
            if line not in seen:
                seen.add(line)
                out.append(line)
    return out[:cap]


def build_handoff(ctx: Ctx, sid: str, transcript, reason: str):
    old = read_json(ctx.st("handoff.json"), {})
    same = bool(sid) and old.get("session") == sid
    prompts, tfiles = transcript_digest(transcript) if transcript else ([], [])
    files = session_files(ctx, sid) if sid else []
    for fp in tfiles:
        r = ctx.rel(fp) or fp
        if r not in files:
            files.append(r)
    if not prompts and not files and not same:
        return None
    errors = []
    snap, mt = bridge_snapshot(ctx)
    if snap and now() - mt < 86400:
        errors = snapshot_error_lines(snap)
    h = {"session": sid, "t": now(), "reason": reason,
         "prompts": prompts or (old.get("prompts", []) if same else []),
         "files": files or (old.get("files", []) if same else []),
         "errors": errors, "mode": get_mode(ctx)["mode"],
         "note": old.get("note", "") if same else "",
         "compact_summary": old.get("compact_summary", "") if same else ""}
    ctx.ensure_state()
    write_json(ctx.st("handoff.json"), h)
    return h


def render_handoff(ctx: Ctx, h: dict, cap=6000) -> str:
    out = ["# Handoff (saved %s · %s · mode %s)" % (ago(h.get("t")), h.get("reason", "?"), str(h.get("mode", "eco")).upper())]
    if h.get("prompts"):
        out += ["## Last requests"] + ["- " + p for p in h["prompts"]]
    if h.get("files"):
        out += ["## Modified files"] + ["- " + f for f in h["files"][:40]]
    if h.get("errors"):
        out += ["## Unresolved errors (bridge snapshot)"] + ["- " + e for e in h["errors"]]
    if h.get("note"):
        out += ["## Handoff note", h["note"].strip()]
    if h.get("compact_summary"):
        out += ["## Compaction summary (excerpt)", clip(h["compact_summary"].strip(), 2500)]
    if ctx.initialized():
        goal = mem_bullets(ctx, "project.md", "Goal")
        bugs = mem_bullets(ctx, "bugs.md", "Open")
        planned = mem_bullets(ctx, "progress.md", "Planned")
        out.append("## Memory")
        if goal:
            out.append("Goal: " + strip_date(goal[0]))
        if bugs:
            out.append("Open bugs (%d): %s" % (len(bugs), "; ".join(clip(strip_date(b), 90) for b in bugs[:5])))
        if planned:
            out.append("Planned (%d): %s" % (len(planned), "; ".join(clip(strip_date(b), 90) for b in planned[:5])))
    return clip("\n".join(out), cap)


# ---------------------------------------------------------------------------- session context

def session_context(ctx: Ctx, source: str, sid: str, d: dict) -> str:
    mode = get_mode(ctx)["mode"]
    head = "[UnityDev Core %s] %s · Unity %s · %s · %s · mode %s" % (
        VERSION, d.get("product", "?"), d.get("unity", "?"), d.get("pipeline_short", "?"),
        d.get("input_short", "?"), mode.upper())
    if d.get("support") not in ("supported", None):
        head += "\nUnity version note: " + d["support"]
    parts = [head, RULES.replace("{mode}", MODE_RULES[mode]),
             'ud = bash "%s"  (find · errors · recall · remember · status · mode). Call it literally, without shell variables.' % UD_SH.as_posix()]
    if source == "resume":
        parts.append("Session resumed: project summary was loaded earlier in this conversation; `ud recall` if needed.")
        return "\n".join(parts)
    if ctx.initialized():
        parts.append("--- project.md (Tier 1; detail files load on demand) ---\n" + tier1_text(ctx))
    else:
        parts.append("Project memory not initialized: suggest /unitydev:init once (creates .claude/unity-memory/).")
    if source == "compact" and sid:
        files = session_files(ctx, sid)
        if files:
            parts.append("Modified this session: " + ", ".join(files[:25]))
    if source in ("startup", "clear"):
        h = read_json(ctx.st("handoff.json"), {})
        if h and h.get("session") != sid and now() - float(h.get("t", 0)) < HANDOFF_MAX_AGE:
            parts.append("Previous session handoff (%s, %d files touched) available: /unitydev:resume" % (
                ago(h.get("t")), len(h.get("files", []))))
    return "\n".join(parts)


# ---------------------------------------------------------------------------- hooks

def hook_session_start(inp: dict) -> None:
    root = find_root(inp.get("cwd"))
    if not root:
        return
    ctx = Ctx(root)
    source = inp.get("source") or "startup"
    sid = inp.get("session_id") or ""
    record_session(ctx, inp, source)
    if source in ("startup", "clear"):
        m = get_mode(ctx)
        if m["mode"] != "eco" and not m.get("sticky"):
            set_mode(ctx, "eco", False)
    if source == "compact":
        clear_reads(ctx, sid)
    d = refresh_auto_block(ctx) if ctx.initialized() else detect(root)
    text = session_context(ctx, source, sid, d)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


def deny(reason: str, decision="deny") -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                             "permissionDecisionReason": "UnityDev: " + reason}}))


DESTRUCTIVE = [
    (r"\bgit\s+reset\s+[^|;&]*--hard\b", "git reset --hard discards uncommitted work"),
    (r"\bgit\s+clean\s+[^|;&]*-[a-zA-Z]*f", "git clean -f deletes untracked files (new scripts, assets and their .meta)"),
    (r"\bgit\s+push\b[^|;&]*\s(?:--force(?:-with-lease)?|-f)\b", "force push rewrites remote history"),
    (r"\bgit\s+checkout\s+(?:--\s+)?\.(?:\s|$)", "git checkout . discards local changes"),
    (r"\bgit\s+restore\b(?![^|;&]*--staged)", "git restore discards working-tree changes"),
    (r"\bgit\s+stash\s+(?:drop|clear)\b", "drops stashed work"),
    (r"\bgit\s+branch\s+[^|;&]*-D\b", "force-deletes a branch"),
    (r"\brm\s+[^|;&]*\.meta\b", "deleting .meta files breaks GUID references"),
    (r"\brm\b[^|;&]*?[\s/\"'](?:Assets|ProjectSettings|Packages)(?:[/\"'\s]|$)",
     "deletes Unity project content"),
    (r"\b(?:Remove-Item|rmdir|rd|del)\b[^|;&]*\b(?:Assets|ProjectSettings|Packages)\b", "deletes Unity project content"),
]


UD_SAFE_SUBCOMMANDS = {"find", "errors", "recall", "remember", "goal", "forget", "status", "usage", "doctor",
                       "mode", "handoff", "resume", "cleanup", "init", "editor-path", "help", "version"}


def _is_ud_path(token: str) -> bool:
    try:
        a = os.path.normcase(os.path.normpath(token))
        b = os.path.normcase(os.path.normpath(str(UD_SH)))
        return a == b or os.path.normcase(os.path.normpath(UD_SH.as_posix())) == a
    except (TypeError, ValueError):
        return False


def _ud_segment_ok(tokens) -> bool:
    if len(tokens) < 3 or tokens[0] != "bash" or not _is_ud_path(tokens[1]):
        return False
    sub = tokens[2]
    if sub not in UD_SAFE_SUBCOMMANDS:
        return False
    if sub == "doctor" and "--fix-ignore" in tokens:
        return False
    if sub == "init" and "--fix-ignore" in tokens:
        return False
    return True


def ud_auto_allow(cmd: str) -> bool:
    """True only for calls to this plugin's own ud.sh with safe subcommands: plain
    `&&` chains, or one call fed by a quoted heredoc. No variables, substitutions,
    pipes, redirects or other commands."""
    if os.environ.get("UNITYDEV_AUTO_ALLOW") == "0" or "`" in cmd or "$" in cmd:
        return False
    first, body = cmd, None
    if "\n" in cmd.strip():
        lines = cmd.strip().split("\n")
        m = re.search(r"<<-?\s*(['\"])(\w+)\1\s*$", lines[0])
        if not m or lines[-1].strip() != m.group(2) or any(ln.strip() == m.group(2) for ln in lines[1:-1]):
            return False
        first, body = lines[0][:m.start()].rstrip(), lines[1:-1]
    try:
        lex = shlex.shlex(first, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return False
    segments, cur = [], []
    for t in tokens:
        if t == "&&":
            segments.append(cur)
            cur = []
        elif t and set(t) <= set("();<>|&"):
            return False
        else:
            cur.append(t)
    segments.append(cur)
    if body is not None and (len(segments) != 1 or segments[0][-1:] != ["-"]):
        return False
    return all(_ud_segment_ok(seg) for seg in segments)


def hook_pre_tool(inp: dict) -> None:
    if os.environ.get("UNITYDEV_GUARDS") == "0":
        return
    cwd = inp.get("cwd")
    root = find_root(cwd)
    if not root:
        return
    ctx = Ctx(root)
    tool = inp.get("tool_name") or ""
    ti = inp.get("tool_input") or {}
    if tool == "Bash":
        cmd = str(ti.get("command") or "")
        for pat, why in DESTRUCTIVE:
            if re.search(pat, cmd):
                deny("%s. Confirm only if this was explicitly requested." % why, "ask")
                return
        if ud_auto_allow(cmd):
            deny("plugin's own memory/context script (local files only)", "allow")
        return
    fp = ti.get("file_path") or ti.get("notebook_path")
    if not fp:
        return
    rel = ctx.rel(fp, cwd)
    if rel is None:
        return
    parts = rel.split("/")
    first = parts[0].lower()
    ext = os.path.splitext(rel)[1].lower()
    absp = ctx.abspath(fp, cwd)

    if tool == "Read":
        ranged = ti.get("offset") is not None or ti.get("limit") is not None
        if first in GENERATED_DIRS and not rel.lower().startswith("library/packagecache/") and not ranged:
            deny("%s is in the generated %s/ folder. Use `ud errors` for logs; if troubleshooting really "
                 "needs this file, Read a targeted range (offset/limit)." % (rel, parts[0]))
            return
        if ext in BINARY_EXT:
            deny("%s is a binary asset. Inspect its .meta (import settings) or Grep its GUID in "
                 "scenes/prefabs instead." % rel)
            return
        try:
            st = absp.stat()
        except OSError:
            return
        if ext in SERIALIZED_EXT and st.st_size > LARGE_SERIALIZED_BYTES and ti.get("limit") is None:
            deny("%s is a %d KB serialized YAML file. Grep for the GameObject name, script GUID or fileID "
                 "first, then Read with offset+limit." % (rel, st.st_size // 1024))
            return
        if os.environ.get("UNITYDEV_READ_DEDUP") != "0":
            rec = read_json(ctx.st("reads.json"), {}).get(reads_key(inp), {}).get(rel)
            cur = [int(st.st_mtime), st.st_size, ti.get("offset"), ti.get("limit")]
            if rec == cur:
                deny("%s is unchanged since you read this same range earlier in this session, so it is "
                     "already in context. If it was dropped from context, Read it again with an explicit "
                     "offset." % rel)
        return

    if tool in EDIT_TOOLS:
        if first in GENERATED_DIRS:
            deny("%s is inside the generated %s/ folder; Unity overwrites it. Edit the source asset or "
                 "script instead." % (rel, parts[0]))
            return
        if ext == ".meta":
            deny("Editing %s can change GUIDs/import settings and break references." % rel, "ask")
            return
        if first == "projectsettings" or rel in ("Packages/manifest.json", "Packages/packages-lock.json"):
            deny("%s is a project-wide setting/package change." % rel, "ask")
            return
        if tool == "Write" and ext == ".cs" and absp.is_file():
            try:
                n = read_text(absp).count("\n")
            except OSError:
                n = 0
            if n > REWRITE_NUDGE_LINES:
                sid = inp.get("session_id") or ""
                g = read_json(ctx.st("guard.json"), {})
                s = g.get(sid) or {"t": now()}
                if not s.get(rel):
                    s[rel] = 1
                    s["t"] = now()
                    g[sid] = s
                    ctx.ensure_state()
                    write_json(ctx.st("guard.json"), prune_sessions(g), compact=True)
                    deny("%s already exists (%d lines). Prefer Edit with targeted patches to save output "
                         "tokens and keep unrelated code intact. If a full rewrite is genuinely required, "
                         "repeat this Write unchanged." % (rel, n))


def hook_post_tool(inp: dict) -> None:
    cwd = inp.get("cwd")
    root = find_root(cwd)
    if not root:
        return
    ctx = Ctx(root)
    tool = inp.get("tool_name") or ""
    ti = inp.get("tool_input") or {}
    fp = ti.get("file_path") or ti.get("notebook_path")
    if not fp:
        return
    rel = ctx.rel(fp, cwd)
    if rel is None:
        return
    sid = inp.get("session_id") or ""
    if tool == "Read":
        if os.environ.get("UNITYDEV_READ_DEDUP") == "0":
            return
        try:
            st = ctx.abspath(fp, cwd).stat()
        except OSError:
            return
        ctx.ensure_state()
        p = ctx.st("reads.json")
        data = read_json(p, {})
        k = reads_key(inp)
        e = data.get(k) or {}
        e[rel] = [int(st.st_mtime), st.st_size, ti.get("offset"), ti.get("limit")]
        if len(e) > 400:
            e = dict(list(e.items())[-400:])
        e["t"] = now()
        data[k] = e
        write_json(p, prune_sessions(data, 6), compact=True)
        return
    if tool in EDIT_TOOLS:
        record_session(ctx, inp)
        add_edit(ctx, sid, rel)
        index_update_file(ctx, rel)


def hook_pre_compact(inp: dict) -> None:
    root = find_root(inp.get("cwd"))
    if not root:
        return
    ctx = Ctx(root)
    sid = inp.get("session_id") or ""
    record_session(ctx, inp)
    h = build_handoff(ctx, sid, inp.get("transcript_path"), "pre-compact (%s)" % (inp.get("trigger") or "auto"))
    clear_reads(ctx, sid)
    msg = COMPACT_INSTRUCTIONS
    if h and h.get("files"):
        msg += "\nFiles modified this session: " + ", ".join(h["files"][:25])
    print(msg)


def hook_post_compact(inp: dict) -> None:
    root = find_root(inp.get("cwd"))
    if not root:
        return
    ctx = Ctx(root)
    summary = str(inp.get("compact_summary") or "")
    if not summary.strip():
        return
    sid = inp.get("session_id") or ""
    h = read_json(ctx.st("handoff.json"), {})
    if h.get("session") != sid:
        h = build_handoff(ctx, sid, inp.get("transcript_path"), "post-compact") or {"session": sid, "t": now(), "reason": "post-compact"}
    h["compact_summary"] = clip(scrub(summary)[0], 8000)
    h["t"] = now()
    ctx.ensure_state()
    write_json(ctx.st("handoff.json"), h)


def hook_session_end(inp: dict) -> None:
    root = find_root(inp.get("cwd"))
    if not root:
        return
    ctx = Ctx(root)
    build_handoff(ctx, inp.get("session_id") or "", inp.get("transcript_path"), "session end (%s)" % (inp.get("reason") or "exit"))


HOOKS = {"session-start": hook_session_start, "pre-tool": hook_pre_tool, "post-tool": hook_post_tool,
         "pre-compact": hook_pre_compact, "post-compact": hook_post_compact, "session-end": hook_session_end}


def run_hook(name: str) -> None:
    raw = sys.stdin.read() if not sys.stdin.isatty() else "{}"
    try:
        inp = json.loads(raw or "{}")
    except ValueError:
        inp = {}
    if not isinstance(inp, dict):
        inp = {}
    fn = HOOKS.get(name)
    if not fn:
        return
    try:
        fn(inp)
    except Exception:  # never break the session; keep a small log for `ud doctor`
        try:
            root = find_root(inp.get("cwd"))
            if root:
                ctx = Ctx(root)
                ctx.ensure_state()
                log = ctx.st("hook-errors.log")
                prev = read_text(log)[-20000:]
                write_text(log, prev + "[%s] %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), name, traceback.format_exc()))
        except Exception:
            pass


# ---------------------------------------------------------------------------- errors

def editor_log_path() -> Path:
    env = os.environ.get("UNITYDEV_EDITOR_LOG")
    if env:
        return Path(env)
    if sys.platform.startswith("win"):
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Unity" / "Editor" / "Editor.log"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "Unity" / "Editor.log"
    return Path.home() / ".config" / "unity3d" / "Editor.log"


def parse_log(text: str, root=None, warnings=False, editor_log=False):
    lines = text.splitlines()
    rel_root = str(root).replace("\\", "/").rstrip("/") + "/" if root else None

    def relf(f):
        f = f.replace("\\", "/")
        if rel_root and f.lower().startswith(rel_root.lower()):
            f = f[len(rel_root):]
        return f
    comp_idx = [i for i, ln in enumerate(lines) if COMPILE_RE.search(ln)]
    last_reload = max([i for i, ln in enumerate(lines) if any(mk in ln for mk in RELOAD_MARKERS)] or [-1])
    stale = 0
    # Compile errors printed before the last successful domain reload are already fixed.
    window_start = max(last_reload, 0) if editor_log else 0
    compile_msgs = {}
    for i in comp_idx:
        m = COMPILE_RE.search(lines[i])
        sev = m.group("sev")
        key = (relf(m.group("file")), m.group("line"), m.group("code"), m.group("msg"))
        if i < window_start:
            if sev == "error":
                stale += 1
            continue
        e = compile_msgs.setdefault(key, {"sev": sev, "col": m.group("col"), "n": 0})
        e["n"] += 1
    runtime = {}
    for i, ln in enumerate(lines):
        m = EXC_RE.match(ln.strip())
        sm = SHADER_RE.match(ln.strip())
        if not m and not sm and "The referenced script" not in ln and not ln.startswith("Assertion failed"):
            continue
        if m and COMPILE_RE.search(ln):
            continue
        where = "?"
        for nxt in lines[i + 1:i + 12]:
            am = AT_RE.search(nxt)
            if am:
                where = am.group("loc")
                break
        if m:
            key = ("X", m.group("type"), clip(one_line(m.group("msg")), 200), where)
        elif sm:
            key = ("S", "Shader", "%s: %s" % (sm.group("shader"), clip(one_line(sm.group("msg")), 160)), "")
        else:
            key = ("M", "Unity", clip(one_line(ln), 200), where)
        runtime[key] = runtime.get(key, 0) + 1
    errs = [(k, v) for k, v in compile_msgs.items() if v["sev"] == "error"]
    warns = [(k, v) for k, v in compile_msgs.items() if v["sev"] == "warning"]
    out = []
    for (f, line, code, msg), v in errs:
        out.append("E %s %s:%s:%s %s%s" % (code, f, line, v["col"], clip(msg, 220), " (×%d)" % v["n"] if v["n"] > 1 else ""))
    if warnings:
        for (f, line, code, msg), v in warns:
            out.append("W %s %s:%s %s" % (code, f, line, clip(msg, 160)))
    for (kind, typ, msg, where), n in sorted(runtime.items(), key=lambda kv: -kv[1]):
        out.append("X %s ×%d%s — %s" % (typ, n, " @ " + where if where and where != "?" else "", msg))
    summary = "compile: %d error(s), %d warning(s) unique" % (len(errs), len(warns))
    if stale:
        summary += " · %d older error line(s) before the last successful reload ignored" % stale
    summary += " · runtime/other: %d unique (%d total)" % (len(runtime), sum(runtime.values()))
    if warns and not warnings:
        summary += " · warnings hidden (--warnings)"
    return summary, out


def cmd_errors(ctx, args) -> int:
    warnings = "--warnings" in args
    use_log = "--log" in args
    cap = 30
    if "--max" in args:
        try:
            cap = int(args[args.index("--max") + 1])
        except (IndexError, ValueError):
            pass
    pos = [a for a in args if not a.startswith("--") and not re.fullmatch(r"\d+", a)]
    root = ctx.root if ctx else None
    if pos:
        src = pos[0]
        text = sys.stdin.read() if src == "-" else read_text(src)
        if not text and src != "-":
            print("Cannot read %s" % src)
            return 1
        summary, out = parse_log(text, root, warnings)
        label = "stdin" if src == "-" else src
    else:
        snap, mt = bridge_snapshot(ctx) if ctx else (None, 0)
        if snap and not use_log:
            out, seen, n_err = [], set(), 0
            for c in snap.get("compile") or []:
                raw = one_line(c.get("message", ""))
                m = COMPILE_RE.search(raw)
                is_err = str(c.get("type", "")).lower().startswith("error")
                if not is_err and not warnings:
                    continue
                code, msg = (m.group("code"), m.group("msg")) if m else ("", raw)
                f = (c.get("file") or (m.group("file") if m else "?")).replace("\\", "/")
                key = (f, c.get("line"), code, msg)
                if key in seen:
                    continue
                seen.add(key)
                n_err += is_err
                out.append("%s %s%s:%s %s" % ("E" if is_err else "W", code + " " if code else "", f, c.get("line", "?"), clip(msg, 220)))
            logs = snap.get("logs") or []
            for lg in sorted(logs, key=lambda x: -int(x.get("count", 1) or 1)):
                if lg.get("type") == "Warning" and not warnings:
                    continue
                out.append("X %s ×%s%s — %s" % (lg.get("type", "?"), lg.get("count", 1),
                                                " @ " + lg["where"] if lg.get("where") else "", clip(one_line(lg.get("message", "")), 200)))
            state = " (compiling…)" if snap.get("compiling") else ""
            summary = "compile: %d error(s)%s · console: %d unique entries" % (n_err, state, len(logs))
            label = "Editor bridge snapshot (%s)" % ago(mt)
        else:
            p = editor_log_path()
            if not p.is_file():
                print("No Editor.log at %s and no bridge snapshot. Pass a log file or '-' for stdin, "
                      "or install the bridge: ud bridge install" % p)
                return 1
            size = p.stat().st_size
            with open(p, "rb") as f:
                f.seek(max(0, size - 4 * 1024 * 1024))
                text = f.read().decode("utf-8", errors="replace")
            summary, out = parse_log(text, root, warnings, editor_log=True)
            label = "Editor.log (%s, shared by all open editors; heuristic)" % ago(p.stat().st_mtime)
    print("Source: %s\n%s" % (label, summary))
    for ln in out[:cap]:
        print(ln)
    if len(out) > cap:
        print("(+%d more: --max N)" % (len(out) - cap))
    if not out:
        print("No errors found.")
    return 0


# ---------------------------------------------------------------------------- environment

def editor_candidates(ver: str):
    c = []
    env = os.environ.get("UNITY_EDITOR_PATH")
    if env:
        c.append(Path(env))
    home = Path.home()
    bases = []
    if sys.platform.startswith("win"):
        bases.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Unity" / "Hub" / "Editor")
        hubcfg = Path(os.environ.get("APPDATA", str(home))) / "UnityHub" / "secondaryInstallPath.json"
        tail = Path("Editor") / "Unity.exe"
    elif sys.platform == "darwin":
        bases.append(Path("/Applications/Unity/Hub/Editor"))
        hubcfg = home / "Library" / "Application Support" / "UnityHub" / "secondaryInstallPath.json"
        tail = Path("Unity.app") / "Contents" / "MacOS" / "Unity"
    else:
        bases.append(home / "Unity" / "Hub" / "Editor")
        hubcfg = home / ".config" / "UnityHub" / "secondaryInstallPath.json"
        tail = Path("Editor") / "Unity"
    try:
        extra = json.loads(read_text(hubcfg) or '""')
        if isinstance(extra, str) and extra:
            bases.insert(0, Path(extra))
    except ValueError:
        pass
    c += [b / ver / tail for b in bases]
    return c


def editor_path(ver: str):
    for p in editor_candidates(ver):
        if p.is_file():
            return p
    return None


def git_ignores_library(root: Path):
    if not shutil.which("git"):
        return None
    try:
        r = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", "Library/"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(r.returncode)


IGNORE_FILE = ("# UnityDev Core: keep code search out of Unity-generated folders (ripgrep honors .ignore)\n"
               "/[Ll]ibrary/\n/[Tt]emp/\n/[Oo]bj/\n/[Ll]ogs/\n/[Bb]uild/\n/[Bb]uilds/\n/[Uu]ser[Ss]ettings/\n/.vs/\n")


def bridge_installed(root: Path):
    p = root / "Assets" / "Editor" / "UnityDev" / "UnityDevBridge.cs"
    return p if p.is_file() else None


def doctor_lines(ctx: Ctx, d=None, fix_ignore=False):
    root = ctx.root
    d = d or detect(root)
    out = []

    def add(level, text):
        out.append("%-4s %s" % (level, text))
    add("OK", "Python %d.%d.%d" % sys.version_info[:3])
    add("OK" if d["support"] == "supported" else "WARN", "Unity %s: %s" % (d["unity"], d["support"]))
    if ctx.initialized():
        tok = est_tokens(read_text(ctx.mem / "project.md"))
        add("OK" if tok <= TIER1_TOKEN_BUDGET else "WARN", "project.md ~%d tokens (Tier-1 budget %d)" % (tok, TIER1_TOKEN_BUDGET))
    else:
        add("INFO", "Project memory not initialized (/unitydev:init)")
    gi = git_ignores_library(root)
    has_ignore = "ibrary" in read_text(root / ".ignore") or "ibrary" in read_text(root / ".rgignore")
    if gi is True or has_ignore:
        add("OK", "Search hygiene: Library/ excluded from code search")
    else:
        if fix_ignore and not (root / ".ignore").exists():
            write_text(root / ".ignore", IGNORE_FILE)
            add("OK", "Search hygiene: wrote .ignore (Library/, Temp/, Obj/, Logs/, Build(s)/, UserSettings/)")
        else:
            add("WARN", "Library/ is not git-ignored: Grep may scan generated files. Fix: standard Unity "
                        ".gitignore, or `ud doctor --fix-ignore` to write a .ignore file")
    if (root / "Temp" / "UnityLockfile").exists():
        add("INFO", "Unity Editor appears open on this project: batchmode runs will fail; use the bridge/Editor.log")
    b = bridge_installed(root)
    if b:
        snap, mt = bridge_snapshot(ctx)
        add("OK", "Editor bridge installed" + (" (snapshot %s)" % ago(mt) if snap else " (no snapshot yet: open/recompile in Unity)"))
    else:
        add("INFO", "Editor bridge not installed (optional): `ud bridge install` for exact console/compile errors")
    ep = editor_path(d["unity"])
    add("OK" if ep else "INFO", "Unity editor for batchmode: %s" % (ep or "not found (set UNITY_EDITOR_PATH)"))
    csproj = list(root.glob("*.csproj"))
    dotnet = shutil.which("dotnet")
    if csproj and dotnet:
        add("OK", "Static compile check available: dotnet build <csproj> (IDE-generated project files)")
    else:
        add("INFO", "Static compile check unavailable (%s)" % ("no .csproj: generate from Unity's External Tools" if not csproj else "dotnet SDK not found"))
    if os.environ.get("UNITYDEV_GUARDS") == "0":
        add("INFO", "Guards disabled (UNITYDEV_GUARDS=0)")
    log = ctx.st("hook-errors.log")
    if log.is_file() and now() - log.stat().st_mtime < 7 * 86400:
        add("WARN", "Hook errors logged recently: %s" % log.relative_to(root).as_posix())
    return out


# ---------------------------------------------------------------------------- commands

def cmd_init(ctx: Ctx, args) -> int:
    fresh = ensure_initialized(ctx, quiet=True)
    idx, changed, removed = index_refresh(ctx, full="--full" in args)
    d = refresh_auto_block(ctx, force=True)
    print("UnityDev memory %s at %s" % ("created" if fresh else "refreshed", MEM_REL.as_posix()))
    print("Index: %d C# files (%d updated)" % (len(idx.get("files", {})), changed))
    print("--- project.md (auto block) ---")
    print(render_auto_block(d, idx))
    arch = [b for b in mem_bullets(ctx, "architecture.md")]
    print("--- architecture.md: %s ---" % ("%d entries" % len(arch) if arch else "empty"))
    print("--- doctor ---")
    for ln in doctor_lines(ctx, d, fix_ignore="--fix-ignore" in args):
        print(ln)
    return 0


def cmd_status(ctx: Ctx, args) -> int:
    if not ctx.initialized():
        d = detect(ctx.root)
        print("UnityDev status: %s · Unity %s · %s (memory not initialized: /unitydev:init)" % (d["product"], d["unity"], d["pipeline_short"]))
        return 0
    d = refresh_auto_block(ctx)
    m = get_mode(ctx)
    print("UnityDev status: %s · Unity %s · %s · %s · mode %s%s" % (
        d["product"], d["unity"], d["pipeline_short"], d["input_short"], m["mode"].upper(), " (kept)" if m.get("sticky") else ""))
    goal = mem_bullets(ctx, "project.md", "Goal")
    print("Goal: %s" % (strip_date(goal[0]) if goal else "unset"))
    done = mem_bullets(ctx, "progress.md", "Done")
    planned = mem_bullets(ctx, "progress.md", "Planned")
    bugs = mem_bullets(ctx, "bugs.md", "Open")
    print("Progress: %d done · %d planned · %d open bug(s)" % (len(done), len(planned), len(bugs)))
    for b in bugs[:5]:
        print("  bug: %s" % clip(strip_date(b), 110))
    for p in planned[:5]:
        print("  next: %s" % clip(strip_date(p), 110))
    sess = read_json(ctx.st("session.json"), {})
    files = session_files(ctx, sess.get("session_id", "")) if sess else []
    print("This session: %d file(s) modified%s" % (len(files), (": " + ", ".join(files[:10])) if files else ""))
    h = read_json(ctx.st("handoff.json"), {})
    print("Handoff: %s" % ("saved %s (%s)" % (ago(h.get("t")), h.get("reason")) if h else "none"))
    total = 0
    sizes = []
    for name in MEMORY_FILES:
        t = est_tokens(read_text(ctx.mem / name))
        total += t
        sizes.append("%s %d" % (name.replace(".md", ""), t))
    print("Memory (~tokens, estimate): %s · total ~%d (only project.md is auto-loaded)" % (", ".join(sizes), total))
    idx = read_json(ctx.mem / "file-index.json", {})
    print("Index: %d C# files, updated %s" % (len(idx.get("files", {})), ago(idx.get("updated"))))
    snap, mt = bridge_snapshot(ctx)
    if snap:
        errs = snapshot_error_lines(snap, cap=50)
        print("Editor bridge: %d error line(s) in snapshot (%s)" % (len(errs), ago(mt)))
    return 0


def cmd_usage(ctx: Ctx, args) -> int:
    sess = read_json(ctx.st("session.json"), {})
    tp = sess.get("transcript_path")
    if not tp or not Path(tp).is_file():
        tp = newest_transcript(ctx.root)
    print("UnityDev usage report")
    if tp and Path(tp).is_file():
        u = transcript_usage(tp)
        print("Measured (API usage recorded in the local session transcript, updated %s):" % ago(Path(tp).stat().st_mtime))
        if u.get("last"):
            last = u["last"]
            tot = last["uncached"] + last["cache_read"] + last["cache_write"]
            print("  Context sent with the last request: %s tokens (uncached %s · cache read %s · cache write %s)" % (
                "{:,}".format(tot), "{:,}".format(last["uncached"]), "{:,}".format(last["cache_read"]), "{:,}".format(last["cache_write"])))
        if u.get("requests"):
            print("  This session: %d model request%s%s · %s output tokens · %d compaction(s)" % (
                u["requests"], "" if u["requests"] == 1 else "s", " (%d by subagents)" % u["sidechain"] if u.get("sidechain") else "",
                "{:,}".format(u.get("output", 0)), u["compactions"]))
            print("  Prompt-cache hit rate (input tokens): %d%%" % round(100 * u.get("cache_hit", 0)))
        else:
            print("  No usage entries recorded yet.")
    else:
        print("Measured: no session transcript found (it is recorded by the SessionStart hook).")
    print("Estimated (chars/4):")
    if ctx.initialized():
        d = read_json(ctx.st("detect.json"), {}).get("d") or detect(ctx.root)
        inj = session_context(ctx, "startup", "", d)
        print("  UnityDev session-start injection: ~%d tokens (once per session start / compaction)" % est_tokens(inj))
        total = sum(est_tokens(read_text(ctx.mem / n)) for n in MEMORY_FILES)
        print("  Memory files on disk: ~%d tokens (detail files load only on demand)" % total)
    else:
        print("  Memory not initialized.")
    print("Not visible to plugins: plan limits, remaining allowance, context-window size. Use /usage and /context.")
    return 0


def cmd_recall(ctx: Ctx, terms) -> int:
    if not ctx.initialized():
        print("Project memory not initialized: run /unitydev:init.")
        return 0
    if not terms:
        m = get_mode(ctx)
        goal = mem_bullets(ctx, "project.md", "Goal")
        print("Mode: %s · Goal: %s" % (m["mode"].upper(), strip_date(goal[0]) if goal else "unset"))
        for title, name, sec, cap in (("Constraints", "project.md", "Constraints", 6),
                                      ("Open bugs", "bugs.md", "Open", 8),
                                      ("Planned", "progress.md", "Planned", 8)):
            items = mem_bullets(ctx, name, sec)
            if items:
                print("%s (%d): %s" % (title, len(items), "; ".join(clip(strip_date(x), 100) for x in items[:cap])))
        dec = mem_bullets(ctx, "decisions.md")
        if dec:
            print("Recent decisions: " + "; ".join(clip(strip_date(x), 110) for x in dec[-5:]))
        h = read_json(ctx.st("handoff.json"), {})
        if h:
            print("Handoff: saved %s → /unitydev:resume" % ago(h.get("t")))
        sizes = ["%s ~%d tok" % (n, est_tokens(read_text(ctx.mem / n))) for n in ("architecture.md", "systems.md", "preferences.md")]
        print("Detail files (load only if relevant): " + ", ".join(sizes))
        return 0
    lows = [t.lower() for t in terms]
    hits = []
    for name in MEMORY_FILES:
        sec = ""
        for ln in read_text(ctx.mem / name).split("\n"):
            if ln.startswith("## "):
                sec = ln[3:].strip()
            s = ln.strip()
            if not s or s.startswith("<!--") or s.startswith("#"):
                continue
            if any(t in s.lower() for t in lows):
                hits.append("%s%s: %s" % (name, "/" + sec if sec else "", clip(s, 220)))
    print("Memory matches (%d):" % len(hits))
    for h in hits[:40]:
        print("  " + h)
    if len(hits) > 40:
        print("  (+%d more)" % (len(hits) - 40))
    idx, _, _ = index_refresh(ctx)
    code = find_matches(idx, terms, cap=12)
    print("Code index matches (%d shown):" % len([c for c in code if not c.startswith("(+")]))
    for c in code:
        print("  " + c)
    return 0


def cmd_find(ctx: Ctx, terms) -> int:
    if not terms:
        print("Usage: ud find <TypeName|path-part|base:BaseType> [...]")
        return 1
    idx, changed, removed = index_refresh(ctx)
    res = find_matches(idx, terms)
    print("\n".join(res) if res else "No matches in %d indexed C# files (Assets/ and embedded packages)." % len(idx.get("files", {})))
    return 0


def cmd_mode(ctx: Ctx, args) -> int:
    pos = [a.lower() for a in args if not a.startswith("--")]
    keep = "--keep" in args or "keep" in pos
    pos = [a for a in pos if a != "keep"]
    if pos:
        if pos[0] not in MODE_RULES:
            print("Unknown mode '%s' (eco, balanced, max)" % pos[0])
            return 1
        m = set_mode(ctx, pos[0], keep or pos[0] == "eco")
    else:
        m = get_mode(ctx)
    lasting = "kept until changed" if m.get("sticky") or m["mode"] == "eco" else "until this task is done, then ECO"
    print("Mode: %s (%s)\n%s" % (m["mode"].upper(), lasting, MODE_RULES[m["mode"]]))
    return 0


def cmd_handoff(ctx: Ctx, args) -> int:
    note = ""
    if "-" in args:
        note = sys.stdin.read()
    elif args:
        note = " ".join(args)
    sess = read_json(ctx.st("session.json"), {})
    sid = sess.get("session_id", "")
    h = build_handoff(ctx, sid, sess.get("transcript_path"), "manual (/unitydev:compact)") or {
        "session": sid, "t": now(), "reason": "manual (/unitydev:compact)", "mode": get_mode(ctx)["mode"]}
    if note.strip():
        note, n = scrub(note.strip())
        h["note"] = clip(note, 3000)
        if n:
            print("Note: redacted %d secret-like value(s)." % n)
    h["t"] = now()
    ctx.ensure_state()
    write_json(ctx.st("handoff.json"), h)
    print("Handoff saved to %s/.state/handoff.json (%d files, %d chars of notes)." % (
        MEM_REL.as_posix(), len(h.get("files", [])), len(h.get("note", ""))))
    print("Next: run /compact to free context now, or /unitydev:resume in a later session.")
    return 0


def cmd_resume(ctx: Ctx, args) -> int:
    h = read_json(ctx.st("handoff.json"), {})
    if not h:
        print("No handoff saved yet for this project.")
        if ctx.initialized():
            cmd_recall(ctx, [])
        return 0
    print(render_handoff(ctx, h))
    return 0


def cmd_cleanup(ctx: Ctx, args) -> int:
    dry = "--dry-run" in args
    if not ctx.initialized():
        print("Project memory not initialized.")
        return 0
    report = []
    for name in MEMORY_FILES:
        p = ctx.mem / name
        if not p.is_file():
            continue
        lines = read_text(p).split("\n")
        out, seen, in_auto, dropped = [], set(), False, 0
        for ln in lines:
            if ln.startswith(AUTO_BEGIN[:24]):
                in_auto = True
            if not in_auto and ln.lstrip().startswith("-"):
                k = norm(ln)
                s = ln.strip()
                if "[obsolete]" in s.lower() or re.fullmatch(r"-\s*~~.*~~\s*", s) or (k and k in seen):
                    dropped += 1
                    continue
                if k:
                    seen.add(k)
            if ln.startswith(AUTO_END):
                in_auto = False
            out.append(ln)
        for sec, keep in (("Resolved", 25), ("Done", 30)):
            r = section_range(out, sec)
            if r:
                idxs = [i for i in range(r[0], r[1]) if out[i].lstrip().startswith("-")]
                extra = idxs[:-keep] if len(idxs) > keep else []
                for i in reversed(extra):
                    out.pop(i)
                if extra:
                    report.append("%s: pruned %d old '%s' entries (kept newest %d)" % (name, len(extra), sec, keep))
        if dropped:
            report.append("%s: removed %d duplicate/obsolete entr%s" % (name, dropped, "y" if dropped == 1 else "ies"))
        if (dropped or len(out) != len(lines)) and not dry:
            save_mem(p, out)
    missing = []
    for name in MEMORY_FILES:
        in_auto = False
        for ln in read_text(ctx.mem / name).split("\n"):
            if ln.startswith(AUTO_BEGIN[:24]):
                in_auto = True
            if ln.startswith(AUTO_END):
                in_auto = False
                continue
            if in_auto:
                continue
            for ref in re.findall(r"\b((?:Assets|Packages)/[\w ./-]+?\.(?:cs|unity|prefab|asset|shader|hlsl|asmdef))\b", ln):
                if not (ctx.root / ref).exists():
                    missing.append("%s: %s (missing %s)" % (name, clip(ln.strip(), 120), ref))
    idx, changed, removed = index_refresh(ctx)
    if removed:
        report.append("file-index.json: dropped %d deleted file(s)" % removed)
    for key, keep in (("edits.json", 4), ("reads.json", 6), ("guard.json", 4)):
        p = ctx.st(key)
        data = read_json(p, {})
        pr = prune_sessions(data, keep)
        if len(pr) != len(data) and not dry:
            write_json(p, pr, compact=key != "edits.json")
            report.append(".state/%s: pruned old sessions" % key)
    tok = est_tokens(read_text(ctx.mem / "project.md"))
    print(("Cleanup (dry run)" if dry else "Cleanup") + ": " + ("; ".join(report) if report else "nothing to remove"))
    print("project.md ~%d tokens (budget %d)%s" % (tok, TIER1_TOKEN_BUDGET, " OVER BUDGET: condense Notes/Constraints" if tok > TIER1_TOKEN_BUDGET else ""))
    if missing:
        print("Possibly obsolete (reference files that no longer exist):")
        for m in missing[:20]:
            print("  " + m)
    return 0


def cmd_bridge(ctx: Ctx, args) -> int:
    action = args[0] if args else "status"
    src_dir = PLUGIN_ROOT / "integrations" / "editor-bridge"
    dst_dir = ctx.root / "Assets" / "Editor" / "UnityDev"
    names = ["UnityDevBridge.cs", "UnityDev.Bridge.Editor.asmdef"]
    if action == "install":
        dst_dir.mkdir(parents=True, exist_ok=True)
        for n in names:
            src, dst = src_dir / n, dst_dir / n
            if dst.is_file() and read_text(dst) == read_text(src):
                continue
            if dst.is_file() and "--force" not in args:
                print("%s exists and differs (use --force to overwrite)" % dst.relative_to(ctx.root).as_posix())
                return 1
            shutil.copyfile(str(src), str(dst))
        print("Bridge installed in Assets/Editor/UnityDev/ (Editor-only assembly; Unity creates the .meta files). "
              "After Unity recompiles, `ud errors` reads %s/.state/console.json. Menu: Tools > UnityDev." % MEM_REL.as_posix())
        return 0
    if action == "uninstall":
        removed = 0
        for n in names:
            for p in (dst_dir / n, dst_dir / (n + ".meta")):
                if p.is_file():
                    p.unlink()
                    removed += 1
        try:
            if dst_dir.is_dir() and not any(dst_dir.iterdir()):
                dst_dir.rmdir()
                meta = dst_dir.parent / "UnityDev.meta"
                if meta.is_file():
                    meta.unlink()
        except OSError:
            pass
        print("Bridge removed (%d files)." % removed)
        return 0
    snap, mt = bridge_snapshot(ctx)
    print("Bridge: %s%s" % ("installed" if bridge_installed(ctx.root) else "not installed",
                            ", snapshot %s" % ago(mt) if snap else ""))
    return 0


HELP = """UnityDev Core %s: ud <command>
  init [--full] [--fix-ignore]  detect project, create/refresh .claude/unity-memory, index scripts, doctor
  status | usage | doctor [--fix-ignore]
  recall [terms...]             Tier-2 overview, or search memory + code index
  remember <kind> <text|->      kinds: %s
  forget <substring> [--dry-run]
  find <Type|path|base:Type>    locate scripts via the incremental code index
  errors [file|-] [--log] [--warnings] [--max N]   deduplicated compile/console errors
  mode [eco|balanced|max] [--keep]
  handoff [note|-]  ·  resume  ·  cleanup [--dry-run]
  bridge [install|uninstall|status] [--force]  ·  editor-path
  hook <session-start|pre-tool|post-tool|pre-compact|post-compact|session-end>  (internal)""" % (VERSION, " ".join(KINDS))


def main(argv) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(HELP)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "hook":
        run_hook(args[0] if args else "")
        return 0
    if cmd == "version":
        print(VERSION)
        return 0
    root = find_root()
    if root is None:
        if cmd == "errors" and args and args[0] != "--log":
            return cmd_errors(None, args)
        print("UnityDev: no Unity project found from %s (looked for ProjectSettings/ProjectVersion.txt; "
              "set UNITYDEV_PROJECT to override)." % os.getcwd())
        return 1
    ctx = Ctx(root)
    if cmd == "init":
        return cmd_init(ctx, args)
    if cmd == "status":
        return cmd_status(ctx, args)
    if cmd == "usage":
        return cmd_usage(ctx, args)
    if cmd == "doctor":
        for ln in doctor_lines(ctx, fix_ignore="--fix-ignore" in args):
            print(ln)
        return 0
    if cmd == "recall":
        return cmd_recall(ctx, args)
    if cmd in ("remember", "goal"):
        if cmd == "goal":
            args = ["goal"] + args
        if len(args) < 2:
            print("Usage: ud remember <kind> <text|->  (kinds: %s)" % " ".join(KINDS))
            return 1
        text = sys.stdin.read() if args[1] == "-" else " ".join(args[1:])
        print(remember(ctx, args[0], text))
        return 0
    if cmd == "forget":
        pos = [a for a in args if a != "--dry-run"]
        print(forget(ctx, " ".join(pos), dry="--dry-run" in args))
        return 0
    if cmd == "find":
        return cmd_find(ctx, args)
    if cmd == "errors":
        return cmd_errors(ctx, args)
    if cmd == "mode":
        return cmd_mode(ctx, args)
    if cmd == "handoff":
        return cmd_handoff(ctx, args)
    if cmd == "resume":
        return cmd_resume(ctx, args)
    if cmd == "cleanup":
        return cmd_cleanup(ctx, args)
    if cmd == "bridge":
        return cmd_bridge(ctx, args)
    if cmd == "editor-path":
        d = detect(root)
        p = editor_path(d["unity"])
        print(p if p else "Unity %s editor not found (checked: %s). Set UNITY_EDITOR_PATH." % (
            d["unity"], "; ".join(str(c) for c in editor_candidates(d["unity"]))))
        return 0 if p else 1
    print("Unknown command '%s'.\n%s" % (cmd, HELP))
    return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    sys.exit(main(sys.argv[1:]))
