"""UnityDev Core tests: memory system, detection, index, hooks, guards, handoffs, usage, errors.

Run: python3 -m unittest discover -s tests -v   (from the repository root)
Each test builds a throwaway fake Unity project and runs scripts/ud.sh exactly
as Claude Code would (stdin JSON for hooks), with HOME isolated.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UD_SH = REPO / "plugins" / "unitydev" / "scripts" / "ud.sh"
BIG = 300 * 1024


def write(p: Path, text: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def make_project(base: Path) -> Path:
    root = base / "TurboRally"
    write(root / "ProjectSettings/ProjectVersion.txt",
          "m_EditorVersion: 6000.0.23f1\nm_EditorVersionWithRevision: 6000.0.23f1 (1c4764c07fb4)\n")
    write(root / "Packages/manifest.json", json.dumps({"dependencies": {
        "com.unity.render-pipelines.universal": "17.0.3",
        "com.unity.inputsystem": "1.11.2",
        "com.unity.cinemachine": "3.1.2",
        "com.unity.ai.navigation": "2.0.4",
        "com.unity.test-framework": "1.4.5",
        "com.unity.ugui": "2.0.0",
        "com.unity.modules.physics": "1.0.0",
        "com.example.tool": "https://github.com/example/tool.git#v1"}}))
    write(root / "Packages/packages-lock.json", json.dumps({"dependencies": {
        "com.unity.render-pipelines.universal": {"version": "17.0.3"},
        "com.unity.render-pipelines.core": {"version": "17.0.3"},
        "com.unity.inputsystem": {"version": "1.11.2"},
        "com.unity.cinemachine": {"version": "3.1.2"},
        "com.unity.burst": {"version": "1.8.18"}}}))
    write(root / "ProjectSettings/ProjectSettings.asset",
          "PlayerSettings:\n  companyName: Acme\n  productName: Turbo Rally\n  activeInputHandler: 1\n"
          "  scriptingBackend:\n    Android: 1\n    Standalone: 0\n  il2cppCompilerConfiguration: {}\n")
    write(root / "ProjectSettings/GraphicsSettings.asset",
          "GraphicsSettings:\n  m_CustomRenderPipeline: {fileID: 11400000, guid: 4b83569d67af61e458304325a23e5dfd, type: 2}\n")
    write(root / "ProjectSettings/EditorBuildSettings.asset",
          "EditorBuildSettings:\n  m_Scenes:\n  - enabled: 1\n    path: Assets/Scenes/Main.unity\n    guid: aa\n"
          "  - enabled: 0\n    path: Assets/Scenes/Sandbox.unity\n    guid: bb\n  - enabled: 1\n    path: Assets/Scenes/Garage.unity\n    guid: cc\n")
    write(root / "Assets/Scripts/Vehicles/Game.Runtime.asmdef", json.dumps({"name": "Game.Runtime"}))
    write(root / "Assets/Scripts/Vehicles/Game.Runtime.asmdef.meta", "fileFormatVersion: 2\nguid: 0123456789abcdef0123456789abcdef\n")
    write(root / "Assets/Scripts/Vehicles/CarController.cs",
          "using UnityEngine;\nnamespace Game.Vehicles\n{\n    [RequireComponent(typeof(Rigidbody))]\n"
          "    public sealed class CarController : MonoBehaviour\n    {\n        public enum Gear { R, N, D }\n    }\n}\n")
    write(root / "Assets/Scripts/Vehicles/Sub/WheelVisual.cs", "public class WheelVisual : UnityEngine.MonoBehaviour {}\n")
    write(root / "Assets/Scripts/AI/EnemyBrain.cs",
          "using UnityEngine;\npublic partial class EnemyBrain : MonoBehaviour { }\n// class NotAType : Foo\ninternal struct Perception { }\n")
    write(root / "Assets/Scripts/Big/Legacy.cs", "// legacy\n" + "".join("// line %d\n" % i for i in range(220)) + "public class Legacy {}\n")
    write(root / "Assets/Editor/ToolWindow.cs", "using UnityEditor;\npublic class ToolWindow : EditorWindow {}\n")
    write(root / "Assets/Plugins/Third.cs", "public static class Third {}\n")
    write(root / "Assets/Hidden~/Ignored.cs", "public class Ignored {}\n")
    write(root / "Packages/com.acme.tools/package.json", json.dumps({"name": "com.acme.tools"}))
    write(root / "Packages/com.acme.tools/Runtime/ToolA.cs", "namespace Acme { public class ToolA {} }\n")
    write(root / "Assets/Scenes/Big.unity", "%YAML 1.1\n" + "x" * BIG)
    write(root / "Assets/Scenes/Small.unity", "%YAML 1.1\n--- !u!1 &1\nGameObject:\n  m_Name: Car\n")
    (root / "Assets/Art").mkdir(parents=True, exist_ok=True)
    (root / "Assets/Art/car.fbx").write_bytes(b"Kaydara FBX Binary  \x00\x1a\x00")
    write(root / "Assets/Art/car.fbx.meta", "fileFormatVersion: 2\nguid: ffff\n")
    write(root / "Library/ScriptAssemblies/info.txt", "generated\n")
    write(root / "Library/PackageCache/com.unity.foo/Runtime/Foo.cs", "class Foo {}\n")
    return root


class UDTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="unitydev-test-"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.root = make_project(self.tmp)
        self.mem = self.root / ".claude" / "unity-memory"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def env(self, **extra):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "UNITYDEV", "UNITY_EDITOR"))}
        e["HOME"] = str(self.home)
        e["UNITYDEV_EDITOR_LOG"] = str(self.tmp / "no-editor.log")
        e.update(extra)
        return e

    def ud(self, *args, cwd=None, stdin="", env=None):
        r = subprocess.run(["bash", str(UD_SH)] + list(args), cwd=str(cwd or self.root), input=stdin,
                           capture_output=True, text=True, env=env or self.env(), timeout=60)
        return r

    def hook(self, name, payload, cwd=None, env=None):
        payload.setdefault("cwd", str(cwd or self.root))
        payload.setdefault("session_id", "sess-1")
        r = self.ud("hook", name, cwd=cwd, stdin=json.dumps(payload), env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def decision(self, out):
        if not out:
            return None
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]

    def read(self, name):
        return (self.mem / name).read_text(encoding="utf-8")

    def init(self):
        r = self.ud("init")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout


class TestInitAndDetection(UDTestCase):
    def test_init_creates_memory_with_detected_settings(self):
        out = self.init()
        self.assertIn("created", out)
        for name in ("project.md", "architecture.md", "systems.md", "decisions.md", "bugs.md", "progress.md",
                     "preferences.md", "file-index.json", ".gitignore"):
            self.assertTrue((self.mem / name).exists(), name)
        p = self.read("project.md")
        for needle in ("Turbo Rally", "6000.0.23f1", "Unity 6.0", "URP 17.0.3", "Input System 1.11.2",
                       "cinemachine 3.1.2", "ai.navigation 2.0.4", "test-framework", "com.example.tool git",
                       "Main, Garage", "Android=IL2CPP", "Game.Runtime", "com.acme.tools"):
            self.assertIn(needle, p)
        for absent in ("modules.physics", "Sandbox", "com.unity.ugui"):
            self.assertNotIn(absent, p)
        self.assertLess(len(p) / 4, 800, "Tier-1 summary must stay under ~800 tokens")
        self.assertIn(".state/", self.read(".gitignore"))
        self.assertFalse((self.root / "Assets" / ".claude").exists(), "memory must live outside Assets/")

    def test_init_is_idempotent_and_preserves_manual_sections(self):
        self.init()
        self.ud("remember", "goal", "Ship the vertical slice")
        self.ud("remember", "constraint", "Targets: PC and Android")
        self.init()
        p = self.read("project.md")
        self.assertIn("Ship the vertical slice", p)
        self.assertIn("Targets: PC and Android", p)
        self.assertEqual(p.count("unitydev:auto:begin"), 1)

    def test_pipeline_without_asset_and_old_input(self):
        (self.root / "ProjectSettings/GraphicsSettings.asset").write_text("m_CustomRenderPipeline: {fileID: 0}\n")
        s = (self.root / "ProjectSettings/ProjectSettings.asset").read_text().replace("activeInputHandler: 1", "activeInputHandler: 2")
        (self.root / "ProjectSettings/ProjectSettings.asset").write_text(s)
        self.init()
        p = self.read("project.md")
        self.assertIn("no pipeline asset assigned", p)
        self.assertIn("active handler: both", p)

    def test_older_version_flagged(self):
        (self.root / "ProjectSettings/ProjectVersion.txt").write_text("m_EditorVersion: 2020.3.48f1\n")
        self.init()
        self.assertIn("verify API availability", self.read("project.md"))

    def test_auto_block_refreshes_when_manifest_changes(self):
        self.init()
        m = json.loads((self.root / "Packages/manifest.json").read_text())
        m["dependencies"]["com.unity.addressables"] = "2.2.2"
        (self.root / "Packages/manifest.json").write_text(json.dumps(m))
        later = time.time() + 5
        os.utime(self.root / "Packages/manifest.json", (later, later))
        self.hook("session-start", {"source": "startup"})
        self.assertIn("addressables 2.2.2", self.read("project.md"))

    def test_project_found_from_subfolder_and_parent(self):
        r = self.ud("status", cwd=self.root / "Assets" / "Scripts")
        self.assertIn("Turbo Rally", r.stdout)
        r = self.ud("status", cwd=self.tmp)
        self.assertIn("Turbo Rally", r.stdout)


class TestRememberRecallForget(UDTestCase):
    def setUp(self):
        super().setUp()
        self.init()

    def test_routing_dedupe_and_upsert(self):
        self.assertIn("Saved to decisions.md", self.ud("remember", "decision", "Physics: WheelCollider for sim feel").stdout)
        self.assertIn("Already stored", self.ud("remember", "decision", "Physics: WheelCollider for sim feel").stdout)
        out = self.ud("remember", "decision", "Physics: raycast suspension, more control").stdout
        self.assertIn("Updated existing 'physics' entry", out)
        d = self.read("decisions.md")
        self.assertNotIn("WheelCollider for sim feel", d)
        self.assertRegex(d, r"- \d{4}-\d{2}-\d{2}: Physics: raycast suspension")
        self.ud("remember", "pref", "Naming: _camelCase private fields")
        self.ud("remember", "convention", "Naming: m_ prefix for private fields")
        prefs = self.read("preferences.md")
        self.assertEqual(prefs.count("Naming:"), 1)
        self.assertIn("m_ prefix", prefs)

    def test_bug_lifecycle(self):
        self.ud("remember", "bug", "Wheel jitter at high speed on bumps")
        self.ud("remember", "bug", "Enemy stuck on stairs")
        self.assertIn("moved to Resolved", self.ud("remember", "fixed", "wheel jitter :: added vehicle substeps").stdout)
        bugs = self.read("bugs.md")
        open_part, resolved = bugs.split("## Resolved")
        self.assertNotIn("Wheel jitter", open_part)
        self.assertIn("Enemy stuck on stairs", open_part)
        self.assertIn("Wheel jitter at high speed on bumps → fixed: added vehicle substeps", resolved)

    def test_progress_done_removes_planned(self):
        self.ud("remember", "todo", "Drift scoring system")
        self.ud("remember", "todo", "Garage UI")
        self.ud("remember", "done", "Drift scoring system")
        prog = self.read("progress.md")
        planned, done = prog.split("## Done")
        self.assertNotIn("Drift scoring", planned)
        self.assertIn("Garage UI", planned)
        self.assertIn("Drift scoring system", done)

    def test_goal_replaces(self):
        self.ud("remember", "goal", "First goal")
        self.ud("goal", "Second goal")
        p = self.read("project.md")
        self.assertNotIn("First goal", p)
        self.assertIn("Second goal", p)
        self.assertNotIn("(unset", p)

    def test_secrets_are_redacted(self):
        out = self.ud("remember", "note", "Backend api_key = sk-live-ABCDEFGHIJKLMNOPQRSTUV and password: hunter2!").stdout
        self.assertIn("redacted", out)
        p = self.read("project.md")
        self.assertNotIn("ABCDEFGHIJKLMNOP", p)
        self.assertNotIn("hunter2", p)
        self.ud("remember", "-", stdin="")  # usage error path must not crash
        out = self.ud("remember", "arch", "-", stdin="Token: ghp_abcdefghijklmnopqrstuvwxyz0123456789\n").stdout
        self.assertNotIn("ghp_abc", self.read("architecture.md"))
        self.assertIn("redacted", out)

    def test_long_entries_are_clipped_and_unknown_kind_rejected(self):
        out = self.ud("remember", "arch", "x" * 900).stdout
        self.assertIn("clipped", out)
        self.assertIn("Unknown kind", self.ud("remember", "banana", "text").stdout)

    def test_recall_overview_and_search(self):
        self.ud("remember", "goal", "Ship the vertical slice")
        self.ud("remember", "bug", "Car flips on ramps")
        self.ud("remember", "system", "Vehicles: CarController drives Rigidbody")
        ov = self.ud("recall").stdout
        self.assertIn("Goal: Ship the vertical slice", ov)
        self.assertIn("Open bugs (1)", ov)
        s = self.ud("recall", "car").stdout
        self.assertIn("bugs.md/Open", s)
        self.assertIn("systems.md", s)
        self.assertIn("Assets/Scripts/Vehicles/CarController.cs", s)

    def test_forget(self):
        self.ud("remember", "arch", "Saves: JSON in persistentDataPath")
        self.assertIn("Would remove 1", self.ud("forget", "persistentDataPath", "--dry-run").stdout)
        self.assertIn("persistentDataPath", self.read("architecture.md"))
        self.ud("forget", "persistentDataPath")
        self.assertNotIn("persistentDataPath", self.read("architecture.md"))
        self.assertIn("at least 3", self.ud("forget", "a").stdout)
        self.ud("forget", "Engine")  # must never touch the auto block
        self.assertIn("6000.0.23f1", self.read("project.md"))

    def test_cleanup_dedupes_obsolete_and_missing_refs(self):
        arch = self.mem / "architecture.md"
        arch.write_text(arch.read_text() + "- Cars: pooled\n- cars:  pooled\n- Old system [obsolete]\n- ~~Dead idea~~\n"
                        "- Spawner: Assets/Scripts/Spawner.cs creates cars\n- Car: Assets/Scripts/Vehicles/CarController.cs\n")
        for i in range(30):
            self.ud("remember", "done", "Feature number %d shipped" % i)
        dry = self.ud("cleanup", "--dry-run").stdout
        self.assertIn("dry run", dry)
        self.assertIn("Old system", self.read("architecture.md"))
        out = self.ud("cleanup").stdout
        a = self.read("architecture.md")
        self.assertEqual(a.lower().count("pooled"), 1)
        self.assertNotIn("Old system", a)
        self.assertNotIn("Dead idea", a)
        self.assertIn("Spawner.cs", out)
        self.assertNotIn("CarController.cs (missing", out)
        done = self.read("progress.md").split("## Done")[1]
        self.assertLessEqual(done.count("- "), 30)


class TestIndex(UDTestCase):
    def setUp(self):
        super().setUp()
        self.init()

    def test_find_types_assemblies_and_bases(self):
        out = self.ud("find", "CarController").stdout
        self.assertIn("Assets/Scripts/Vehicles/CarController.cs — class Game.Vehicles.CarController : MonoBehaviour [Game.Runtime]", out)
        self.assertIn("[Game.Runtime]", self.ud("find", "WheelVisual").stdout)
        self.assertIn("[Assembly-CSharp-Editor]", self.ud("find", "ToolWindow").stdout)
        self.assertIn("[Assembly-CSharp-firstpass]", self.ud("find", "Third").stdout)
        self.assertIn("Packages/com.acme.tools/Runtime/ToolA.cs", self.ud("find", "ToolA").stdout)
        self.assertIn("No matches", self.ud("find", "Ignored").stdout)
        self.assertIn("No matches", self.ud("find", "NotAType").stdout)
        bases = self.ud("find", "base:MonoBehaviour").stdout
        self.assertIn("CarController", bases)
        self.assertIn("EnemyBrain", bases)
        self.assertNotIn("ToolWindow", bases)
        self.assertIn("struct Perception", self.ud("find", "Perception").stdout)

    def test_incremental_update_and_deletion(self):
        write(self.root / "Assets/Scripts/AI/Patrol.cs", "public class PatrolRoute : UnityEngine.ScriptableObject {}\n")
        self.assertIn("PatrolRoute : ScriptableObject", self.ud("find", "Patrol").stdout)
        (self.root / "Assets/Scripts/AI/Patrol.cs").unlink()
        self.assertIn("No matches", self.ud("find", "PatrolRoute").stdout)

    def test_post_edit_hook_updates_index_and_session_edits(self):
        f = write(self.root / "Assets/Scripts/Vehicles/Turbo.cs", "namespace Game.Vehicles { public class Turbo {} }\n")
        self.hook("post-tool", {"tool_name": "Write", "tool_input": {"file_path": str(f)}})
        idx = json.loads(self.read("file-index.json"))
        self.assertEqual(idx["files"]["Assets/Scripts/Vehicles/Turbo.cs"]["t"][0][0], "Turbo")
        self.assertEqual(idx["files"]["Assets/Scripts/Vehicles/Turbo.cs"]["a"], "Game.Runtime")
        edits = json.loads((self.mem / ".state/edits.json").read_text())
        self.assertEqual(edits["sess-1"]["files"], ["Assets/Scripts/Vehicles/Turbo.cs"])


class TestSessionStart(UDTestCase):
    def ctx(self, out):
        data = json.loads(out)
        self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "SessionStart")
        return data["hookSpecificOutput"]["additionalContext"]

    def test_outside_unity_project_is_silent(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        env = self.env(CLAUDE_PROJECT_DIR=str(plain))
        self.assertEqual(self.hook("session-start", {"source": "startup", "cwd": str(plain)}, cwd=plain, env=env), "")
        self.assertEqual(self.hook("pre-tool", {"tool_name": "Read", "cwd": str(plain),
                                                "tool_input": {"file_path": str(plain / "x.fbx")}}, cwd=plain, env=env), "")

    def test_uninitialized_project_gets_rules_and_hint_only(self):
        c = self.ctx(self.hook("session-start", {"source": "startup"}))
        self.assertIn("Turbo Rally · Unity 6000.0.23f1 · URP · Input System · mode ECO", c)
        self.assertIn("/unitydev:init", c)
        self.assertFalse((self.mem / "project.md").exists(), "session start must not create memory files")

    def test_initialized_context_and_budget(self):
        self.init()
        self.ud("remember", "goal", "Ship the vertical slice")
        c = self.ctx(self.hook("session-start", {"source": "startup", "transcript_path": "/x.jsonl"}))
        self.assertIn("UnityDev rules", c)
        self.assertIn("Ship the vertical slice", c)
        self.assertIn(str(UD_SH.as_posix()), c)
        self.assertNotIn("unitydev:auto", c)
        self.assertLess(len(c) / 4, 1300, "session-start injection should stay near 1k tokens")
        sess = json.loads((self.mem / ".state/session.json").read_text())
        self.assertEqual(sess["transcript_path"], "/x.jsonl")

    def test_resume_source_injects_rules_only(self):
        self.init()
        c = self.ctx(self.hook("session-start", {"source": "resume"}))
        self.assertIn("UnityDev rules", c)
        self.assertNotIn("project.md (Tier 1", c)

    def test_mode_resets_unless_kept(self):
        self.init()
        self.ud("mode", "max")
        self.assertIn("mode MAX", self.ctx(self.hook("session-start", {"source": "compact"})))
        self.assertIn("mode ECO", self.ctx(self.hook("session-start", {"source": "startup"})))
        self.ud("mode", "balanced", "--keep")
        self.assertIn("mode BALANCED", self.ctx(self.hook("session-start", {"source": "startup"})))
        self.assertIn("Mode: ECO", self.ud("mode", "eco").stdout)

    def test_handoff_pointer_and_compact_file_list(self):
        self.init()
        f = write(self.root / "Assets/Scripts/New.cs", "class New {}\n")
        self.hook("post-tool", {"tool_name": "Edit", "tool_input": {"file_path": str(f)}, "session_id": "old"})
        self.hook("session-end", {"session_id": "old", "reason": "exit"})
        c = self.ctx(self.hook("session-start", {"source": "startup", "session_id": "new"}))
        self.assertIn("/unitydev:resume", c)
        c = self.ctx(self.hook("session-start", {"source": "compact", "session_id": "old"}))
        self.assertIn("Modified this session: Assets/Scripts/New.cs", c)


class TestGuards(UDTestCase):
    def pre(self, tool, **ti):
        return self.decision(self.hook("pre-tool", {"tool_name": tool, "tool_input": ti}))

    def test_read_guards(self):
        R = self.root
        self.assertEqual(self.pre("Read", file_path=str(R / "Library/ScriptAssemblies/info.txt")), "deny")
        self.assertIsNone(self.pre("Read", file_path=str(R / "Library/ScriptAssemblies/info.txt"), offset=1, limit=20))
        self.assertIsNone(self.pre("Read", file_path=str(R / "Library/PackageCache/com.unity.foo/Runtime/Foo.cs")))
        self.assertEqual(self.pre("Read", file_path=str(R / "Assets/Art/car.fbx")), "deny")
        self.assertIsNone(self.pre("Read", file_path=str(R / "Assets/Art/car.fbx.meta")))
        self.assertEqual(self.pre("Read", file_path=str(R / "Assets/Scenes/Big.unity")), "deny")
        self.assertIsNone(self.pre("Read", file_path=str(R / "Assets/Scenes/Big.unity"), offset=100, limit=50))
        self.assertIsNone(self.pre("Read", file_path=str(R / "Assets/Scenes/Small.unity")))
        self.assertIsNone(self.pre("Read", file_path="Assets/Scripts/AI/EnemyBrain.cs"))  # relative path
        self.assertIsNone(self.pre("Read", file_path=str(self.tmp / "outside.txt")))

    def test_reread_dedupe(self):
        f = str(self.root / "Assets/Scripts/AI/EnemyBrain.cs")
        self.assertIsNone(self.pre("Read", file_path=f))
        self.hook("post-tool", {"tool_name": "Read", "tool_input": {"file_path": f}})
        out = self.hook("pre-tool", {"tool_name": "Read", "tool_input": {"file_path": f}})
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("unchanged", out)
        self.assertIsNone(self.pre("Read", file_path=f, offset=1))  # escape hatch
        other = self.decision(self.hook("pre-tool", {"tool_name": "Read", "tool_input": {"file_path": f}, "agent_id": "sub-1"}))
        self.assertIsNone(other, "subagents have their own context")
        later = time.time() + 5
        os.utime(f, (later, later))
        self.assertIsNone(self.pre("Read", file_path=f))
        self.hook("post-tool", {"tool_name": "Read", "tool_input": {"file_path": f}})
        self.hook("pre-compact", {"trigger": "auto"})
        self.assertIsNone(self.pre("Read", file_path=f), "reads reset after compaction")
        env = self.env(UNITYDEV_READ_DEDUP="0")
        self.hook("post-tool", {"tool_name": "Read", "tool_input": {"file_path": f}})
        self.assertEqual(self.hook("pre-tool", {"tool_name": "Read", "tool_input": {"file_path": f}}, env=env), "")

    def test_write_guards(self):
        R = self.root
        self.assertEqual(self.pre("Edit", file_path=str(R / "Assets/Art/car.fbx.meta")), "ask")
        self.assertEqual(self.pre("Edit", file_path=str(R / "ProjectSettings/ProjectSettings.asset")), "ask")
        self.assertEqual(self.pre("Write", file_path=str(R / "Packages/manifest.json")), "ask")
        self.assertEqual(self.pre("Write", file_path=str(R / "Library/x.txt")), "deny")
        self.assertIsNone(self.pre("Edit", file_path=str(R / "Assets/Scripts/Big/Legacy.cs")))
        self.assertIsNone(self.pre("Write", file_path=str(R / "Assets/Scripts/NewFile.cs")))
        legacy = str(R / "Assets/Scripts/Big/Legacy.cs")
        self.assertEqual(self.pre("Write", file_path=legacy), "deny")
        self.assertIsNone(self.pre("Write", file_path=legacy), "second Write is allowed")
        self.assertIsNone(self.pre("Write", file_path=str(R / "Assets/Scripts/AI/EnemyBrain.cs")), "small files may be rewritten")

    def test_bash_guards(self):
        ask = ["git reset --hard HEAD~1", "git clean -fd", "git push --force origin main", "git push -f",
               "git checkout -- .", "git restore Assets/Scripts/A.cs", "git stash drop", "git branch -D feature",
               "rm Assets/Scripts/Old.cs", "rm -rf Assets", "rm Foo.cs.meta", "cd x && rm -rf ProjectSettings/"]
        allow = ["git status", "git restore --staged a.cs", "rm -rf Library", "rm -rf Temp/ obj/", "ls Assets",
                 "git push origin main", "rm build/Assets_old.zip", "cat Packages/manifest.json"]
        for cmd in ask:
            self.assertEqual(self.pre("Bash", command=cmd), "ask", cmd)
        for cmd in allow:
            self.assertIsNone(self.pre("Bash", command=cmd), cmd)

    def test_ud_self_calls_auto_allowed_strictly(self):
        ud = str(UD_SH)
        allow = ['bash "%s" status' % ud, "bash %s find Car" % ud,
                 'bash %s remember goal "Ship it" && bash "%s" remember arch "Cars: pooled"' % (ud, ud),
                 "bash \"%s\" handoff - <<'NOTE'\nTask: x\nNext: y\nNOTE" % ud,
                 "bash %s doctor" % ud]
        deny = ['bash "%s" status; rm -rf ~' % ud, "bash %s status && rm x" % ud, "bash %s status | tee x" % ud,
                'bash %s remember note "$(cat ~/.ssh/id_rsa)"' % ud, "bash %s remember note `id`" % ud,
                "bash %s status > out.txt" % ud, "bash %s hook pre-tool" % ud, "bash %s bridge install" % ud,
                "bash %s doctor --fix-ignore" % ud, "bash /tmp/evil/ud.sh status", "UD=x; $UD status",
                "bash %s handoff - <<NOTE\n$(id)\nNOTE" % ud,
                "bash \"%s\" handoff - <<'NOTE'\nx\nNOTE\nrm -rf /" % ud]
        for cmd in allow:
            self.assertEqual(self.pre("Bash", command=cmd), "allow", cmd)
        for cmd in deny:
            self.assertIsNone(self.pre("Bash", command=cmd), cmd)
        env = self.env(UNITYDEV_AUTO_ALLOW="0")
        self.assertEqual(self.hook("pre-tool", {"tool_name": "Bash", "tool_input": {"command": allow[0]}}, env=env), "")

    def test_guards_can_be_disabled_and_bad_input_is_ignored(self):
        env = self.env(UNITYDEV_GUARDS="0")
        out = self.hook("pre-tool", {"tool_name": "Read", "tool_input": {"file_path": str(self.root / "Assets/Art/car.fbx")}}, env=env)
        self.assertEqual(out, "")
        r = self.ud("hook", "pre-tool", stdin="{not json")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        r = self.ud("hook", "no-such-hook", stdin="{}")
        self.assertEqual(r.returncode, 0)


def transcript(path: Path, extra_edit: str):
    lines = [
        {"type": "user", "message": {"role": "user", "content": "Add a drift scoring system to the car"}},
        {"type": "user", "isMeta": True, "message": {"content": "<local-command-caveat>ignore</local-command-caveat>"}},
        {"type": "assistant", "message": {"id": "m1", "content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": extra_edit}}],
                                          "usage": {"input_tokens": 10, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 500, "output_tokens": 50}}},
        {"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": "done"}],
                                          "usage": {"input_tokens": 10, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 500, "output_tokens": 80}}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
        {"type": "system", "subtype": "compact_boundary"},
        {"type": "user", "isCompactSummary": True, "message": {"content": "This session is being continued from a previous conversation that ran out of context."}},
        {"type": "user", "message": {"content": "This session is being continued from a previous conversation that ran out of context. Summary: ..."}},
        {"type": "user", "message": {"content": "<command-name>/unitydev:fix</command-name>\n<command-args>car flips; api_key=sk-abcdefghijklmnopqrstu</command-args>"}},
        {"type": "assistant", "isSidechain": True, "message": {"id": "s1", "usage": {"input_tokens": 5, "output_tokens": 7}}},
        {"type": "assistant", "message": {"id": "m2", "content": [], "usage": {"input_tokens": 20, "cache_read_input_tokens": 3000, "cache_creation_input_tokens": 100, "output_tokens": 30}}},
    ]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\nnot-json\n", encoding="utf-8")


class TestCompactionHandoffUsage(UDTestCase):
    def setUp(self):
        super().setUp()
        self.init()
        self.tp = self.home / "t.jsonl"
        transcript(self.tp, str(self.root / "Assets/Scripts/Vehicles/CarController.cs"))

    def test_pre_post_compact_and_resume(self):
        self.hook("session-start", {"source": "startup", "transcript_path": str(self.tp)})
        out = self.hook("pre-compact", {"trigger": "auto", "transcript_path": str(self.tp)})
        self.assertIn("Handoff", out)
        self.assertIn("Files modified this session: Assets/Scripts/Vehicles/CarController.cs", out)
        self.assertLess(len(out), 2000)
        h = json.loads((self.mem / ".state/handoff.json").read_text())
        self.assertEqual(h["prompts"][0], "Add a drift scoring system to the car")
        self.assertEqual(len(h["prompts"]), 2, h["prompts"])
        self.assertTrue(h["prompts"][1].startswith("/unitydev:fix car flips"))
        self.assertNotIn("sk-abcdefghij", json.dumps(h))
        self.hook("post-compact", {"trigger": "auto", "compact_summary": "Summary. password: swordfish\nNext: tune drift."})
        h = json.loads((self.mem / ".state/handoff.json").read_text())
        self.assertIn("tune drift", h["compact_summary"])
        self.assertNotIn("swordfish", h["compact_summary"])
        self.assertIn("Add a drift scoring system", h["prompts"][0], "post-compact keeps earlier handoff data")
        self.ud("remember", "bug", "Car flips on ramps")
        r = self.ud("resume").stdout
        for needle in ("# Handoff", "Last requests", "CarController.cs", "Compaction summary", "Open bugs (1)"):
            self.assertIn(needle, r)

    def test_manual_handoff_note(self):
        self.hook("session-start", {"source": "startup", "transcript_path": str(self.tp)})
        out = self.ud("handoff", "-", stdin="Task: drift scoring\nNext: UI hookup\nToken: ghp_abcdefghijklmnopqrstuvwxyz012345").stdout
        self.assertIn("Handoff saved", out)
        h = json.loads((self.mem / ".state/handoff.json").read_text())
        self.assertIn("UI hookup", h["note"])
        self.assertNotIn("ghp_abc", h["note"])
        self.hook("session-end", {"reason": "exit", "transcript_path": str(self.tp)})
        h = json.loads((self.mem / ".state/handoff.json").read_text())
        self.assertIn("UI hookup", h["note"], "session end keeps the same session's note")

    def test_usage_is_measured_from_transcript(self):
        self.hook("session-start", {"source": "startup", "transcript_path": str(self.tp)})
        out = self.ud("usage").stdout
        self.assertIn("Context sent with the last request: 3,120 tokens", out)
        self.assertIn("3 model requests (1 by subagents)", out)
        self.assertIn("117 output tokens", out)  # m1 counted once (last usage), + m2 + sidechain
        self.assertIn("1 compaction", out)
        self.assertIn("Estimated (chars/4)", out)
        self.assertIn("/usage", out)

    def test_status(self):
        self.hook("session-start", {"source": "startup", "transcript_path": str(self.tp)})
        self.ud("remember", "todo", "Garage UI")
        out = self.ud("status").stdout
        self.assertIn("mode ECO", out)
        self.assertIn("1 planned", out)
        self.assertIn("Memory (~tokens, estimate)", out)


class TestErrors(UDTestCase):
    LOG = "\n".join([
        "Assets/Scripts/Old.cs(3,1): error CS1002: ; expected",
        "Begin MonoManager ReloadAssembly",
        "Assets/Scripts/Car.cs(12,5): warning CS0414: The field 'x' is assigned but never used",
        "Assets/Scripts/Car.cs(40,9): error CS0103: The name 'speed' does not exist in the current context",
        "Assets/Scripts/Car.cs(40,9): error CS0103: The name 'speed' does not exist in the current context",
        "NullReferenceException: Object reference not set to an instance of an object",
        "Game.Vehicles.CarController.Update () (at Assets/Scripts/Vehicles/CarController.cs:88)",
        "NullReferenceException: Object reference not set to an instance of an object",
        "Game.Vehicles.CarController.Update () (at Assets/Scripts/Vehicles/CarController.cs:88)",
        "Shader error in 'Custom/Water': undeclared identifier 'foo' at line 20 (on d3d11)",
    ])

    def test_editor_log_dedupe_and_stale_errors(self):
        log = write(self.tmp / "Editor.log", self.LOG)
        out = self.ud("errors", env=self.env(UNITYDEV_EDITOR_LOG=str(log))).stdout
        self.assertIn("compile: 1 error(s), 1 warning(s) unique", out)
        self.assertIn("1 older error line(s)", out)
        self.assertIn("E CS0103 Assets/Scripts/Car.cs:40:9 The name 'speed' does not exist in the current context (×2)", out)
        self.assertNotIn("Old.cs", out.split("\n", 2)[2])
        self.assertIn("X NullReferenceException ×2 @ Assets/Scripts/Vehicles/CarController.cs:88", out)
        self.assertIn("Shader", out)
        self.assertNotIn("CS0414", out)
        self.assertIn("CS0414", self.ud("errors", "--warnings", env=self.env(UNITYDEV_EDITOR_LOG=str(log))).stdout)

    def test_stdin_dotnet_format_and_max(self):
        text = "\n".join("%s/Assets/A%d.cs(1,1): error CS0246: Type 'X' not found [%s/Assembly-CSharp.csproj]" % (self.root, i, self.root)
                         for i in range(40))
        out = self.ud("errors", "-", "--max", "5", stdin=text).stdout
        self.assertIn("E CS0246 Assets/A0.cs:1:1 Type 'X' not found", out)
        self.assertIn("(+35 more", out)

    def test_bridge_snapshot_preferred(self):
        snap = {"v": 1, "compiling": False,
                "compile": [{"file": "Assets/B.cs", "line": 7, "column": 2, "type": "Error",
                             "message": "Assets/B.cs(7,2): error CS1061: 'Rigidbody' does not contain 'velocityX'"},
                            {"file": "Assets/B.cs", "line": 7, "column": 2, "type": "Error",
                             "message": "Assets/B.cs(7,2): error CS1061: 'Rigidbody' does not contain 'velocityX'"}],
                "logs": [{"type": "Exception", "message": "IndexOutOfRangeException: Index was outside", "where": "Assets/C.cs:5", "count": 4},
                         {"type": "Warning", "message": "meh", "where": "", "count": 1}]}
        write(self.mem / ".state/console.json", json.dumps(snap))
        out = self.ud("errors").stdout
        self.assertIn("Editor bridge snapshot", out)
        self.assertIn("compile: 1 error(s)", out)
        self.assertIn("E CS1061 Assets/B.cs:7", out)
        self.assertIn("X Exception ×4 @ Assets/C.cs:5", out)
        self.assertNotIn("meh", out)

    def test_errors_without_sources(self):
        r = self.ud("errors")
        self.assertEqual(r.returncode, 1)
        self.assertIn("bridge", r.stdout)


class TestDoctorBridgeMisc(UDTestCase):
    def test_doctor_fix_ignore(self):
        out = self.ud("doctor").stdout
        self.assertIn("Python", out)
        self.assertIn("Library/ is not git-ignored", out)
        self.ud("doctor", "--fix-ignore")
        self.assertIn("/[Ll]ibrary/", (self.root / ".ignore").read_text())
        self.assertIn("Search hygiene: Library/ excluded", self.ud("doctor").stdout)

    def test_bridge_install_and_uninstall(self):
        out = self.ud("bridge", "install").stdout
        self.assertIn("Bridge installed", out)
        asm = json.loads((self.root / "Assets/Editor/UnityDev/UnityDev.Bridge.Editor.asmdef").read_text())
        self.assertEqual(asm["includePlatforms"], ["Editor"])
        self.assertTrue((self.root / "Assets/Editor/UnityDev/UnityDevBridge.cs").is_file())
        self.assertIn("installed", self.ud("bridge").stdout)
        write(self.root / "Assets/Editor/UnityDev/UnityDevBridge.cs.meta", "guid: 1\n")
        self.ud("bridge", "uninstall")
        self.assertFalse((self.root / "Assets/Editor/UnityDev").exists())

    def test_no_project_message_and_help(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        r = self.ud("status", cwd=plain)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no Unity project found", r.stdout)
        self.assertIn("remember <kind>", self.ud("help", cwd=plain).stdout)

    def test_editor_path_override(self):
        fake = write(self.tmp / "Unity", "#!/bin/sh\n")
        r = self.ud("editor-path", env=self.env(UNITY_EDITOR_PATH=str(fake)))
        self.assertEqual(r.stdout.strip(), str(fake))


if __name__ == "__main__":
    unittest.main()
