# mitmproxy-record

Capture a sandboxed `custom_command`/`custom_poc`'s HTTP traffic with mitmproxy and bind it to
Aiszxen's evidence chain (`offensive_traffic` table).

## 1. Install mitmproxy

```bash
sudo apt install mitmproxy          # or: pipx install mitmproxy
```

## 2. Run the recording proxy with the addon

```bash
cd ~/Aiszxen
export AISZX_TASK_ID=OT-...           # the offensive task id (from `offensive list`/`status`)
export AISZX_INTENT_ID=I-...          # optional: the specific intent
export AISZX_CAPTURE_FILE=/tmp/traffic.jsonl
mitmdump -s contrib/mitmproxy-record/mitm_record.py --listen-port 8080
```

Each request/response pair is hashed (SHA-256) and written as one JSON line.

## 3. Configure the sandbox to egress through the proxy

`~/.config/aiszx/framework.yaml`:

```yaml
offensive:
  allow_custom_commands: true
  sandbox:
    enabled: true
    image: alpine                       # or kalilinux/kali-rolling
    proxy: http://127.0.0.1:8080        # the mitmdump listener
    network: bridge                     # container reaches the host proxy via host.docker.internal
```

## 4. Run a task and approve the custom command

See `docs/usage/offensive.md`. The `custom_command` adapter builds `docker run … --network bridge
--add-host host.docker.internal:host-gateway` with `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY` pointed at the
proxy, so the container's HTTP egress is captured.

## 5. Import the capture into the evidence chain

```bash
cd ~/Aiszxen
.venv/bin/python contrib/mitmproxy-record/import_traffic.py /tmp/traffic.jsonl
```

Then inspect the rows:

```bash
sqlite3 ~/.local/share/aiszx/aiszx.db \
  "SELECT method, url, host, req_hash, resp_hash FROM offensive_traffic;"
```
