// UnityDev Core: optional Editor bridge (Editor-only, no runtime cost).
// Install with `ud bridge install` (copies into Assets/Editor/UnityDev/).
// Writes deduplicated compile and console messages to
//   <project>/.claude/unity-memory/.state/console.json
// so Claude can read current errors without scanning Editor.log, and offers
// Tools > UnityDev menu items to export a scene outline or the selection's
// serialized fields as small text files. C# 7.3 so it compiles on Unity 2019.4+.
#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.Compilation;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace UnityDev.Bridge
{
    [InitializeOnLoad]
    internal static class UnityDevBridge
    {
        const int MaxLogEntries = 60;
        const int MaxMessageChars = 500;
        const double WriteDelaySeconds = 1.0;

        [Serializable]
        class CompileEntry
        {
            public string file;
            public int line;
            public int column;
            public string type;
            public string message;
        }

        [Serializable]
        class LogEntry
        {
            public string type;
            public string message;
            public string where;
            public int count;
            public string last;
        }

        [Serializable]
        class Snapshot
        {
            public int v = 1;
            public string updated;
            public string unity;
            public bool compiling;
            public List<CompileEntry> compile = new List<CompileEntry>();
            public List<LogEntry> logs = new List<LogEntry>();
        }

        static readonly string StateDir =
            Path.Combine(Path.GetDirectoryName(Application.dataPath) ?? ".", ".claude/unity-memory/.state");
        static readonly string SnapshotPath = Path.Combine(StateDir, "console.json");

        static Snapshot snapshot;
        static readonly List<CompileEntry> pendingCompile = new List<CompileEntry>();
        static bool dirty;
        static double writeAt;

        static UnityDevBridge()
        {
            snapshot = Load();
            CompilationPipeline.compilationStarted += OnCompilationStarted;
            CompilationPipeline.assemblyCompilationFinished += OnAssemblyCompiled;
            CompilationPipeline.compilationFinished += OnCompilationFinished;
            Application.logMessageReceived += OnLog;
            EditorApplication.playModeStateChanged += OnPlayModeChanged;
            EditorApplication.update += Tick;
        }

        static Snapshot Load()
        {
            try
            {
                if (File.Exists(SnapshotPath))
                {
                    var loaded = JsonUtility.FromJson<Snapshot>(File.ReadAllText(SnapshotPath));
                    if (loaded != null)
                    {
                        if (loaded.compile == null) loaded.compile = new List<CompileEntry>();
                        if (loaded.logs == null) loaded.logs = new List<LogEntry>();
                        loaded.compiling = false;
                        return loaded;
                    }
                }
            }
            catch (Exception)
            {
                // A corrupt snapshot is replaced on the next write.
            }
            return new Snapshot();
        }

        static void OnCompilationStarted(object context)
        {
            pendingCompile.Clear();
            snapshot.compiling = true;
            WriteNow();
        }

        static void OnAssemblyCompiled(string assemblyPath, CompilerMessage[] messages)
        {
            if (messages == null) return;
            foreach (var m in messages)
            {
                string type;
                if (m.type == CompilerMessageType.Error) type = "Error";
                else if (m.type == CompilerMessageType.Warning) type = "Warning";
                else continue;
                pendingCompile.Add(new CompileEntry
                {
                    file = (m.file ?? string.Empty).Replace('\\', '/'),
                    line = m.line,
                    column = m.column,
                    type = type,
                    message = Clip(m.message)
                });
            }
        }

        static void OnCompilationFinished(object context)
        {
            snapshot.compile = new List<CompileEntry>(pendingCompile);
            snapshot.compiling = false;
            WriteNow();
        }

        static void OnPlayModeChanged(PlayModeStateChange change)
        {
            if (change == PlayModeStateChange.ExitingEditMode)
            {
                snapshot.logs.Clear();
                MarkDirty();
            }
        }

        static void OnLog(string condition, string stackTrace, LogType type)
        {
            if (type == LogType.Log) return;
            if (condition == null) return;
            // Compiler output is captured above; skip its console echo.
            if (condition.Contains(": error CS") || condition.Contains(": warning CS")) return;

            string where = FirstProjectFrame(stackTrace);
            string message = Clip(FirstLine(condition));
            string typeName = type.ToString();
            DateTime stamp = DateTime.Now;

            LogEntry existing = null;
            foreach (var e in snapshot.logs)
            {
                if (e.type == typeName && e.message == message && e.where == where)
                {
                    existing = e;
                    break;
                }
            }
            if (existing != null)
            {
                existing.count++;
                existing.last = stamp.ToString("s");
            }
            else
            {
                if (snapshot.logs.Count >= MaxLogEntries) snapshot.logs.RemoveAt(0);
                snapshot.logs.Add(new LogEntry { type = typeName, message = message, where = where, count = 1, last = stamp.ToString("s") });
            }
            MarkDirty();
        }

        static void MarkDirty()
        {
            if (!dirty) writeAt = EditorApplication.timeSinceStartup + WriteDelaySeconds;
            dirty = true;
        }

        static void Tick()
        {
            if (dirty && EditorApplication.timeSinceStartup >= writeAt) WriteNow();
        }

        static void WriteNow()
        {
            dirty = false;
            try
            {
                Directory.CreateDirectory(StateDir);
                string ignore = Path.Combine(StateDir, ".gitignore");
                if (!File.Exists(ignore)) File.WriteAllText(ignore, "*\n");
                snapshot.updated = DateTime.Now.ToString("s");
                snapshot.unity = Application.unityVersion;
                string tmp = SnapshotPath + ".tmp";
                File.WriteAllText(tmp, JsonUtility.ToJson(snapshot, true));
                if (File.Exists(SnapshotPath)) File.Delete(SnapshotPath);
                File.Move(tmp, SnapshotPath);
            }
            catch (Exception)
            {
                // Never disturb the Editor because of the bridge.
            }
        }

        static string FirstLine(string s)
        {
            int i = s.IndexOf('\n');
            return i >= 0 ? s.Substring(0, i).TrimEnd('\r') : s;
        }

        static string Clip(string s)
        {
            if (string.IsNullOrEmpty(s)) return string.Empty;
            return s.Length <= MaxMessageChars ? s : s.Substring(0, MaxMessageChars) + "...";
        }

        static string FirstProjectFrame(string stackTrace)
        {
            if (string.IsNullOrEmpty(stackTrace)) return string.Empty;
            string fallback = string.Empty;
            foreach (var raw in stackTrace.Split('\n'))
            {
                int at = raw.IndexOf("(at ", StringComparison.Ordinal);
                if (at < 0) continue;
                int end = raw.IndexOf(')', at);
                if (end < 0) continue;
                string loc = raw.Substring(at + 4, end - at - 4);
                if (loc.StartsWith("Assets/", StringComparison.Ordinal)) return loc;
                if (fallback.Length == 0 && loc.StartsWith("Packages/", StringComparison.Ordinal)) fallback = loc;
            }
            return fallback;
        }

        [MenuItem("Tools/UnityDev/Write Console Snapshot")]
        static void MenuWrite()
        {
            WriteNow();
            Debug.Log("UnityDev: console snapshot written to " + SnapshotPath);
        }

        [MenuItem("Tools/UnityDev/Clear Console Snapshot")]
        static void MenuClear()
        {
            snapshot.logs.Clear();
            snapshot.compile.Clear();
            WriteNow();
        }

        [MenuItem("Tools/UnityDev/Export Scene Outline")]
        static void MenuSceneOutline()
        {
            var sb = new StringBuilder();
            int lines = 0;
            for (int i = 0; i < SceneManager.sceneCount; i++)
            {
                Scene scene = SceneManager.GetSceneAt(i);
                if (!scene.isLoaded) continue;
                sb.Append("# Scene ").Append(scene.name).Append(" (").Append(scene.path).Append(")\n");
                foreach (var go in scene.GetRootGameObjects())
                {
                    AppendObject(sb, go.transform, 0, ref lines);
                }
            }
            WriteText("scene-outline.txt", sb.ToString());
        }

        static void AppendObject(StringBuilder sb, Transform t, int depth, ref int lines)
        {
            if (lines >= 4000 || depth > 10) return;
            lines++;
            sb.Append(' ', depth * 2).Append("- ").Append(t.name);
            if (!t.gameObject.activeSelf) sb.Append(" [inactive]");
            var comps = t.GetComponents<Component>();
            bool first = true;
            foreach (var c in comps)
            {
                if (c is Transform) continue;
                sb.Append(first ? " : " : ", ");
                sb.Append(c == null ? "<Missing Script>" : c.GetType().Name);
                first = false;
            }
            sb.Append('\n');
            for (int i = 0; i < t.childCount; i++) AppendObject(sb, t.GetChild(i), depth + 1, ref lines);
        }

        [MenuItem("Tools/UnityDev/Export Selection Details")]
        static void MenuSelection()
        {
            var go = Selection.activeGameObject;
            if (go == null)
            {
                Debug.LogWarning("UnityDev: select a GameObject first.");
                return;
            }
            var sb = new StringBuilder();
            sb.Append("# ").Append(go.name).Append(" (scene: ").Append(go.scene.name).Append(")\n");
            foreach (var c in go.GetComponents<Component>())
            {
                if (c == null)
                {
                    sb.Append("## <Missing Script>\n");
                    continue;
                }
                sb.Append("## ").Append(c.GetType().Name).Append('\n');
                var so = new SerializedObject(c);
                var prop = so.GetIterator();
                bool enter = true;
                int count = 0;
                while (prop.NextVisible(enter) && count < 200)
                {
                    enter = prop.depth < 1 && prop.propertyType == SerializedPropertyType.Generic && !prop.isArray;
                    if (prop.name == "m_Script") continue;
                    sb.Append(' ', prop.depth * 2).Append("- ").Append(prop.displayName).Append(": ")
                      .Append(Describe(prop)).Append('\n');
                    count++;
                }
            }
            WriteText("selection.txt", sb.ToString());
        }

        static string Describe(SerializedProperty p)
        {
            switch (p.propertyType)
            {
                case SerializedPropertyType.Integer: return p.intValue.ToString();
                case SerializedPropertyType.Boolean: return p.boolValue ? "true" : "false";
                case SerializedPropertyType.Float: return p.floatValue.ToString("G6");
                case SerializedPropertyType.String: return "\"" + Clip(p.stringValue) + "\"";
                case SerializedPropertyType.Enum:
                    return p.enumValueIndex >= 0 && p.enumValueIndex < p.enumDisplayNames.Length
                        ? p.enumDisplayNames[p.enumValueIndex] : p.intValue.ToString();
                case SerializedPropertyType.ObjectReference:
                    return p.objectReferenceValue == null
                        ? "None"
                        : p.objectReferenceValue.name + " (" + p.objectReferenceValue.GetType().Name + ")";
                case SerializedPropertyType.LayerMask: return p.intValue.ToString();
                case SerializedPropertyType.Vector2: return p.vector2Value.ToString();
                case SerializedPropertyType.Vector3: return p.vector3Value.ToString();
                case SerializedPropertyType.Vector4: return p.vector4Value.ToString();
                case SerializedPropertyType.Quaternion: return p.quaternionValue.eulerAngles.ToString();
                case SerializedPropertyType.Color: return p.colorValue.ToString();
                default:
                    return p.isArray ? "array[" + p.arraySize + "]" : p.propertyType.ToString();
            }
        }

        static void WriteText(string fileName, string text)
        {
            try
            {
                Directory.CreateDirectory(StateDir);
                string path = Path.Combine(StateDir, fileName);
                File.WriteAllText(path, text);
                Debug.Log("UnityDev: wrote " + path);
            }
            catch (Exception e)
            {
                Debug.LogWarning("UnityDev: could not write " + fileName + ": " + e.Message);
            }
        }
    }
}
#endif
