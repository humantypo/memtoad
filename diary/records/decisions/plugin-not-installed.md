---
{
  "date": "2026-06",
  "id": "plugin-not-installed",
  "kind": "decision",
  "level": "principle"
}
---
## plugin-not-installed (June 2026)

Memtoad is distributed as a Claude Code plugin (`skills/` + `commands/` + `.claude-plugin/plugin.json`) rather than an install script that copies files into each project.

**Why**: The copy-in-project model creates a frozen-firmware problem — each installed project has a static snapshot of the skills at install time. When Memtoad improves, existing projects don't benefit without a manual re-install. The plugin system delivers skills globally from one source; updating the plugin once propagates to every project immediately. The only per-project artifacts are the `diary/` files, which are data, not firmware. (→ bootstrap-owns-project-init)