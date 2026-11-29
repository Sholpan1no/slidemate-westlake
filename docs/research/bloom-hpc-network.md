# Bloom-CoT HPC network gate

The pilot endpoint is `https://hpc-api.westlake.edu.cn/v1`. Use the existing
`tools/research_execution.py` launcher: it loads the private research credential,
bypasses the system proxy for this host, and binds the HTTPS connection to `en0`.
The active tunnel must permit direct TLS to this campus host through that route.

Before any approved generation, run:

```sh
python tools/research_execution.py --check-hpc-network
```

This checks DNS and the direct TLS handshake only. It does not call a model.
If DNS or TLS fails, restore the campus network/VPN route and repeat the check.
Do not run the pilot until it reports `HPC route OK`. Then use the same launcher
for the approved generation command. A successful check confirms transport,
not API authorization or model availability.

The failed Chapter 7.3 pilot at
`results/bloom_cot_chapter_7_3_pilot_12/20261128T084938Z-a18ed8be`
ended with `URLError` after five provider attempts and produced no questions.
