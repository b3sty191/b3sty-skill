# Colshapes

Use for built-in zones with enter/leave events on server or client: `CreateColshapeSphere`/`Circle`/`Cylinder`/`Cuboid`/`Rectangle`/`Polygon`, `onColshapeEnter`, `onColshapeExit`, `IsPointInsideColshape`, safe zones, trigger areas. ox_lib zones: `skills/common/ox-lib.md`. Buckets and entity handles: `skills/common/networking.md`. Checking a claimed position: `skills/common/client-input-validation.md`.

## Contents

- When To Use Them
- Events
- Which Entities Trigger
- Creating Shapes
- Ids And Ownership
- Server Zone Example
- Review Questions

## When To Use Them

- The natives exist in client and server scripts of RedM and FiveM Legacy (added July 2026; older builds lack them).
- On the server they replace distance loops and client "I entered the zone" events: the server detects the entry itself. Still check the position again before a valuable action, because events arrive late and can be missed.
- Server events need OneSync. With `onesync off` players never trigger a shape, although the create natives still return valid ids.
- For a one-off check use `IsPointInsideColshape(shape, x, y, z)`: it answers at once and ignores the entity type filter.

(verified: `ColshapeScriptFunctions.cpp`, `ColshapeEntityFeed.cpp`, `ServerGameState.cpp`, citizenfx/fivem 7ed0acb0)

## Events

- Both events pass exactly `(entity, shapeId)` and go to every resource that handles them, for the shapes of all resources. Look `shapeId` up in your own table first. `source` is an empty string, never the player.
- **Deleting a shape sends no exit.** Neither `DeleteColshape` nor a stop of the owning resource fires `onColshapeExit`. Undo effects yourself for everyone recorded as inside, before deleting and in `onResourceStop`, where your shapes still exist.
- **Enter can come before exit.** Events for one entity are ordered by shape id: a teleport from shape 5 to shape 2 gives enter 2, then exit 5. Keep a set of shapes per entity; `zone[entity] = nil` on every exit wipes the zone just entered.
- Creating a shape around entities already there fires enter for each without movement, so after a resource restart everybody inside enters again. Make enter logic safe to run twice.
- **The entity in an exit can be gone.** After a deletion or disconnect the server exit comes after `entityRemoved` and `playerDropped`: `DoesEntityExist` is false, and `GetEntityCoords`, `IsPedAPlayer` and `NetworkGetEntityOwner` throw `Tried to access invalid entity`. Store the player on enter and read that table on exit.
- Check `DoesEntityExist(entity)` in server enter handlers too: entities being deleted are still sampled until the server removes them.
- Server handlers run at least two frames (about 100 ms) after the position sample, and samples are 50 ms apart or more. Not usable for hit detection or race timing.
- Only single positions are tested, not the path between them. At 50 m/s an entity moves 2.5 m or more per sample and skips a thinner shape without any event: make trigger zones deeper.
- An event can still arrive for a shape deleted one frame earlier. If its id was reused at once, the event names the new shape.

(verified: `ColshapeScriptFunctions.cpp`, `ColshapeEntityFeed.cpp`, `ResourceEventComponent.cpp`, `ServerGameState.cpp`, citizenfx/fivem 7ed0acb0)

## Which Entities Trigger

- A new shape reports every entity type: ambient peds, vehicles and props as well as players. Types are sync types, not `GetEntityType` values: player is `11` on FiveM and `12` on RedM (full tables: `ext/native-decls/SetColshapeEntityType.md`).
- There is no "players only" switch. Disable all others with a loop over `0..63`; on RedM the documented table leaves out types the server also samples.
- **Routing buckets are ignored.** Players of every instance trigger a server shape at those coordinates. Compare `GetEntityRoutingBucket(entity)` on enter; a later bucket change alone fires no event.
- On a FiveM server a ped in a vehicle counts at the vehicle's origin: vehicle, driver and passengers each fire their own event. Only the origin point counts, not the body.
- A client sees only entities that exist in its game, so one that streams out fires an exit without having left (inferred: the game drops it from its pools). Never count players or pay rewards from client shapes.
- Client type filter: entities that are not networked get one type per pool, so a local boat or helicopter counts as automobile.

(verified: `ColshapeManager.h`, `ColshapeEntityFeed.cpp`, `SyncTrees_Five.h`, citizenfx/fivem 7ed0acb0)

## Creating Shapes

- Creators return an integer id from `0`, or `-1` on failure. Both are truthy in Lua: test `shape >= 0`.
- **A valid id does not prove a working shape.** `-1` comes only for NaN, infinity, a negative radius or size, fewer than 3 polygon points, or no free id. Zero or missing sizes and `minZ` above `maxZ` are accepted and practically never match: validate config values yourself.
- **Pass floats.** `CreateColshapeSphere(100, 200, 30, 5)` returns a normal id for a zero-size sphere at the map origin; negative whole numbers give `-1`. Add `+ 0.0` to config and JSON numbers (`skills/common/native-usage.md` -> InvokeNative Pitfalls).

| Shape | Arguments | Height |
| --- | --- | --- |
| Sphere | `x, y, z, radius` | part of the radius |
| Circle | `x, y, radius` | unlimited |
| Cylinder | `x, y, z, radius, height` | z is the middle: `z - height/2` to `z + height/2` |
| Cuboid | `x, y, z, width, depth, height` | z is the middle; cannot be rotated |
| Rectangle | `x, y, z, width, depth, heading` | unlimited, the z is never used |
| Polygon | `minZ, maxZ, points` | `minZ` to `maxZ` |

- For a cylinder or cuboid standing on the ground pass `groundZ + height / 2`.
- Rectangle heading is in radians, counter-clockwise: use `math.rad(degrees)`.
- Polygon points are one flat list `{ x1, y1, x2, y2, x3, y3 }`. A list of `vector2` or `{ x =, y = }` tables returns `-1`. Overlapping parts of a self-crossing outline count as outside.
- Shapes cannot be moved, resized or listed: delete and create again. `GetColshapePolygonData` returns only the two heights, so keep the points yourself.

(verified: `ColshapeManager.h`, `ColshapeScriptFunctions.cpp`, citizenfx/fivem 7ed0acb0)

## Ids And Ownership

- `DeleteColshape(nil)` deletes shape `0`, and any resource can delete any shape: check the id before the call.
- Freed ids are reused, last freed first. A resource with shapes 0, 1, 2 gets 2, 1, 0 after a restart: never hard-code ids or keep them in KVP, state bags or another resource.
- Server and client lists are separate and both count from 0. Send coordinates to the other side, never a shape id.
- The owner is the resource whose code calls the create native. Shapes made inside a zone library's export belong to the library and outlive the caller: the library must delete them on the caller's `onResourceStop`.
- At most 65536 shapes exist at once per side, over all resources.

(verified: `ColshapeScriptFunctions.cpp`, citizenfx/fivem 7ed0acb0)

## Server Zone Example

```lua
local PLAYER = 11 -- FiveM; use 12 on RedM

local zones = {}  -- [shape] = { name, coords, radius, height, bucket, onEnter, onExit }
local inside = {} -- [shape] = { [entity] = src }

local function createZone(zone)
    local c = zone.coords -- z is the ground
    local shape = CreateColshapeCylinder(c.x + 0.0, c.y + 0.0, c.z + zone.height / 2,
        zone.radius + 0.0, zone.height + 0.0)
    if shape < 0 then error(("zone %s was rejected"):format(zone.name)) end
    for entityType = 0, 63 do
        SetColshapeEntityType(shape, entityType, entityType == PLAYER)
    end
    zones[shape], inside[shape] = zone, {}
    return shape
end

local function leave(shape, entity)
    local src = inside[shape][entity]
    if not src then return end
    inside[shape][entity] = nil
    zones[shape].onExit(src) -- the player may already be gone
end

local function deleteZone(shape)
    if not zones[shape] then return end
    for entity in pairs(inside[shape]) do leave(shape, entity) end
    DeleteColshape(shape)
    zones[shape], inside[shape] = nil, nil
end

AddEventHandler("onColshapeEnter", function(entity, shape)
    local zone = zones[shape]
    if not zone or not DoesEntityExist(entity) then return end
    if GetEntityRoutingBucket(entity) ~= (zone.bucket or 0) then return end
    local src = NetworkGetEntityOwner(entity)
    if src <= 0 or inside[shape][entity] then return end
    inside[shape][entity] = src
    zone.onEnter(src)
end)

AddEventHandler("onColshapeExit", function(entity, shape)
    if zones[shape] then leave(shape, entity) end
end)

AddEventHandler("onResourceStop", function(resource)
    if resource ~= GetCurrentResourceName() then return end
    for shape in pairs(zones) do deleteZone(shape) end
end)
```

`onEnter` and `onExit` must not yield.

## Review Questions

- Is every event filtered by the resource's own shape ids, entity type and bucket?
- Is leave logic run by hand before `DeleteColshape` and on resource stop?
- Does the exit handler work when the entity and player no longer exist?
- Are arguments floats, sizes above zero, headings in radians, z the middle?
