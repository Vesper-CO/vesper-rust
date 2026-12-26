#!/usr/bin/env python3
"""Renames Horizon's client to Vesper and switches off everything that talks to Horizon's servers.

Usage: python rebrand.py <unpacked horizon source folder>

Every edit is checked: a REQUIRED edit that no longer matches (Horizon changed that code) stops the build,
so a half-rebranded client is never published. OPTIONAL edits only warn.
"""
import pathlib, re, sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "src")
CLIENT_CRATES = ["horizon-client", "horizon-client-render", "horizon-client-core", "horizon-client-input"]
failures, done = [], []


def edit(rel, pattern, repl, required=True, regex=False, flags=0):
    p = root / rel
    if not p.exists():
        (failures if required else done).append(f"missing file {rel}")
        return
    text = p.read_text(encoding="utf-8")
    new, n = (re.subn(pattern, repl, text, flags=flags) if regex else (text.replace(pattern, repl), text.count(pattern)))
    if n == 0:
        (failures if required else done).append(f"{'REQUIRED' if required else 'optional'} edit not found in {rel}: {pattern[:60]!r}")
        return
    p.write_text(new, encoding="utf-8")
    done.append(f"ok  {rel} ({n})")


def first(*rels):
    """The first of these paths that exists (Horizon moves files between nightlies), else the first one."""
    return next((r for r in rels if (root / r).exists()), rels[0])


# ---- window titles, boot splash, title screen -------------------------------------------------
# The window title is set in a few places (Horizon moves it between files, so each is optional; the sweep over every
# client string further down catches any that are left).
G = "crates/horizon-client/src/game"
for name in ["no_resources.rs", "window_handler.rs", "loading_screen.rs"]:
    edit(first(f"{G}/runtime/{name}", f"{G}/{name}"), '.with_title("Horizon")', '.with_title("Vesper")', required=False)
edit("crates/horizon-client/src/game.rs", '.with_title("Horizon")', '.with_title("Vesper")', required=False)
edit(first(f"{G}/runtime/split/windows.rs", f"{G}/split/windows.rs"), '"Horizon', '"Vesper')
# The loading screen's wordmark, drawn letter by letter.
edit("crates/horizon-client/src/ui_theme.rs", 'let word = "Horizon";', 'let word = "Vesper";')

# ---- the loading screen as a world opens ------------------------------------------------------------
# Horizon draws its own mark there because it ships none of Mojang's art. The logo is in the game files the player's own
# account downloaded, so draw it from those, as Minecraft does: white on red, or on black with Monochrome Logo on.
def mojang_loading_screen():
    mark = root / first(f"{G}/interface/loading_mark.rs", f"{G}/loading_mark.rs")
    overlay = root / "crates/horizon-client-render/src/level_loading.rs"
    edits = [
        (mark, "const TILE: u32 = 0xFF16_181F;", "const TILE: u32 = 0xFFEF_323D;"),
        (overlay,
         "            for &([x, y, rw, rh], color) in logo {\n"
         "                let color = faded(modulate(color, tint), logo_alpha);\n"
         "                let rect = [x as f32, y as f32, rw as f32, rh as f32];\n"
         "                batch.fill_native(atlas, rect, color, blend);\n"
         "            }\n",
         "            // Vesper: the player's own copy of Mojang's logo. Its left half is stored above its right half.\n"
         "            let _ = logo;\n"
         "            let Some(r) = atlas.sprites.get(\"gui/title/mojangstudios\").copied() else {\n"
         "                return;\n"
         "            };\n"
         "            let (x, y, half, height) = logo_layout(w, h);\n"
         "            let middle = (r.v0 + r.v1) / 2.0;\n"
         "            let color = faded(modulate(u32::MAX, tint), logo_alpha);\n"
         "            let blend = if blend == Blend::Alpha { Blend::AlphaAdd } else { blend };\n"
         "            let start = batch.vertices.len();\n"
         "            for (left, v0, v1) in [(x, r.v0, middle), (x + half, middle, r.v1)] {\n"
         "                let part = crate::hud::Rect { v0, v1, ..r };\n"
         "                batch.rect_uv(left as f32, y as f32, half as f32, height as f32, part, color);\n"
         "            }\n"
         "            batch.blend_since(start, blend);\n"),
    ]
    # Both or neither: Horizon's mark on red would be neither screen.
    if any(not f.exists() or f.read_text(encoding="utf-8").count(old) != 1 for f, old, _ in edits):
        done.append("skipped Mojang's loading screen: Horizon changed that code")
        return
    for f, old, new in edits:
        f.write_text(f.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    done.append("ok  Mojang's loading screen")


mojang_loading_screen()

# The version line on the title screen ("Horizon 26.x (Rust)") and the nightly label in the corner.
TITLE = first("crates/horizon-client/src/title/draw.rs", "crates/horizon-client/src/title.rs")
edit(TITLE,
     r'let version = format!\("Horizon \{\} \(Rust\)",[^;]*;\s*batch\.text\(atlas, &version[^;]*;', "", regex=True)
edit(TITLE,
     r'if let Some\(nightly\) = horizon_core::release::nightly_label\(\) \{\s*batch\.text\(atlas, &nightly[^;]*;\s*\}', "", regex=True)

# ---- settings -----------------------------------------------------------------------------------
edit("crates/horizon-client-render/src/settings_shell.rs", 'Text::literal("Horizon")', 'Text::literal("Vesper")')

# ---- nothing is sent to Horizon's servers ---------------------------------------------------------
edit("crates/horizon-telemetry/src/lib.rs", "        _ => Some(DEFAULT_ENDPOINT.to_owned()),", "        _ => None,")
edit("crates/horizon-cosmetics/src/lib.rs", "pub const ON_BY_DEFAULT: bool = true;", "pub const ON_BY_DEFAULT: bool = false;")
# Discord presence: use Vesper's own Discord application when the build gives its id (VESPER_DISCORD_APP_ID),
# otherwise switch the presence off. Horizon moved this into the horizon-discord crate.
import os
discord_id = os.environ.get("VESPER_DISCORD_APP_ID", "").strip()
if discord_id.isdigit():
    edit("crates/horizon-discord/src/lib.rs", 'pub const DISCORD_APP_ID: &str = "1563857609738690560";',
         f'pub const DISCORD_APP_ID: &str = "{discord_id}";')
else:
    edit("crates/horizon-discord/src/lib.rs", "pub fn start(automated: bool) {\n",
         "pub fn start(automated: bool) {\n    if true {\n        return; // no Discord application of Vesper's own\n    }\n")
# ---- remaining visible text and links -------------------------------------------------------------
edit("crates/horizon-client/src/no_resources.rs", "Download the launcher at playhorizon.dev, then press Play there.", "Open Vesper and press Play there.", required=False)
edit("crates/horizon-client/src/lan/mod.rs", "This server is for the Horizon client: playhorizon.dev", "This server is for the Vesper client: github.com/jakedev2/vesper", required=False)
edit("crates/horizon-client/Cargo.toml", 'description = "Horizon native development client"', 'description = "Vesper"', required=False)

# Any other string that starts with the name: menus, tooltips, logs, the F3 screen, user agents.
count = 0
for crate in CLIENT_CRATES:
    for f in (root / "crates" / crate / "src").rglob("*.rs"):
        t = f.read_text(encoding="utf-8")
        n = re.sub(r'"Horizon(?=["\s:{/])', '"Vesper', t)
        if n != t:
            f.write_text(n, encoding="utf-8"); count += 1
done.append(f"ok  text strings in {count} client source files")

# Language files, every language.
langs = list((root / "crates/horizon-client/assets/horizon/lang").glob("*.json"))
for f in langs:
    t = f.read_text(encoding="utf-8")
    f.write_text(re.sub(r"\bHorizon\b", "Vesper", t), encoding="utf-8")
done.append(f"ok  {len(langs)} language files")

# The first window (painted before the engine loads) draws the name big; it lives in horizon-threads, which the
# client-crate sweep above does not reach.
edit("crates/horizon-threads/src/boot_paint.rs", '"Horizon".encode_utf16()', '"Vesper".encode_utf16()', required=False)

# ---- Vesper's HUD editor ------------------------------------------------------------------------------------
# Replaces Horizon's HUD editor buttons with Vesper's menu (patches/vesper_hud_panel.rs, drawn with the design system's
# Ui, and patches/vesper_hud.rs, the glue to the settings) and adds a small button for it to the pause menu's icon row,
# beside the game's own. Every edit is checked first and all are made together, or none: a Horizon update that moves
# this code only skips the editor (Horizon's own stays) instead of breaking the build.
# Set VESPER_HUD_EDITOR = False to turn it off.
VESPER_HUD_EDITOR = True


def vesper_hud_editor():
    here = pathlib.Path(__file__).resolve().parent / "patches"
    panel_src, glue_src = here / "vesper_hud_panel.rs", here / "vesper_hud.rs"
    if not (panel_src.exists() and glue_src.exists()):
        done.append("skipped Vesper HUD editor: patches/ not found")
        return
    crate = root / "crates/horizon-client/src"
    editor = crate / first("crates/horizon-client/src/game/interface/hud_editor.rs", "crates/horizon-client/src/game/hud_editor.rs").split("src/", 1)[1]
    screens = crate / first("crates/horizon-client/src/game/interface/screens.rs", "crates/horizon-client/src/game/screens.rs").split("src/", 1)[1]
    game = crate / "game.rs"
    lib = crate / "client_lib.rs"
    if not all(p.exists() for p in (editor, screens, game, lib)):
        done.append("skipped Vesper HUD editor: a Horizon file moved")
        return
    texts = {p: p.read_text(encoding="utf-8") for p in (editor, screens, game, lib)}

    # the tail of draw_hud_editor (the style buttons) is replaced by the menu
    t = texts[editor]
    start = t.find("        let places = buttons((w, h));\n")
    end = t.find("    /// A press: a button, else the widget under the cursor")
    draw_new = (
        "        // Vesper: the HUD editor menu replaces the buttons.\n"
        "        let snap = self.vesper_snapshot();\n"
        "        let cursor = self.cursor.pixel();\n"
        "        if let Some(e) = self.pvp.editor.as_mut() {\n"
        "            e.vesper.draw(atlas, batch, cursor, &snap);\n"
        "        }\n"
        "        self.draw_screen_phase(batch, horizon_client::screen_draw::RenderPhase::Foreground);\n"
        "    }\n"
    )
    ok = 0 < start < end
    edits = []  # (file, old, new)
    if ok:
        texts[editor] = t[:start] + draw_new + t[end:]
        edits += [
            (editor, "    /// Opened from the PvP & HUD page: Done goes back there.\n    from_options: bool,\n}\n",
             "    /// Opened from the PvP & HUD page: Done goes back there.\n    from_options: bool,\n"
             "    /// Vesper's menu.\n    pub(super) vesper: horizon_client::vesper_hud_panel::PanelState,\n}\n"),
            (editor, "    pub(super) fn hud_editor_press(&mut self, right: bool) {\n        let cursor = self.cursor.input();\n        let size = self.gui_size();\n",
             "    pub(super) fn hud_editor_press(&mut self, right: bool) {\n        if self.vesper_press(right) {\n            return;\n        }\n"
             "        let cursor = self.cursor.input();\n        let size = self.gui_size();\n"),
            (editor, "            if right || !ui::hovered(cursor, x, y, BUTTON_W, BUTTON_H) {\n",
             "            if true || right || !ui::hovered(cursor, x, y, BUTTON_W, BUTTON_H) {\n"),
            (editor, "            e.drag = Some((id, cursor.0 - x, cursor.1 - y));\n",
             "            e.drag = Some((id, cursor.0 - x, cursor.1 - y));\n            e.vesper.select(id.index());\n"),
            (editor, "    pub(super) fn hud_editor_drag(&mut self) {\n",
             "    pub(super) fn hud_editor_drag(&mut self) {\n        if self.vesper_drag() {\n            return;\n        }\n"),
            (editor, "    pub(super) fn hud_editor_release(&mut self) {\n",
             "    pub(super) fn hud_editor_release(&mut self) {\n        self.vesper_release();\n"),
            (lib, "pub mod ui_theme;\n", "pub mod ui_theme;\npub mod vesper_hud_panel;\n"),
        ]
    # Older Horizon lists game's modules in game.rs; newer finds every file under game/ itself (build.rs).
    if "mod hud_editor;\n" in texts[game]:
        edits.append((game, "mod hud_editor;\n", "mod hud_editor;\nmod vesper_hud;\n"))
    # The pause menu: Horizon keeps the icon positions in a layout it builds once (screen_build.rs).
    t = texts[screens]
    tip = "        // SpriteIconButton.withTootip: the label as a tooltip.\n        if let Some(tip) = tooltip {\n"
    icon_btn = ("            let hover = ui::hovered(cursor, vx, vy, 20.0, 20.0);\n"
                "            ui::button(batch, atlas, vx, vy, 20.0, 20.0, &Text::empty(), true, hover);\n"
                "            horizon_client::vesper_hud_panel::draw_pause_icon(batch, atlas, vx, vy, hover);\n"
                "            if hover {\n                tooltip = Some(Text::literal(\"Vesper HUD editor\"));\n            }\n        }\n")
    click = ("            self.pause_focus = None;\n            self.audio.play_button_click();\n"
             "            self.open_hud_editor(false);\n            return Ok(());\n        }\n")
    if "        let icons = layout.icons;\n        let hit = layout\n" in t:
        fg = "        self.draw_screen_phase(batch, horizon_client::screen_draw::RenderPhase::Foreground);\n" + tip
        edits += [
            (screens, fg,
             "        // Vesper: the HUD editor button, after the icon row.\n        {\n"
             "            let (vx, vy) = (layout.icons[3].0 + 24.0, layout.icons[3].1);\n" + icon_btn + fg),
            (screens, "        let icons = layout.icons;\n        let hit = layout\n",
             "        let icons = layout.icons;\n"
             "        // Vesper: the HUD editor button, after the icon row.\n"
             "        if ui::hovered(cursor, icons[3].0 + 24.0, icons[3].1, 20.0, 20.0) {\n" + click +
             "        let hit = layout\n"),
        ]
    else:
        ok = False
    for f, old, _ in edits:
        if texts[f].count(old) != 1:
            done.append(f"Vesper HUD editor: no match in {f.name} for {old.strip()[:60]!r}")
            ok = False
    if not ok:
        done.append("skipped Vesper HUD editor: Horizon changed the HUD editor or pause menu code")
        return
    for f, old, new in edits:
        texts[f] = texts[f].replace(old, new, 1)
    for f, text in texts.items():
        f.write_text(text, encoding="utf-8")
    (crate / "vesper_hud_panel.rs").write_text(panel_src.read_text(encoding="utf-8"), encoding="utf-8")
    (editor.parent / "vesper_hud.rs").write_text(glue_src.read_text(encoding="utf-8"), encoding="utf-8")
    done.append("ok  Vesper HUD editor (menu, pause menu button)")


if VESPER_HUD_EDITOR:
    vesper_hud_editor()

print("\n".join(done))
if failures:
    print("\nFAILED:\n" + "\n".join(failures))
    sys.exit(1)
