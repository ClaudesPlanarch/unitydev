---
name: multiplayer
description: Unity networking: Netcode for GameObjects/Entities, authority, RPCs, NetworkVariables, prediction, Relay/Lobby.
---
# Multiplayer

Identify the stack from packages (`ud status`): Netcode for GameObjects (`com.unity.netcode.gameobjects`), Netcode for Entities (`com.unity.netcode`), or a third-party stack in Assets (Mirror, FishNet, Photon, Normcore). Follow the existing stack; never mix two.

## Authority
- Server-authoritative for anything competitive (damage, inventory, score): clients send inputs/intents, the server validates rate, range and ownership. Never trust client values.
- NGO 2.x also offers Distributed Authority; check the NetworkManager topology before writing ownership logic.

## Netcode for GameObjects
- `NetworkBehaviour` with `IsServer`/`IsClient`/`IsOwner`/`IsHost`; spawn on the server with `NetworkObject.Spawn()`; register prefabs in the NetworkPrefabs list.
- Persistent state: `NetworkVariable<T>` (unmanaged types or `INetworkSerializable`, explicit write permission). Events: RPCs. NGO 1.8+: `[Rpc(SendTo.Server)]`, `SendTo.ClientsAndHost`, ... with method names ending in `Rpc`; older code uses `[ServerRpc]`/`[ClientRpc]`.
- Initialize in `OnNetworkSpawn` (not Awake/Start), subscribe `OnValueChanged` there and unsubscribe in `OnNetworkDespawn`.
- Movement sync: NetworkTransform with interpolation (owner-authoritative variant when the owner moves it), NetworkRigidbody for physics objects; scene loads through `NetworkManager.SceneManager` on the server.

## Latency
- Player movement: client-side prediction + server reconciliation (input buffer with ticks, replay unacknowledged inputs). Remote entities: interpolation buffer (~100 ms). Hitscan: server-side lag compensation (rewind hitboxes).
- Netcode for Entities provides prediction and ghost interpolation built in.

## Bandwidth
Fixed tick rate (e.g. 30 Hz), quantization (half floats, compressed quaternions), send deltas only, interest management (`NetworkObject.CheckObjectVisibility`), no per-frame RPCs.

## Services
Unity Gaming Services: `UnityServices.InitializeAsync()` and authentication first, then Relay (NAT traversal), Lobby, Matchmaker; on Unity 6 the Multiplayer Services package (`com.unity.services.multiplayer`) wraps these as sessions.

## Testing
Multiplayer Play Mode (`com.unity.multiplayer.playmode`, Unity 6) for virtual players in one Editor, ParrelSync on older versions; Network Simulator (latency, loss) from Multiplayer Tools; test host, client and dedicated server builds (`UNITY_SERVER`).
