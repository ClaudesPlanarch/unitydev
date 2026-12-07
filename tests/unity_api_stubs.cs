// Minimal stubs of the Unity API surface used by integrations/editor-bridge/UnityDevBridge.cs.
// Used only by tests/run.sh for a static compile check; not shipped in the plugin.
// Minimal stubs mirroring the Unity API signatures used by UnityDevBridge.cs
using System;
namespace UnityEngine {
  public enum LogType { Error, Assert, Warning, Log, Exception }
  public class Object { public string name; }
  public class Component : Object { public GameObject gameObject; public T[] GetComponents<T>() { return null; } }
  public class Transform : Component { public int childCount; public Transform GetChild(int i) { return null; } }
  public class GameObject : Object { public Transform transform; public bool activeSelf; public SceneManagement.Scene scene; public T[] GetComponents<T>() { return null; } }
  public struct Vector2 {} public struct Vector3 {} public struct Vector4 {} public struct Color {}
  public struct Quaternion { public Vector3 eulerAngles; }
  public static class Application {
    public static string dataPath; public static string unityVersion;
    public delegate void LogCallback(string condition, string stackTrace, LogType type);
    public static event LogCallback logMessageReceived;
  }
  public static class JsonUtility { public static T FromJson<T>(string s) { return default(T); } public static string ToJson(object o, bool pretty) { return ""; } }
  public static class Debug { public static void Log(object o) {} public static void LogWarning(object o) {} }
}
namespace UnityEngine.SceneManagement {
  public struct Scene { public string name; public string path; public bool isLoaded; public UnityEngine.GameObject[] GetRootGameObjects() { return null; } }
  public static class SceneManager { public static int sceneCount; public static Scene GetSceneAt(int i) { return default(Scene); } }
}
namespace UnityEditor {
  public class InitializeOnLoadAttribute : Attribute {}
  public class MenuItem : Attribute { public MenuItem(string s) {} }
  public enum PlayModeStateChange { EnteredEditMode, ExitingEditMode, EnteredPlayMode, ExitingPlayMode }
  public static class EditorApplication {
    public delegate void CallbackFunction();
    public static CallbackFunction update;
    public static event Action<PlayModeStateChange> playModeStateChanged;
    public static double timeSinceStartup;
  }
  public static class Selection { public static UnityEngine.GameObject activeGameObject; }
  public enum SerializedPropertyType { Generic, Integer, Boolean, Float, String, Color, ObjectReference, LayerMask, Enum, Vector2, Vector3, Vector4, Quaternion }
  public class SerializedProperty {
    public bool NextVisible(bool enterChildren) { return false; }
    public int depth; public SerializedPropertyType propertyType; public bool isArray; public int arraySize; public string name; public string displayName;
    public int intValue; public bool boolValue; public float floatValue; public string stringValue; public int enumValueIndex; public string[] enumDisplayNames;
    public UnityEngine.Object objectReferenceValue; public UnityEngine.Vector2 vector2Value; public UnityEngine.Vector3 vector3Value; public UnityEngine.Vector4 vector4Value;
    public UnityEngine.Quaternion quaternionValue; public UnityEngine.Color colorValue;
  }
  public class SerializedObject { public SerializedObject(UnityEngine.Object o) {} public SerializedProperty GetIterator() { return null; } }
}
namespace UnityEditor.Compilation {
  public enum CompilerMessageType { Error, Warning, Info }
  public struct CompilerMessage { public string message; public string file; public int line; public int column; public CompilerMessageType type; }
  public static class CompilationPipeline {
    public static event Action<object> compilationStarted;
    public static event Action<object> compilationFinished;
    public static event Action<string, CompilerMessage[]> assemblyCompilationFinished;
  }
}
