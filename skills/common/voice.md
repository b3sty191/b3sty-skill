# Voice

Use for built-in voice (Mumble) in FiveM Legacy and RedM: proximity and voice modes, radio, phone, instance and spectator voice, mutes, submixes, an external voice server, `mumbleConnected`. Push-to-talk and disabled controls: `skills/common/input.md`; buckets `skills/common/networking.md`.

## Contents

Core Rules - After Every Voice Connect - Proximity - Channels And Listening - Targets, Radio And Phone - Mutes And Trust - Audio Modes And Submixes - External Voice Server - Enhanced

## Core Rules

- Until voice is connected, the channel, target, listen, override and `MumbleSetTalkerProximity` natives return without doing anything. Set voice up on `mumbleConnected`, and once at resource start if `MumbleIsConnected()` is already true. Voice never connects without OneSync or while the player has voice chat off.
- Two separate steps decide who hears a voice: the server sends it to the speaker's channel or selected target, then each listener's client applies distance or a volume override. A radio needs both.
- Everyone starts in the channel Root. With default audio and no proximity set, players in Root hear each other across the whole map at full volume.
- Voice ignores routing buckets: players at the same coordinates in different buckets can hear each other. Give each instance its own voice channel.
- Nothing is cleaned up when your resource stops. On start clear your targets, call `MumbleSetVoiceTarget(0)` and `MumbleClearVoiceChannel()`; undo channels, listens, overrides and submixes in `onResourceStop`.

(verified: `MumbleVoice.cpp`, `MumbleClient.cpp`, `MumbleAudioOutput.cpp`, `voip-server-mumble/src/client.cpp`, citizenfx/fivem 7ed0acb0)

## After Every Voice Connect

- Restore state on every `mumbleConnected(address, reconnecting)` and ignore the flag: after a network drop it is `false`; it is `true` only after `MumbleSetServerAddress`. `mumbleDisconnected` does not fire for a drop, only when a script or the player's setting switches voice off.
- The client restores your channel, proximity and selected target ID. Lost: target contents, listens, volume overrides and the server-side mute. An empty selected target reaches nobody.
- A lost listen needs remove, a wait of more than 500 ms, then add. Adding alone does nothing; remove and add in one tick cancel out.
- Volume overrides also reset, without any event for you, when the other player reconnects to voice or you change the output device. Set them when a transmission starts.

```lua
local RADIO_TARGET = 2
local listens = {}      -- [channel] = true
local radioMembers = {} -- [serverId] = true, kept up to date by the server

local function applyVoice()
    MumbleSetVoiceTarget(0)
    MumbleClearVoiceTarget(RADIO_TARGET)
    for serverId in pairs(radioMembers) do
        MumbleAddVoiceTargetPlayerByServerId(RADIO_TARGET, serverId)
    end

    for channel in pairs(listens) do
        MumbleRemoveVoiceChannelListen(channel)
    end
    Wait(1000)
    for channel in pairs(listens) do
        MumbleAddVoiceChannelListen(channel)
    end
end

AddEventHandler("mumbleConnected", applyVoice)

CreateThread(function()
    if MumbleIsConnected() then applyVoice() end
end)
```

(verified: `MumbleVoice.cpp`, `MumbleClient.cpp`, citizenfx/fivem 7ed0acb0)

## Proximity

- The range is the smaller of the listener's output distance and the speaker's input distance. `MumbleSetTalkerProximity` sets both, so a player in whisper mode does not hear a shout.
- For voice modes change only `MumbleSetAudioInputDistance(range)` and keep `MumbleSetAudioOutputDistance` at the largest mode. With `setr voice_useSendingRangeOnly true` only the speaker's distance counts.
- `0.0` means no limit, not silence: with 0 on one side the other side's value applies, with 0 on both there is no limit. Leaving a server resets it to 0.

(verified: `MumbleAudioOutput.cpp`, `MumbleClient.cpp`, citizenfx/fivem 7ed0acb0)

## Channels And Listening

- Create every channel with `MumbleCreateChannel(id)` at server start, before players connect. Clients already on voice cannot join or listen to a channel created later until they reconnect to voice.
- `MumbleSetVoiceChannel(id)` on a number that does not exist creates a temporary channel, deleted when its last member leaves. Listeners do not count as members, and a listen on it is not renewed when the channel is made again. Listen only to channels created at server start.
- Leave with `MumbleClearVoiceChannel()`. `MumbleSetVoiceChannel(0)` puts the player in a separate "Game Channel 0", away from everyone in Root.
- `MumbleGetVoiceChannelFromServerId` returns `0` for Root, for channel 0 and while you are not connected, and `-1` for a player who is not on voice.

(verified: `ServerMumbleVoice.cpp`, `messagehandler.cpp`, `channel.cpp`, `MumbleVoice.cpp`, citizenfx/fivem 7ed0acb0)

## Targets, Radio And Phone

- Target IDs are 1-30; `MumbleSetVoiceTarget(0)` goes back to talking to your channel.
- While a target is selected, only that target hears you, not your own channel. Root cannot be added (`MumbleAddVoiceTargetChannel(id, n)` always means game channel `n`), so add nearby players to the radio target if they should still hear the speaker.
- Selecting a target works at once, but its contents reach the server in a batch every 500 ms. Fill the radio target in advance and only switch IDs on key press.
- Targets do not bypass distance: each listener must call `MumbleSetVolumeOverrideByServerId(speaker, 1.0)` when the transmission starts and `-1.0` when it ends.
- When a member leaves, rebuild the target: `MumbleClearVoiceTargetPlayers(id)`, then add the remaining members. `MumbleRemoveVoiceTargetPlayerByServerId` does nothing once that player is off voice, and the old entry can later send your call to a new player.

(verified: `MumbleVoice.cpp`, `MumbleClient.cpp`, `voip-server-mumble/src/client.cpp`, citizenfx/fivem 7ed0acb0)

## Mutes And Trust

- Built-in voice has no access control: a modified client can join or listen to any channel and lift its own server mute, and no server native shows who listens. Your channel permissions bind honest clients only. Never treat voice as private.
- `MumbleSetPlayerMuted(src, true)` marks only the current voice connection. It does nothing before the player is on voice and is gone after a reconnect, which a player causes by toggling voice chat in settings. Keep your own list and re-apply:

```lua
local muted = {} -- [source] = true

CreateThread(function()
    while true do
        Wait(5000)
        for src in pairs(muted) do
            if not MumbleIsPlayerMuted(src) then
                MumbleSetPlayerMuted(src, true)
            end
        end
    end
end)

AddEventHandler("playerDropped", function()
    muted[source] = nil
end)
```

(verified: `ServerMumbleVoice.cpp`, `messagehandler.cpp`, `voip-server-mumble/src/client.cpp`, citizenfx/fivem 7ed0acb0)

## Audio Modes And Submixes

- Set the `voice_*` convars with `setr` in `server.cfg`; with `set` they never reach clients. Default: full volume, hard cut at the range. `voice_use2dAudio` fades with distance; `voice_use3dAudio` adds direction and wins over 2D; `voice_useNativeAudio` replaces these modes and is read only when a voice user connects.
- `MumbleSetSubmixForServerId(serverId, submixId)` needs `voice_useNativeAudio true`. Pass a server ID, not the loop index of `GetActivePlayers()` as the docs sample does. It stays set until you pass `-1`, so reset it when the transmission ends and when the player leaves.
- With native audio every changed override or submix restarts that player's voice stream: never fade an override per frame.
- `CreateAudioSubmix(name)` returns the same ID for the same name; submixes cannot be deleted. The mixer holds 40 including the game's own, then you get `-1`. Create one per effect, never one per player.
- RedM with native audio ignores the size of an override: from the code, `0.0` still plays at full volume. Do not use it as a local mute there (inferred, not checked in game).

(verified: `NuiAudioSink.cpp`, `MumbleAudioOutput.cpp`, citizenfx/fivem 7ed0acb0)

## External Voice Server

- A separate FXServer for voice needs `set mumble_allowExternalConnections true`, or it rejects everyone who is not a player on it. This also removes the player ID check: firewall that server and keep the setting off on the game server.
- `MumbleCreateChannel`, `MumbleSetPlayerMuted` and `MumbleIsPlayerMuted` act only on the server that runs them, so run them there.
- `MumbleSetServerAddress("", -1)` does not switch back to the built-in server, although the native docs say so. Pass the game server's own host and port. The override ends when the player leaves the server.

(verified: `voip-server-mumble/src/server.cpp`, `messagehandler.cpp`, `MumbleVoice.cpp`, citizenfx/fivem 7ed0acb0)

## Enhanced

- On FiveM for GTAV Enhanced, Mumble natives work only with `setr sv_mumble true`, all voice targets behave as one, and the `voice_use*` convars are gone. New code uses the server-side API (`CreateVoiceChannel`, `AddPlayerToVoiceChannel`), where the server owns membership and mutes. ([Voice docs](https://docs.fivem.net/docs/scripting-manual/voice/); not checked in source)
