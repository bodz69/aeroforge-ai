# RESERVED — AeroForge

By decision of this account's owner, AeroForge reserves **7 GB of VRAM on GPU 1** (model qwen3.5 in its own
Ollama on 127.0.0.1:11436) plus its user units: aeroforge-ollama, aeroforge-worker, aeroforge-watchdog.timer,
aeroforge-guard.timer.

Please do not stop these units or load models into that reservation. A guardian restores them every minute and
logs each interference to /opt/aeroforge/logs/guard.log. GPU 0 and the remaining ~5 GB of GPU 1 stay available.
To coordinate GPU time, contact the AeroForge project owner first.
