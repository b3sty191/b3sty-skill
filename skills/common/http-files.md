# HTTP And Resource Files

Use for server-side web requests and files: `PerformHttpRequest`, `PerformHttpRequestAwait`, webhooks, `SetHttpHandler`, `LoadResourceFile`, `SaveResourceFile`, `io.open`, `os.rename`, `files {}`. Endpoint exposure, secrets and the sandbox: `skills/common/server-hardening.md`. NUI requests: `skills/common/nui.md`.

## Contents

Calling A Web Service, Answering HTTP Requests, Saving Files, Reading Files And Lua `io`, What Clients Can Download.

## Calling A Web Service

- Put your own timer around every request. The built-in 5 second check runs only while the connection has traffic, so a silent server can leave `PerformHttpRequestAwait` waiting without end. (inferred from `HttpClient.cpp` and a libcurl 8.12.1 probe)
- Treat status `0` and your own timeout as "outcome unknown", not "failed". Retry a payment or grant only with an idempotency key that stays the same across retries.
- For status 400 and above the callback gets `body = nil`, an empty header table, and a fourth argument `HTTP <code>: <body>`. `Retry-After` on a 429 cannot be read: use a fixed backoff, or decode the JSON body from the error text.
- `https` does not prove who answered: certificate and host name checks are off. Verify a signature over the body before you grant value on it.
- Send text only: the request body silently ends at the first NUL byte, so encode images and msgpack as base64.
- Use the final URL for a POST. After a 301 or 302 the request is repeated without its body (inferred, same probe). `{ followLocation = false }` as the sixth argument hands you the 3xx instead.
- Lower-case header names before reading them. Tables keep the other side's spelling, here and in `request.headers`. A repeated reply header is an array; a repeated request header keeps only the first value.

```lua
local function request(url, method, body, headers, timeoutMs)
    local p = promise.new()
    local done = false

    local function finish(status, text, replyHeaders, err)
        if done then return end
        done = true
        p:resolve({
            ["status"] = status,
            ["body"] = text or (err and err:match("^HTTP %d+: (.*)$")),
            ["headers"] = replyHeaders or {},
            ["error"] = err,
        })
    end

    PerformHttpRequest(url, finish, method, body, headers)
    SetTimeout(timeoutMs, function()
        finish(0, nil, nil, "timeout")
    end)

    return Citizen.Await(p)
end
```

(verified: `HttpScriptFunctions.cpp`, `HttpClient.cpp`, `scheduler.lua`, citizenfx/fivem 7ed0acb0)

## Answering HTTP Requests

- Answer every request exactly once, on every path. After an error or a resource stop nothing is sent and the client waits for the timeout. A second `response.send` is not ignored: it writes extra bytes where a keep-alive client expects its next reply.
- Call `response.writeHead` right before `response.send`, after the slow work. A request may stay open 300 seconds (`sv_httpHandlerConnectionTimeoutSeconds`), but a later packet from the client or any write, including `writeHead`, resets the timer to 5 seconds (`sv_tcpConnectionTimeoutSeconds`). So a POST whose body arrives after its headers has 5 seconds for its query.
- Do not wait for a body that may not come. `setDataHandler` fires once with the whole body and never without one. A `Content-Length` body is kept until you register; a small chunked body is usually gone before that. Refuse requests without `Content-Length`.
- Start the work in the data handler. A request over 5 MiB is cut off without a status code after your handler ran; only `setCancelHandler` fires.
- Throttle inside the handler. The built-in limiter barely slows a flood, and peers in `sv_proxyIPRanges` (default `10.0.0.0/8 127.0.0.0/8 192.168.0.0/16 172.16.0.0/12`) skip it, so nobody behind a local reverse proxy is limited.
- Strip the port from `request.address` before comparing it or keying a throttle: it is `ip:port`, and the port changes per connection.
- Do not start a resource name with lower-case `client`, `files` or `perf` when it serves HTTP. `/client`, `/files` and `/perf` match by prefix and win: a handler in `performance` never runs.

```lua
local TOKEN <const> = GetConvar("shop_http_token", "")
local MAX_BODY <const> = 16384

SetHttpHandler(function(request, response)
    local answered = false

    local function reply(status, data)
        if answered then return end
        answered = true
        response.writeHead(status, { ["Content-Type"] = "application/json" })
        response.send(json.encode(data))
    end

    if request.method ~= "POST" or request.path ~= "/orders" then
        return reply(404, { ["error"] = "not found" })
    end

    local headers = {}
    for name, value in pairs(request.headers) do
        headers[name:lower()] = value
    end

    if TOKEN == "" or headers["x-api-token"] ~= TOKEN then
        return reply(401, { ["error"] = "unauthorized" })
    end

    local length = tonumber(headers["content-length"])
    if not length or length <= 0 or length > MAX_BODY then
        return reply(length and length > MAX_BODY and 413 or 411, { ["error"] = "bad length" })
    end

    request.setCancelHandler(function()
        answered = true
    end)

    request.setDataHandler(function(body)
        local ok, err = pcall(function()
            local order = json.decode(body)
            if type(order) ~= "table" then
                return reply(400, { ["error"] = "bad json" })
            end

            -- Validate every field and do the work, then answer.
            reply(200, { ["ok"] = true })
        end)

        if not ok then
            print(("order request failed: %s"):format(err))
            reply(500, { ["error"] = "internal error" })
        end
    end)
end)
```

(verified: `ResourceHttpHandler.cpp`, `Http1Server.cpp`, `HttpServerManager.cpp`, `UvTcpServer.cpp`, `KeyedRateLimiter.h`, citizenfx/fivem 7ed0acb0)

## Saving Files

- Allowlist every file name built from input, for example `^[%w_-]+$` plus a length cap. `SaveResourceFile` checks only the resource name: despite the sandbox docs it accepts `..` and, on Linux, follows symlinks.
- Pass `#data` as the length. `-1` and `0` stop at the first NUL byte; a length larger than the string writes unrelated server memory into the file.
- `SaveResourceFile` returns `1` or `false`, never nil. `false` means no permission or a missing folder: folders are not created, so call `os.createdir("@resource/data")` first.
- `1` does not prove the data is on disk. The file is emptied first and the write result ignored, so a crash or full disk leaves it cut off. Keep a backup of the last good copy, read the file back, and fall back to the backup when `json.decode` returns nil.
- Do not trust the result of `os.rename` on Linux: success returns `nil`, a "Permission denied" text and `13`; failure returns `true`. Read the target file instead.

```lua
local RESOURCE <const> = GetCurrentResourceName()
os.createdir(("@%s/data"):format(RESOURCE))

local function saveJson(name, value)
    if type(name) ~= "string" or #name > 64 or not name:match("^[%w_-]+$") then
        return false
    end

    local path = ("data/%s.json"):format(name)
    local old = LoadResourceFile(RESOURCE, path)
    if old and json.decode(old) and not SaveResourceFile(RESOURCE, path .. ".bak", old, #old) then
        return false
    end

    local data = json.encode(value)
    SaveResourceFile(RESOURCE, path, data, #data)
    return LoadResourceFile(RESOURCE, path) == data
end
```

(verified: `MetadataScriptFunctions.cpp`, `FilesystemPermissions.cpp`, `PlatformDevice.Posix.cpp`, `LuaOS.cpp`, citizenfx/fivem 7ed0acb0)

## Reading Files And Lua `io`

- A server-side file does not hide a secret from other resources: server-side `LoadResourceFile` reads any file of any known resource, scripts included, and never checks the caller.
- Do not use `io.lines(path)`: it yields nothing and raises no error. `f:lines()` works but skips blank lines. Split the text from `LoadResourceFile` yourself instead.
- Never patch a file in place. `f:write` cuts the file at the current position, so seek-and-overwrite deletes everything behind it. On Linux a `+` mode opens an existing file write-only. Rewrite the whole file.
- Check every `f:write`. `io.open(path, "w")` on another resource's existing file without permission returns a read-only handle; only the write returns nil.

(verified: `LuaIO.cpp`, `MetadataScriptFunctions.cpp`, citizenfx/fivem 7ed0acb0)

## What Clients Can Download

- Name client files narrowly. Manifest globs have no exclude and match dotfiles: `files { '**/*' }` ships `server/*.lua`, `.env` and `.git`, as does a broad `client_scripts` or `shared_scripts` glob. The manifest is always shipped, so keep secrets out of its comments.
- Use a table with a plural key. `files 'a.json'` and `server_scripts 'main.lua'` are ignored; write `files { 'a.json' }` or the singular `file 'a.json'`.
- Send runtime data by event or state bag. Client files are packed at resource start; later changes wait for a restart.

(verified: `ResourceFilesComponent.cpp`, `ResourceMetaDataComponent.cpp`, `resource_init.lua`, citizenfx/fivem 7ed0acb0)
