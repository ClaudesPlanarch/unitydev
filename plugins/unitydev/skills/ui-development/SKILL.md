---
name: ui-development
description: Unity UI: UI Toolkit (UXML/USS, binding), uGUI/TextMeshPro, canvas performance, gamepad navigation.
---
# UI development

Follow the project's existing UI system; don't mix UI Toolkit and uGUI on one screen.

## UI Toolkit (runtime)
- `UIDocument` + UXML + USS. Query once (`root.Q<Button>("play")`), register callbacks in OnEnable, unregister in OnDisable.
- Style through USS classes (`AddToClassList`/`RemoveFromClassList`), not per-frame inline styles; toggle `display` via classes.
- Unity 6 runtime data binding (`dataSource`, `SetBinding`) for MVVM; earlier versions update views from model events.
- `ListView` virtualization (`makeItem`/`bindItem`), fixed item height where possible.
- PanelSettings: Scale With Screen Size and a reference resolution; apply `Screen.safeArea` on mobile.

## uGUI
- Any change to a Canvas rebuilds its batches: split static and dynamic elements into separate (nested) Canvases.
- Turn off `Raycast Target` on non-interactive graphics; avoid Layout Groups and ContentSizeFitter on frequently changing content; pool or virtualize scroll list items.
- TextMeshPro (inside `com.unity.ugui` 2.0 on Unity 6): `SetText` with format arguments for counters (no allocations); fallback font assets; no Best Fit/auto-size on dynamic text.
- Hide panels by disabling the Canvas component or `CanvasGroup` (`alpha = 0`, `blocksRaycasts = false`) instead of SetActive on large hierarchies.
- Anchors and pivots for responsive layout; CanvasScaler Scale With Screen Size, match 0.5; safe-area handling for notches.

## Input and navigation
EventSystem with `InputSystemUIInputModule` when the Input System is active; set a first selected element for gamepad; explicit navigation on grids.

## Architecture
Views read models and send commands; no game logic in views. Use `com.unity.localization` if it is installed instead of hard-coded strings.
