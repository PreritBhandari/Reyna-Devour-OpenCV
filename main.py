import cv2
import mediapipe as mp
import numpy as np
import random
import time
import pygame

# -------------------------------
# 0) AUDIO SETUP (DEVOUR SFX)
# -------------------------------
# Smaller buffer = lower latency
pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=256)
pygame.mixer.init()

DEVOUR_SFX_PATH = "devour.mp3"
devour_sfx = None
try:
    devour_sfx = pygame.mixer.Sound(DEVOUR_SFX_PATH)
    devour_sfx.set_volume(0.9)  # 0.0 to 1.0
except Exception as e:
    print("[WARN] Could not load devour sound:", e)

prev_grabbing = False  # edge trigger


# -------------------------------
# 1) UTILITY / FX HELPERS
# -------------------------------
def overlay_transparent(background, overlay, x, y):
    if overlay is None:
        return background
    if overlay.shape[2] < 4:
        return background

    h, w = overlay.shape[:2]
    if y + h > background.shape[0] or x + w > background.shape[1] or x < 0 or y < 0:
        return background

    alpha = overlay[:, :, 3].astype(np.float32) / 255.0
    for c in range(0, 3):
        background[y:y+h, x:x+w, c] = (1.0 - alpha) * background[y:y+h, x:x+w, c] + alpha * overlay[:, :, c]
    return background


def draw_hand_devour(img, landmarks, heal_intensity=0.0):
    """Dark purple Reyna Devour gradient glow (0..1)."""
    if heal_intensity <= 0.001:
        return

    h, w, _ = img.shape
    full_hand_idx = [
        0, 1, 2, 3, 4, 3, 2, 5, 6, 7, 8, 7, 6,
        9, 10, 11, 12, 11, 10,
        13, 14, 15, 16, 15, 14,
        17, 18, 19, 20, 17, 0
    ]
    points = np.array([[int(landmarks.landmark[i].x * w), int(landmarks.landmark[i].y * h)]
                       for i in full_hand_idx], dtype=np.int32)

    outer = np.zeros_like(img)
    mid = np.zeros_like(img)
    inner = np.zeros_like(img)
    haze = np.zeros_like(img)

    cv2.polylines(outer, [points], True, (20, 0, 35), int(40 + 40 * heal_intensity))
    outer = cv2.GaussianBlur(outer, (0, 0), 25)

    cv2.polylines(mid, [points], True, (90, 0, 160), int(24 + 25 * heal_intensity))
    mid = cv2.GaussianBlur(mid, (0, 0), 15)

    cv2.polylines(inner, [points], True, (160, 0, 220), int(10 + 15 * heal_intensity))
    inner = cv2.GaussianBlur(inner, (0, 0), 8)

    cv2.fillPoly(haze, [points], (50, 0, 80))
    haze = cv2.GaussianBlur(haze, (0, 0), 30)

    cv2.addWeighted(outer, 0.60 * heal_intensity, img, 1.0, 0, img)
    cv2.addWeighted(mid,   0.70 * heal_intensity, img, 1.0, 0, img)
    cv2.addWeighted(inner, 0.80 * heal_intensity, img, 1.0, 0, img)
    cv2.addWeighted(haze,  0.25 * heal_intensity, img, 1.0, 0, img)


def draw_tendril(img, start, end, t, strength=1.0):
    sx, sy = start
    ex, ey = end

    mx, my = (sx + ex) * 0.5, (sy + ey) * 0.5
    wobble = 40 * strength
    cx = mx + np.sin(t * 6.0 + sy * 0.01) * wobble
    cy = my + np.cos(t * 6.0 + sx * 0.01) * wobble

    pts = []
    for i in range(0, 21):
        u = i / 20.0
        x = (1-u)*(1-u)*sx + 2*(1-u)*u*cx + u*u*ex
        y = (1-u)*(1-u)*sy + 2*(1-u)*u*cy + u*u*ey
        pts.append((int(x), int(y)))

    ribbon = np.zeros_like(img)
    thick = int(2 + 10 * strength)
    cv2.polylines(ribbon, [np.array(pts, dtype=np.int32)], False, (150, 0, 220), thick)
    ribbon = cv2.GaussianBlur(ribbon, (0, 0), sigmaX=10 + 10 * strength)
    cv2.addWeighted(ribbon, 0.7, img, 1.0, 0, img)


def draw_heal_pulse(img, center, t, intensity=1.0):
    if center is None or intensity <= 0.01:
        return

    cx, cy = center
    pulse = np.zeros_like(img)

    for k in range(2):
        r = int((np.sin(t * 6.0 + k * 1.7) * 0.5 + 0.5) * 80 + 30)
        thickness = int(2 + 6 * intensity)
        cv2.circle(pulse, (cx, cy), r, (120, 0, 200), thickness)

    pulse = cv2.GaussianBlur(pulse, (0, 0), sigmaX=8)
    cv2.addWeighted(pulse, 0.55 * intensity, img, 1.0, 0, img)


# -------------------------------
# 2) PARTICLE CLASS
# -------------------------------
class LiquidSoul:
    def __init__(self, x, y, mode="idle"):
        self.x, self.y = x + random.uniform(-10, 10), y + random.uniform(-10, 10)
        self.prev_x, self.prev_y = self.x, self.y
        self.life, self.mode = 1.0, mode
        self.decay = random.uniform(0.06, 0.12)

        self.color = random.choice([
            (160, 0, 220),
            (110, 0, 180),
            (70, 0, 120)
        ])
        self.thickness = random.randint(4, 14)

    def update(self, tx=0, ty=0):
        self.prev_x, self.prev_y = self.x, self.y
        if self.mode == "idle":
            self.y -= random.uniform(1.5, 5.0)
            self.x += np.sin(time.time() * 10 + self.y) * 2.0
        elif self.mode == "stream":
            self.x += (tx - self.x) * 0.50
            self.y += (ty - self.y) * 0.50
        self.life -= self.decay

    def draw(self, img):
        if self.life > 0.05:
            curr_t = max(1, int(self.life * self.thickness))
            cv2.line(img, (int(self.prev_x), int(self.prev_y)),
                     (int(self.x), int(self.y)), self.color, curr_t)


# -------------------------------
# 3) INITIALIZE
# -------------------------------
eye_img_raw = cv2.imread("eye.png", cv2.IMREAD_UNCHANGED)
if eye_img_raw is None:
    print("[WARN] eye.png not found (orb will not render). Put eye.png in same folder.")

mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils
hands = mp_hands.Hands(
    min_detection_confidence=0.7,
    min_tracking_confidence=0.7,
    max_num_hands=1
)

cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not cap.isOpened():
    raise RuntimeError("Camera not opened. Try changing index 0->1 or close apps using webcam.")

orb_pos = [300.0, 200.0]
particles = []

grabbing = False
orb_exists = True

healing_start_time = 0.0
HEAL_DURATION = 1.2

PINCH_THRESH = 60
GRAB_RANGE = 190
CONSUME_RANGE = 28

MAX_PARTICLES_IDLE = 250
MAX_PARTICLES_TOTAL = 900


# -------------------------------
# 4) MAIN LOOP
# -------------------------------
while cap.isOpened():
    success, img = cap.read()
    if not success or img is None:
        break

    img = cv2.flip(img, 1)
    h, w, _ = img.shape

    results = hands.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    now = time.time()

    is_healing = (now - healing_start_time) < HEAL_DURATION

    palm_center = None
    dist_to_orb = 9999.0

    if not orb_exists and not is_healing:
        orb_pos = [float(random.randint(100, max(101, w - 100))),
                   float(random.randint(100, max(101, h - 100)))]
        orb_exists = True
        particles = []

    if orb_exists and len(particles) < MAX_PARTICLES_IDLE:
        spawn = min(2, MAX_PARTICLES_IDLE - len(particles))
        for _ in range(spawn):
            particles.append(LiquidSoul(orb_pos[0] + 40, orb_pos[1] + 40, mode="idle"))

    if results.multi_hand_landmarks:
        for hand_lms in results.multi_hand_landmarks:
            palm_center = (int(hand_lms.landmark[9].x * w), int(hand_lms.landmark[9].y * h))

            tx, ty = int(hand_lms.landmark[4].x * w), int(hand_lms.landmark[4].y * h)
            ix, iy = int(hand_lms.landmark[8].x * w), int(hand_lms.landmark[8].y * h)
            pinch_dist = np.hypot(tx - ix, ty - iy)

            devour_intensity = 0.0

            if orb_exists:
                orb_center = (orb_pos[0] + 40, orb_pos[1] + 40)
                dist_to_orb = float(np.hypot(palm_center[0] - orb_center[0], palm_center[1] - orb_center[1]))

                # Start channel
                if pinch_dist < PINCH_THRESH and dist_to_orb < GRAB_RANGE:
                    grabbing = True

                # PLAY SOUND EXACTLY WHEN GRAB STARTS (edge trigger)
                if grabbing and not prev_grabbing:
                    if devour_sfx is not None:
                        try:
                            devour_sfx.stop()
                            devour_sfx.play()
                        except Exception as e:
                            print("[WARN] Could not play sound:", e)
                prev_grabbing = grabbing

                if grabbing:
                    devour_intensity = 1.0 - min(1.0, dist_to_orb / 160.0)

                    orb_pos[0] += (palm_center[0] - 40 - orb_pos[0]) * 0.32
                    orb_pos[1] += (palm_center[1] - 40 - orb_pos[1]) * 0.32

                    if len(particles) < MAX_PARTICLES_TOTAL:
                        spawn = min(18, MAX_PARTICLES_TOTAL - len(particles))
                        for _ in range(spawn):
                            particles.append(LiquidSoul(orb_pos[0] + 40, orb_pos[1] + 40, mode="stream"))

                    for k in range(2):
                        draw_tendril(
                            img,
                            (int(orb_pos[0] + 40), int(orb_pos[1] + 40)),
                            (palm_center[0], palm_center[1]),
                            now + k * 0.35,
                            strength=0.6 + 0.5 * devour_intensity
                        )

                    # Consume event (visual only now)
                    if dist_to_orb < CONSUME_RANGE:
                        orb_exists = False
                        grabbing = False
                        healing_start_time = time.time()
                        particles = []
                        prev_grabbing = False  

            # Glow
            if grabbing:
                draw_hand_devour(img, hand_lms, devour_intensity)
            elif is_healing:
                fade = 1.0 - min(1.0, (now - healing_start_time) / HEAL_DURATION)
                draw_hand_devour(img, hand_lms, 0.95 * fade)

            # Pulse rings
            if is_healing:
                fade = 1.0 - min(1.0, (now - healing_start_time) / HEAL_DURATION)
                draw_heal_pulse(img, palm_center, now, intensity=fade)

            # Skeleton colors
            if grabbing:
                line_color = (150, 0, 220)
                conn_color = (110, 0, 180)
            elif is_healing:
                fade = 1.0 - min(1.0, (now - healing_start_time) / HEAL_DURATION)
                dark = int(30 * fade)
                darker = int(10 * fade)
                line_color = (dark, 0, dark)
                conn_color = (darker, 0, darker)
            else:
                line_color = (255, 255, 255)
                conn_color = (255, 0, 255)

            custom_lines = mp_draw.DrawingSpec(color=line_color, thickness=2, circle_radius=2)
            custom_conns = mp_draw.DrawingSpec(color=conn_color, thickness=2)
            mp_draw.draw_landmarks(img, hand_lms, mp_hands.HAND_CONNECTIONS, custom_lines, custom_conns)

    # Update/draw particles
    for p in particles[:]:
        if palm_center is not None:
            p.update(palm_center[0], palm_center[1])
        else:
            p.update(p.x, p.y)

        if p.life <= 0:
            particles.remove(p)
        else:
            p.draw(img)

    # Orb draw
    if orb_exists and eye_img_raw is not None:
        dist_factor = dist_to_orb if grabbing else GRAB_RANGE
        dist_factor = max(20.0, min(float(GRAB_RANGE), float(dist_factor)))

        orb_scale = int(30 + 70 * (dist_factor / GRAB_RANGE))
        orb_scale = max(18, min(90, orb_scale))

        temp_eye = cv2.resize(eye_img_raw, (orb_scale, orb_scale), interpolation=cv2.INTER_AREA)
        img = overlay_transparent(img, temp_eye, int(orb_pos[0]), int(orb_pos[1]))

    cv2.imshow("Reyna Devour (Hand FX)", img)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
pygame.mixer.quit()
