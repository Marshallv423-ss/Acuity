from pathlib import Path
r = Path('bench/research/RESULTS_CLAUDE.md'); s = r.read_text(encoding='utf-8')
start = s.index("| Setting | 1920×1080 | 3840×2160 | Composite |")
end = s.index("Data: [claude_timing.json]")
table = Path('bench/build/perf/table.md').read_text(encoding='utf-8')
r.write_text(s[:start] + table + s[end:], encoding='utf-8')
m = Path('README.md'); t = m.read_text(encoding='utf-8')
a = t.index("| Mode | 1080p | 4K |"); b = t.index("Runtime was measured on D3D11.")
t = t[:a] + Path('bench/build/perf/readme_table.md').read_text(encoding='utf-8') + t[b:]
t = t.replace("Lite is also at least as fast as all of them except RCAS without its denoiser.",
              "Lite is also as fast as the fastest of them, RCAS without its denoiser, and faster than the rest.")
m.write_text(t, encoding='utf-8')
print('ok')
