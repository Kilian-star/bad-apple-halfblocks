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
import os, sys, platform, subprocess, base64, time, hashlib
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np, pygame

def get_cache_dir():
    d = os.path.join(os.path.expanduser("~"), ".cache", "bad-apple-halfblocks")
    os.makedirs(d, exist_ok=True)
    return d

def prepare_media(cache_dir, custom_vid=None):
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    if custom_vid and os.path.isfile(custom_vid):
        h = hashlib.md5(os.path.abspath(custom_vid).encode()).hexdigest()[:10]
        aud = os.path.join(cache_dir, f"custom_{h}.ogg")
        if not os.path.exists(aud):
            subprocess.run([ff, "-y", "-i", custom_vid, "-vn", "-c:a", "libvorbis", "-q:a", "4", aud], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return os.path.abspath(custom_vid), (aud if os.path.exists(aud) and os.path.getsize(aud) > 0 else None)

    vid = os.path.join(cache_dir, "bad_apple.mp4")
    aud = os.path.join(cache_dir, "bad_apple_audio.ogg")
    url = base64.b64decode("aHR0cHM6Ly93d3cueW91dHViZS5jb20vd2F0Y2g/dj1GdHV0TEE2M0NwOA==").decode()
    if not os.path.exists(vid):
        subprocess.run([sys.executable, "-m", "yt_dlp", "-f", "bestvideo[height<=480]", url, "-o", vid], check=True)
    if not os.path.exists(aud):
        subprocess.run([sys.executable, "-m", "yt_dlp", "--ffmpeg-location", ff, "-f", "bestaudio", "-x", "--audio-format", "vorbis", url, "-o", os.path.join(cache_dir, "bad_apple_audio.%(ext)s")], check=True)
    return vid, aud

def pick_video_file():
    for cmd in [
        ["zenity", "--file-selection", "--title=Video wählen", "--file-filter=*.mp4 *.mkv *.webm *.avi *.mov"],
        ["kdialog", "--getopenfilename", os.path.expanduser("~"), "*.mp4 *.mkv *.webm *.avi *.mov"],
        ["osascript", "-e", 'POSIX path of (choose file of type {"public.movie"})']
    ]:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    return None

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

def process_slice(args):
    gray_slice, sub_w, sub_h = args
    smooth = cv2.resize(gray_slice, (sub_w, sub_h), interpolation=cv2.INTER_AREA)
    return ((smooth.astype(np.uint16) * 7) // 255).astype(np.uint8)

CACHE_DIR = get_cache_dir()
VIDEO_PATH, AUDIO_PATH = prepare_media(CACHE_DIR, sys.argv[1] if len(sys.argv) > 1 else None)

cap = cv2.VideoCapture(VIDEO_PATH)
fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

pygame.init()
pygame.mixer.init()

RES_MODES = [("250", 250, 94), ("500", 500, 188), ("1000", 1000, 375), ("2000", 2000, 750), ("4000", 4000, 1500), ("8000", 8000, 3000)]
res_idx = 4
res_buttons = []
adv_btn_rect, load_btn_rect, color_btn_rect = pygame.Rect(0,0,0,0), pygame.Rect(0,0,0,0), pygame.Rect(0,0,0,0)
show_advanced, true_color = False, False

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
screen = pygame.display.set_mode((WIN_W, WIN_H), pygame.RESIZABLE)
pygame.display.set_caption("Bad Apple!! - 8-Core Unicode Half-Block Studio")

os_name, arch = get_os_name(), platform.machine()
has_audio = False
if AUDIO_PATH and os.path.exists(AUDIO_PATH):
    pygame.mixer.music.load(AUDIO_PATH)
    pygame.mixer.music.play()
    has_audio = True

clock = pygame.time.Clock()
cpu_pool = ThreadPoolExecutor(max_workers=8)
running, last_idx, last_cv_frame = True, -1, None
start_wall, pause_accum, pause_start = time.time(), 0.0, 0.0
fps_timer, frames_rendered, live_fps = time.time(), 0, 60.0
force_redraw, gpu_tex, orig_surf, active_cells = True, None, None, 0
def reload_video(new_path):
    global cap, fps, total_frames, last_idx, last_cv_frame, has_audio, start_wall, pause_accum, force_redraw
    vp, ap = prepare_media(CACHE_DIR, new_path)
    cap.release()
    cap = cv2.VideoCapture(vp)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    last_idx, last_cv_frame = -1, None
    pygame.mixer.music.stop()
    has_audio = False
    if ap and os.path.exists(ap):
        pygame.mixer.music.load(ap)
        pygame.mixer.music.play()
        has_audio = True
    start_wall, pause_accum, force_redraw = time.time(), 0.0, True

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.VIDEORESIZE and not fullscreen:
            WIN_W, WIN_H = max(800, event.w), max(500, event.h)
            screen = pygame.display.set_mode((WIN_W, WIN_H), pygame.RESIZABLE)
            force_redraw = True
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_f, pygame.K_F11):
                fullscreen = not fullscreen
                screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if fullscreen else pygame.display.set_mode((1440, 840), pygame.RESIZABLE)
                WIN_W, WIN_H = screen.get_size()
                force_redraw = True
            elif event.key == pygame.K_ESCAPE and fullscreen:
                fullscreen = False
                WIN_W, WIN_H = 1440, 840
                screen = pygame.display.set_mode((WIN_W, WIN_H), pygame.RESIZABLE)
                force_redraw = True
            elif event.key == pygame.K_SPACE:
                paused = not paused
                if paused:
                    pause_start = time.time()
                    if has_audio: pygame.mixer.music.pause()
                else:
                    pause_accum += time.time() - pause_start
                    if has_audio: pygame.mixer.music.unpause()
            elif event.key == pygame.K_c:
                true_color = False
                theme_idx = (theme_idx + 1) % len(THEMES)
                force_redraw = True
            elif event.key == pygame.K_r:
                true_color = not true_color
                force_redraw = True
            elif event.key == pygame.K_e:
                show_advanced = not show_advanced
            elif event.key == pygame.K_i:
                inverted = not inverted
                force_redraw = True
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6):
                res_idx = event.key - pygame.K_1
                force_redraw = True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for idx_b, rect_b in res_buttons:
                if rect_b.collidepoint(event.pos):
                    res_idx = idx_b
                    force_redraw = True
            if adv_btn_rect.collidepoint(event.pos):
                show_advanced = not show_advanced
            elif show_advanced and load_btn_rect.collidepoint(event.pos):
                chosen = pick_video_file()
                if chosen: reload_video(chosen)
            elif show_advanced and color_btn_rect.collidepoint(event.pos):
                true_color = not true_color
                force_redraw = True
    if not paused:
        if has_audio:
            pos_ms = pygame.mixer.music.get_pos()
            if pos_ms < 0: break
            cur_sec = pos_ms / 1000.0
        else:
            cur_sec = time.time() - start_wall - pause_accum
        target_idx = int(cur_sec * fps)
        if target_idx >= total_frames:
            if has_audio: break
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            last_idx, start_wall, pause_accum = -1, time.time(), 0.0
            target_idx = 0
    else:
        target_idx = max(0, last_idx)

    need_video = (target_idx > last_idx) or force_redraw
    if need_video:
        force_redraw = False
        while last_idx < target_idx:
            ret, frame = cap.read()
            last_idx += 1
            if ret: last_cv_frame = frame
            else: running = False; break

    if not running or last_cv_frame is None:
        break

    _, COLS, ROWS = RES_MODES[res_idx]
    SUB_W, SUB_H = COLS, ROWS * 2
    theme_name, fg_col, bg_col, accent_col = THEMES[theme_idx]
    if inverted: fg_col, bg_col = bg_col, fg_col

    pad = max(14, WIN_W // 80)
    header_h = max(28, WIN_H // 28)
    side_w = max(310, int(WIN_W * 0.26))
    avail_w = WIN_W - side_w - pad * 3
    avail_h = WIN_H - header_h - pad * 2
    view_h = avail_h if (avail_w / max(1, avail_h) > 4 / 3) else int(avail_w * (3 / 4))
    view_w = int(view_h * (4 / 3)) if (avail_w / max(1, avail_h) > 4 / 3) else avail_w
    view_x = pad + (avail_w - view_w) // 2
    view_y = header_h + pad // 2 + (avail_h - view_h) // 2
    side_x = WIN_W - side_w - pad
    orig_w, orig_h = side_w, int(side_w * 0.75)

    if need_video or gpu_tex is None:
        if true_color:
            rgb_small = cv2.cvtColor(cv2.resize(last_cv_frame, (SUB_W, SUB_H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            if inverted: rgb_small = 255 - rgb_small
            active_cells = int(np.count_nonzero(rgb_small.sum(axis=2) > 40)) // 2
            gpu_tex = pygame.surfarray.make_surface(cv2.resize(rgb_small, (view_w, view_h), interpolation=cv2.INTER_NEAREST).swapaxes(0, 1))
        else:
            gray = cv2.cvtColor(last_cv_frame, cv2.COLOR_BGR2GRAY)
            gh = gray.shape[0]
            slices = [(gray[(k*gh)//8:((k+1)*gh)//8, :], SUB_W, ((k+1)*SUB_H)//8 - (k*SUB_H)//8) for k in range(8) if ((k+1)*SUB_H)//8 > (k*SUB_H)//8]
            levels = np.vstack(list(cpu_pool.map(process_slice, slices)))
            active_cells = int(np.count_nonzero(levels > 0)) // 2
            fitted = cv2.resize(levels, (view_w, view_h), interpolation=cv2.INTER_NEAREST)
            hb_surf = pygame.Surface((view_w, view_h), depth=8)
            hb_surf.set_palette([tuple(int(bg_col[i] + (s / 7.0) * (fg_col[i] - bg_col[i])) for i in range(3)) for s in range(8)])
            pygame.surfarray.pixels2d(hb_surf)[:] = fitted.T
            gpu_tex = hb_surf
        orig_surf = pygame.surfarray.make_surface(cv2.resize(cv2.cvtColor(last_cv_frame, cv2.COLOR_BGR2RGB), (orig_w, orig_h)).swapaxes(0, 1))

    frames_rendered += 1
    now = time.time()
    if now - fps_timer >= 0.5:
        live_fps = frames_rendered / (now - fps_timer)
        frames_rendered, fps_timer = 0, now

    if globals().get("_lh") != WIN_H:
        globals()["_lh"] = WIN_H
        globals()["_tf"] = pygame.font.SysFont("monospace", max(14, WIN_H // 48), bold=True)
        globals()["_uf"] = pygame.font.SysFont("monospace", max(12, WIN_H // 58))
    title_font, ui_font = globals()["_tf"], globals()["_uf"]

    screen.fill((14, 16, 20))
    pygame.draw.rect(screen, (60, 65, 75), (view_x - 2, view_y - 2, view_w + 4, view_h + 4), 2)
    if gpu_tex: screen.blit(gpu_tex, (view_x, view_y))
    screen.blit(title_font.render(f"{COLS}x{ROWS} UNICODE HALF-BLOCKS ({SUB_W}x{SUB_H} Px){' [PAUSE]' if paused else ''}", True, accent_col), (view_x, pad // 2))
    screen.blit(title_font.render("ORIGINAL VIDEO", True, (200, 205, 215)), (side_x, pad // 2))
    pygame.draw.rect(screen, (60, 65, 75), (side_x - 2, view_y - 2, orig_w + 4, orig_h + 4), 2)
    screen.blit(orig_surf, (side_x, view_y))

    panel_y = view_y + orig_h + pad
    panel_h = max(120, (view_y + view_h) - panel_y)
    pygame.draw.rect(screen, (22, 25, 32), (side_x - 2, panel_y, orig_w + 4, panel_h))
    pygame.draw.rect(screen, (60, 65, 75), (side_x - 2, panel_y, orig_w + 4, panel_h), 2)

    stats = [
        ("--- METRIKEN & LOOK ---", accent_col),
        (f"Frame:   {target_idx}/{total_frames} ({(target_idx/max(1,total_frames))*100:.1f}%)", (235, 235, 240)),
        (f"Zeit:    {target_idx/fps:.1f}s / {total_frames/fps:.1f}s ({live_fps:.1f} FPS)", (235, 235, 240)),
        (f"Raster:  {COLS}x{ROWS} U+ ({SUB_W}x{SUB_H} Px)", (235, 235, 240)),
        (f"Modus:   {'Echtfarbe [R]' if true_color else theme_name}", (235, 235, 240)),
        ("--- SYSTEM & OS ---", accent_col),
        (f"OS:      {os_name[:22]} | {arch}", (235, 235, 240)),
        (f"CPU/RAM: 8-Core AA | {get_ram_mb()} MB", (235, 235, 240)),
        ("--- AUFLÖSUNG (1-6) ---", accent_col),
        ("", (0, 0, 0)),
        ("", (0, 0, 0)),
    ]

    line_step = max(17, (panel_h - 14) // 11)
    res_buttons.clear()
    for i, (text, col) in enumerate(stats):
        y_row = panel_y + 8 + i * line_step
        if i == 9:
            btn_w = (orig_w - 30) // len(RES_MODES)
            for b_i, (r_label, _, _) in enumerate(RES_MODES):
                bx = side_x + 10 + b_i * (btn_w + 2)
                rect = pygame.Rect(bx, y_row, btn_w, max(18, line_step - 2))
                res_buttons.append((b_i, rect))
                active_b = (b_i == res_idx)
                pygame.draw.rect(screen, accent_col if active_b else (35, 40, 50), rect, border_radius=4)
                b_txt = ui_font.render(r_label, True, (10, 15, 20) if active_b else (220, 225, 235))
                screen.blit(b_txt, (bx + (btn_w - b_txt.get_width()) // 2, y_row + 1))
        elif i == 10:
            adv_btn_rect = pygame.Rect(side_x + 10, y_row, 96, max(18, line_step - 2))
            pygame.draw.rect(screen, (45, 52, 65) if show_advanced else (28, 32, 40), adv_btn_rect, border_radius=4)
            screen.blit(ui_font.render("Erweitert ▾" if show_advanced else "Erweitert ▸", True, accent_col), (side_x + 15, y_row + 1))
            if show_advanced:
                load_btn_rect = pygame.Rect(side_x + 112, y_row, 92, max(18, line_step - 2))
                color_btn_rect = pygame.Rect(side_x + 208, y_row, orig_w - 218, max(18, line_step - 2))
                pygame.draw.rect(screen, (38, 44, 56), load_btn_rect, border_radius=4)
                pygame.draw.rect(screen, accent_col if true_color else (38, 44, 56), color_btn_rect, border_radius=4)
                screen.blit(ui_font.render("Video+Ton", True, (235, 240, 245)), (side_x + 118, y_row + 1))
                screen.blit(ui_font.render("Farbe: AN" if true_color else "Farbe: AUS", True, (10, 15, 20) if true_color else (235, 240, 245)), (side_x + 214, y_row + 1))
            else:
                screen.blit(ui_font.render("[C] Theme [F] Full", True, (150, 160, 175)), (side_x + 114, y_row + 1))
        elif text:
            screen.blit(ui_font.render(text, True, col), (side_x + 10, y_row))

    pygame.display.flip()
    clock.tick(60)

pygame.mixer.music.stop()
cap.release()
pygame.quit()
