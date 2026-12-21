# Runtime Assets And Shared Client State

Use for client state that outlives your resource or collides with another one: runtime textures and texture replacement, same-name `stream/` files, minimap and HUD layout, timecycle, water, audio submixes, text entries, fonts, raw keys. Declaring assets and requesting models: `skills/common/streaming.md`. Key bindings: `skills/common/input.md`. NUI pages: `skills/common/nui.md`.

## What A Resource Stop Cleans Up

- Removed for you: `AddTextEntry` labels, the `DisableIdleCamera` flag, the browser of a DUI.
- Stays until the player disconnects: runtime textures, texture replacements, minimap and HUD layout, custom timecycle modifiers and edited stock ones, custom water, dry volumes, fonts. Undo these in `onResourceStop` where a native exists.
- Stays until the game closes: audio submixes.

## Same-Name Stream Files

- Never let two resources stream the same file name. A joining client uses the one whose resource name sorts **last alphabetically**, not the one started last. On clients already online, a resource started later overrides it, so after a live restart old and new players can see different assets.
- A `^` in a stream file name (`mp_m_freemode_01^jbib_000_u.ydd`) means a folder only when the server has the `subdir_file_mapping` policy. Clients grant it to any server with 10 or fewer slots. On a bigger server without it, the file keeps its literal name and overrides nothing: clothing works in development and is missing in production. Declare the need: `dependency '/policy:subdir_file_mapping'`.
- RedM clients skip every stream file of 16 MiB or more on disk, without a log line. FiveM handles such files.
- A client stops with a fatal `ERR_STR_FAILURE` when a streaming list reaches 65535 files over all resources. FiveM keeps `.ytd` in a list of its own, RedM has one list for everything. Read the numbers with `assetscount` in the client console.
- (verified: `LoadStreamingFile.cpp`, `NetLibrary.cpp`, `ResourceNetBindings.cpp`, citizenfx/fivem 7ed0acb0)

## Map And Data Files On A Live Server

- FiveM: starting a `this_is_a_map` resource makes every online client request all streamed `.ybn` files of **all** resources and block until they load. Only files covered by a loaded map cache (`<resource>_cache_y.dat`) are skipped. Do not do it with players online. Stopping one triggers no map reload.
- FiveM: overriding a `.ytyp` that is already loaded is skipped while any archetype from it is in use. The client logs `Keeping existing #typ <name> as it is in use` and keeps the old definitions, so two online players can see different results.
- FiveM: `data_file 'GTXD_PARENTING_DATA'` is only mounted during a map reload. It does nothing until a resource with `this_is_a_map` starts, and stopping the resource does not remove it.
- List `HANDLING_FILE` and `VEHICLE_LAYOUTS_FILE` before `VEHICLE_METADATA_FILE`. At join these two always mount first; on a live start the entries mount in manifest order, so another order behaves differently after `ensure` than after a rejoin.
- (verified: `LoadStreamingFile.cpp`, `ResourcesTest.cpp`, `CacheLoader.cpp`, citizenfx/fivem 7ed0acb0)

## Runtime Textures (FiveM)

- Create each runtime TXD and texture once and reuse it. There is no destroy native: the pixels stay allocated after the resource stops, until disconnect. `DestroyDui` closes the browser, but a runtime texture made from it still references the DUI texture.
- To change an image, keep the first handle and call `SetRuntimeTextureImage`; it rescales the new image to the existing size. Calling `CreateRuntimeTextureFromImage` again with a used texture name returns a new, valid handle, but drawing still shows the first image.
- Check the texture handle, not the TXD handle. `CreateRuntimeTexture` returns `0` when width or height is outside 1-8192, when the name already exists on that TXD handle, or when the TXD name belongs to a registered `.ytd`; `CreateRuntimeTxd` still returns a valid handle then. Passing `0` on raises `invalid handle`. Prefix TXD names with the resource name.
- `CreateRuntimeTextureFromImage` takes a file of the calling resource (listed in `files`) or a base64 `data:` URI, never an http URL. It decodes the whole image inside the call, on the script thread, and uses only the first frame of a GIF. Load large images outside gameplay.
- `AddReplaceTexture` returns nothing and replaces nothing if either texture is not loaded at the call; it retries only for a DUI texture created later. When the original unloads, the replacement is gone, so keep the original dictionary requested. The replacement affects every resource and survives a stop: call `RemoveReplaceTexture` there.
  ```lua
  local DICT, NAME = "prop_screen_dict", "prop_screen_tex" -- the original texture
  local TXD = GetCurrentResourceName() .. "_screen"
  local screen = CreateRuntimeTexture(CreateRuntimeTxd(TXD), "screen", 512, 512)

  CreateThread(function()
      if screen == 0 or not SetRuntimeTextureImage(screen, "img/screen.png") then return end

      RequestStreamedTextureDict(DICT, false)
      local deadline = GetGameTimer() + 10000
      while not HasStreamedTextureDictLoaded(DICT) do
          if GetGameTimer() > deadline then return end
          Wait(0)
      end
      AddReplaceTexture(DICT, NAME, TXD, "screen")
  end)

  AddEventHandler("onResourceStop", function(resourceName)
      if resourceName ~= GetCurrentResourceName() then return end
      RemoveReplaceTexture(DICT, NAME)
      SetStreamedTextureDictAsNoLongerNeeded(DICT)
  end)
  ```
- (verified: `RuntimeAssetNatives.cpp`, `TextureReplacementNatives.cpp`, `scrBind.h`, `RenderHooks.cpp`, citizenfx/fivem 7ed0acb0)

## Minimap, Water And Idle Camera (FiveM)

- `SetMinimapComponentPosition`, `SetMinimapClipType`, `SetMapZoomDataLevel`, `SetHudComponentSize` and `SetHudComponentAlign` change values shared by all resources, so only one resource should own the HUD layout. On stop call `ResetMapZoomDataLevel` and `ResetHudComponentValues`. Minimap components have no getter and no reset native: keep the default values in your config and write them back.
- `LoadWaterFromPath` replaces the water of the whole map for every resource. Call `ResetWater` on stop, and `RemoveDryVolume` for each volume. The first `CreateDryVolume` handle is `0`, which is valid.
- `DisableIdleCamera` is one flag for all resources: when any resource that called it stops, the idle camera is back for everyone. Every call also adds another stop handler, so call it once at start, never in a loop. `DisableVehiclePassengerIdleCamera` works the same way.
- (verified: `InterfaceExtraNatives.cpp`, `WaterExtraNatives.cpp`, `CameraNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Timecycle And Submixes

- `CreateTimecycleModifier` and `CloneTimecycleModifier` return `-1` when the name exists (or is not 2-128 characters). Custom modifiers outlive the resource, so after a restart `-1` is normal: create only when `GetTimecycleModifierIndexByName(name) == -1`.
- `SetTimecycleModifierVar` on a stock modifier changes it for every resource until disconnect. Clone it under a resource-prefixed name and edit the clone.
- `CreateAudioSubmix` returns the same index for the same name, also after a restart, and never frees it. The mixer holds 40 submixes including those of the game; after that you get `-1`. Use a few fixed names, never one per player, channel or call.
- (verified: `TimecycleNatives.cpp`, `Timecycle.cpp`, `NuiAudioSink.cpp`, citizenfx/fivem 7ed0acb0)

## Text Entries And Fonts

- `AddTextEntry` needs no cleanup. When two resources set the same key, the latest call shows; when that resource stops, the text of the other one returns, then the game text. Prefix your keys.
- Start the resource that streams the font before `RegisterFontFile` runs. Each font name is tried once per session: if the `.gfx` is not registered yet, the log says `unknown font file` and later calls with that name do nothing until the player reconnects. A changed `.gfx` also needs a reconnect.
- RedM: `RegisterFontId` returns an index that starts at `0`, while the font lookup expects custom fonts from 31 on. Use the returned value plus 31, or a game font is drawn (inferred: that the RedM text natives pass the id on unchanged).
- (verified: `TextChangingFunctions.cpp`, `sfFontStuff.cpp`, citizenfx/fivem 7ed0acb0)

## Raw Keys

- `DisableRawKeyThisFrame` only hides a key from the `IsRawKey*` natives, for all resources, until the next frame. It does not block game controls or `RegisterKeyMapping` binds; use `DisableControlAction` for a game control.
- `IsRawKeyUp` also returns false for a disabled key, so false does not mean that the key is down. Read a disabled key with the `IsDisabledRawKey*` natives.
- (verified: `InputNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Review Questions

- Does any streamed file name exist in a second resource, and do `^` files declare the policy they need?
- Are runtime textures created once, with the texture handle checked against `0`?
- Does `onResourceStop` undo texture replacements, minimap layout, water and dry volumes?
- Are TXD, timecycle, submix and text entry names fixed and prefixed with the resource name?
