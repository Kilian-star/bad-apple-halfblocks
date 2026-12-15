# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = [
#   "opencv-python-headless",
#   "numpy",
#   "pygame-ce",
#   "yt-dlp",
#   "imageio-ffmpeg",
# ]
# ///
import os, sys, platform, subprocess, base64, time
import cv2, numpy as np, pygame
from pygame._sdl2.video import Window, Renderer, Texture

cv2.setNumThreads(8)
cv2.ocl.setUseOpenCL(True)

def get_cache_dir():
    if os.path.exists("bad_apple.mp4") and os.path.exists("bad_apple_audio.ogg"):
        return os.path.abspath(".")
    d = os.path.join(os.path.expanduser("~"), ".cache", "bad-apple-halfblocks")
    os.makedirs(d, exist_ok=True)
    return d

def ensure_media(cache_dir):
    vid = os.path.join(cache_dir, "bad_apple.mp4")
    aud = os.path.join(cache_dir, "bad_apple_audio.ogg")
    url = base64.b64decode("aHR0cHM6Ly93d3cueW91dHViZS5jb20vd2F0Y2g/dj1GdHV0TEE2M0NwOA==").decode()
    if not os.path.exists(vid):
        subprocess.run([sys.executable, "-m", "yt_dlp", "-f", "bestvideo[height<=480]", url, "-o", vid], check=True)
    if not os.path.exists(aud):
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([sys.executable, "-m", "yt_dlp", "--ffmpeg-location", ff, "-f", "bestaudio", "-x", "--audio-format", "vorbis", url, "-o", os.path.join(cache_dir, "bad_apple_audio.%(ext)s")], check=True)
    return vid, aud

def get_os_name():
    s = platform.system()
    if s == "Linux":
        try:
            with open("/etc/os-release") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        return line.split("=", 1)[1].strip().strip('"')
        except Exception:
            pass
    elif s == "Darwin":
        return f"macOS {platform.mac_ver()[0]}"
    elif s == "Windows":
        return f"Windows {platform.release()}"
    return f"{s} {platform.release()}"

def get_ram_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        return 0

VIDEO_PATH, AUDIO_PATH = ensure_media(get_cache_dir())
cap = cv2.VideoCapture(VIDEO_PATH)
fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

pygame.init()
pygame.mixer.init()

RES_MODES = [("250", 250, 94), ("500", 500, 188), ("1000", 1000, 375), ("2000", 2000, 750), ("4000", 4000, 1500), ("8000", 8000, 3000)]
res_idx = 4
res_buttons = []

THEMES = [
    ("Klassik S/W", (255, 255, 255), (10, 10, 14), (0, 255, 180)),
    ("Matrix Grün", (50, 255, 100), (5, 16, 8), (50, 255, 100)),
    ("Cyberpunk Cyan", (0, 235, 255), (8, 14, 24), (0, 235, 255)),
    ("Amber Terminal", (255, 185, 40), (20, 12, 4), (255, 185, 40)),
    ("Synthwave Pink", (255, 70, 210), (18, 6, 22), (255, 70, 210)),
]
theme_idx, inverted, paused = 0, False, False

WIN_W, WIN_H = 1440, 840
fullscreen = False
window = Window("Bad Apple!! - GPU Hardware Accelerated Half-Block Studio", size=(WIN_W, WIN_H), resizable=True)
renderer = Renderer(window, vsync=False)
screen = pygame.Surface((WIN_W, WIN_H))

os_name, arch = get_os_name(), platform.machine()
pygame.mixer.music.load(AUDIO_PATH)
pygame.mixer.music.play()

clock = pygame.time.Clock()
running, last_idx, last_cv_frame = True, -1, None
fps_timer, frames_rendered, live_fps = time.time(), 0, 60.0
force_redraw, gpu_tex, orig_surf, active_cells = True, None, None, 0
while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.WINDOWRESIZED and not fullscreen:
            WIN_W, WIN_H = max(800, event.x), max(500, event.y)
            screen = pygame.Surface((WIN_W, WIN_H))
            force_redraw = True
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_f, pygame.K_F11):
                fullscreen = not fullscreen
                window.set_fullscreen(fullscreen)
                if not fullscreen:
                    window.size = (1440, 840)
                WIN_W, WIN_H = window.size
                screen = pygame.Surface((WIN_W, WIN_H))
                force_redraw = True
            elif event.key == pygame.K_ESCAPE and fullscreen:
                fullscreen = False
                window.set_fullscreen(False)
                window.size = (1440, 840)
                WIN_W, WIN_H = window.size
                screen = pygame.Surface((WIN_W, WIN_H))
                force_redraw = True
            elif event.key == pygame.K_SPACE:
                paused = not paused
                pygame.mixer.music.pause() if paused else pygame.mixer.music.unpause()
            elif event.key == pygame.K_c:
                theme_idx = (theme_idx + 1) % len(THEMES)
                force_redraw = True
            elif event.key == pygame.K_i:
                inverted = not inverted
                force_redraw = True
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6):
                res_idx = event.key - pygame.K_1
                force_redraw = True
            elif event.key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
                res_idx = min(len(RES_MODES) - 1, res_idx + 1)
                force_redraw = True
            elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                res_idx = max(0, res_idx - 1)
                force_redraw = True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for idx_b, rect_b in res_buttons:
                if rect_b.collidepoint(event.pos):
                    res_idx = idx_b
                    force_redraw = True

    if not paused:
        pos_ms = pygame.mixer.music.get_pos()
        if pos_ms < 0:
            break
        target_idx = int((pos_ms / 1000.0) * fps)
        if target_idx >= total_frames:
            break
    else:
        target_idx = max(0, last_idx)

    need_video = (target_idx > last_idx) or force_redraw
    if need_video:
        force_redraw = False
        while last_idx < target_idx:
            ret, frame = cap.read()
            last_idx += 1
            if ret:
                last_cv_frame = frame
            else:
                running = False
                break

    if not running or last_cv_frame is None:
        break

    _, COLS, ROWS = RES_MODES[res_idx]
    SUB_W, SUB_H = COLS, ROWS * 2
    theme_name, fg_col, bg_col, accent_col = THEMES[theme_idx]
    if inverted:
        fg_col, bg_col = bg_col, fg_col

    pad = max(14, WIN_W // 80)
    header_h = max(28, WIN_H // 28)
    side_w = max(310, int(WIN_W * 0.26))
    avail_w = WIN_W - side_w - pad * 3
    avail_h = WIN_H - header_h - pad * 2

    if avail_w / max(1, avail_h) > 4 / 3:
        view_h = avail_h
        view_w = int(view_h * (4 / 3))
    else:
        view_w = avail_w
        view_h = int(view_w * (3 / 4))

    view_x = pad + (avail_w - view_w) // 2
    view_y = header_h + pad // 2 + (avail_h - view_h) // 2
    side_x = WIN_W - side_w - pad
    orig_w, orig_h = side_w, int(side_w * 0.75)

    if need_video or gpu_tex is None:
        gray = cv2.cvtColor(last_cv_frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (SUB_W, SUB_H), interpolation=cv2.INTER_NEAREST)
        _, binary = cv2.threshold(small, 127, 1, cv2.THRESH_BINARY)
        active_cells = int(cv2.countNonZero(binary)) // 2

        hb_surf = pygame.Surface((SUB_W, SUB_H), depth=8)
        hb_surf.set_palette([bg_col, fg_col])
        pygame.surfarray.pixels2d(hb_surf)[:] = binary.T
        gpu_tex = Texture.from_surface(renderer, hb_surf)

        cv_rgb = cv2.cvtColor(last_cv_frame, cv2.COLOR_BGR2RGB)
        cv_resized = cv2.resize(cv_rgb, (orig_w, orig_h))
        orig_surf = pygame.surfarray.make_surface(cv_resized.swapaxes(0, 1))

    frames_rendered += 1
    now = time.time()
    if now - fps_timer >= 0.5:
        live_fps = frames_rendered / (now - fps_timer)
        frames_rendered = 0
        fps_timer = now

    if globals().get("_lh") != WIN_H:
        globals()["_lh"] = WIN_H
        globals()["_tf"] = pygame.font.SysFont("monospace", max(14, WIN_H // 48), bold=True)
        globals()["_uf"] = pygame.font.SysFont("monospace", max(12, WIN_H // 58))
    title_font, ui_font = globals()["_tf"], globals()["_uf"]

    screen.fill((14, 16, 20))
    pygame.draw.rect(screen, (60, 65, 75), (view_x - 2, view_y - 2, view_w + 4, view_h + 4), 2)

    status_tag = " [PAUSE]" if paused else ""
    screen.blit(title_font.render(f"{COLS}x{ROWS} UNICODE HALF-BLOCKS ({SUB_W}x{SUB_H} Px){status_tag}", True, accent_col), (view_x, pad // 2))
    screen.blit(title_font.render("ORIGINAL VIDEO", True, (200, 205, 215)), (side_x, pad // 2))
    pygame.draw.rect(screen, (60, 65, 75), (side_x - 2, view_y - 2, orig_w + 4, orig_h + 4), 2)
    screen.blit(orig_surf, (side_x, view_y))

    panel_y = view_y + orig_h + pad
    panel_h = max(120, (view_y + view_h) - panel_y)
    pygame.draw.rect(screen, (22, 25, 32), (side_x - 2, panel_y, orig_w + 4, panel_h))
    pygame.draw.rect(screen, (60, 65, 75), (side_x - 2, panel_y, orig_w + 4, panel_h), 2)

    progress_pct = (target_idx / max(1, total_frames)) * 100
    stats = [
        ("--- METRIKEN & LOOK ---", accent_col),
        (f"Frame:   {target_idx}/{total_frames} ({progress_pct:.1f}%)", (235, 235, 240)),
        (f"Zeit:    {target_idx/fps:.1f}s / {total_frames/fps:.1f}s ({live_fps:.1f} FPS)", (235, 235, 240)),
        (f"Raster:  {COLS}x{ROWS} U+ ({SUB_W}x{SUB_H} Px)", (235, 235, 240)),
        (f"Aktive:  {active_cells:,} / {COLS*ROWS:,} Blocks", (235, 235, 240)),
        (f"Theme:   {theme_name} {'(Inv)' if inverted else ''}", (235, 235, 240)),
        ("--- SYSTEM & GPU ---", accent_col),
        (f"OS:      {os_name[:22]} | {arch}", (235, 235, 240)),
        (f"Hybrid:  8-Core AVX2 + GPU", (235, 235, 240)),
        (f"RAM:     {get_ram_mb()} MB", (235, 235, 240)),
        ("--- AUFLÖSUNG (Klick / 1-6) ---", accent_col),
        ("", (0, 0, 0)),
        ("[C] Farbe  [I] Invert  [F] Vollbild", (180, 190, 205)),
        ("[Space] Pause   [+/-] Auflösung", (180, 190, 205)),
    ]

    line_step = max(16, (panel_h - 16) // len(stats))
    res_buttons.clear()
    for i, (text, col) in enumerate(stats):
        y_row = panel_y + 8 + i * line_step
        if i == 11 and y_row + 20 < panel_y + panel_h:
            btn_w = (orig_w - 30) // len(RES_MODES)
            for b_i, (r_label, _, _) in enumerate(RES_MODES):
                bx = side_x + 10 + b_i * (btn_w + 2)
                rect = pygame.Rect(bx, y_row, btn_w, max(18, line_step - 2))
                res_buttons.append((b_i, rect))
                active_b = (b_i == res_idx)
                pygame.draw.rect(screen, accent_col if active_b else (35, 40, 50), rect, border_radius=4)
                b_txt = ui_font.render(r_label, True, (10, 15, 20) if active_b else (220, 225, 235))
                screen.blit(b_txt, (bx + (btn_w - b_txt.get_width()) // 2, y_row + 1))
        elif text and y_row < panel_y + panel_h - 12:
            screen.blit(ui_font.render(text, True, col), (side_x + 10, y_row))

    if need_video or globals().get("_ui_tex") is None:
        globals()["_ui_tex"] = Texture.from_surface(renderer, screen)
    renderer.clear()
    globals()["_ui_tex"].draw(dstrect=(0, 0, WIN_W, WIN_H))
    if gpu_tex:
        gpu_tex.draw(dstrect=(view_x, view_y, view_w, view_h))
    renderer.present()
    clock.tick(60)

pygame.mixer.music.stop()
cap.release()
pygame.quit()
