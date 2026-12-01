#!/usr/bin/env python3
"""Render the Plissken tutorial videos from the host simulator (real firmware UI and audio).

    python tools/make_tutorial.py [intro|detailed|all]

Needs build/host/plissken_host.exe (python base/tools/build.py . --host), Pillow and imageio-ffmpeg.
Each tutorial is a list of scenes: a caption, then simulator actions. The simulator records the audio and a screenshot
every 100 ms; the frames are scaled, captioned and encoded to build/tutorials/*.mp4. The factory "Escape From
Firmware" song, rendered by the same engine, plays quietly under the whole video, except in scenes that play their own
music (Playback, Groovebox).
"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "build" / "host"
OUT = ROOT / "build" / "tutorials"
FPS = 20
W, H = 1280, 720
FRAME_MS = 100
BG = (12, 12, 16)
ACCENT = (255, 150, 20)
BED_VOLUME = 0.22
BATTERY_LEVELS = (("USB / full", 100), ("2 bars", 70), ("1 bar", 45), ("0 bars", 25))
C_MAJOR = ["w0", "w1", "w2", "w3", "w4", "w5", "w6", "w7"]
TRIAD = ["w0", "w2", "w4"]


class Tutorial:
    def __init__(self, name):
        self.name = name
        self.lines = []
        self.t = 0
        self.shots = []      # (ms, file)
        self.scenes = []     # (start ms, title, text, mute_bed, inset)

    def _shot(self):
        f = f"{self.name}_{len(self.shots):05d}.png"
        self.lines.append(f"shot {f}")
        self.shots.append((self.t, f))

    def _pad(self):
        if self.scenes:
            start, _, text, _, _ = self.scenes[-1]
            want = max(4000, 2200 + len(text) * 55)
            if self.t - start < want:
                self.wait(want - (self.t - start))

    def scene(self, title, text="", mute_bed=False, inset=None):
        self._pad()
        self.scenes.append((self.t, title, text, mute_bed, inset))
        self._shot()

    def end(self):
        self._pad()

    def wait(self, ms):
        while ms > 0:
            step = min(FRAME_MS, ms)
            self.lines.append(f"wait {step}")
            self.t += step
            ms -= step
            self._shot()

    def _act(self, line, ms):
        self.lines.append(line)
        self.t += ms
        self._shot()

    def tap(self, button, settle=300):
        self._act(f"tap {button}", 42)
        self.wait(settle)

    def press(self, button):
        self._act(f"press {button}", 2)

    def release(self, button, settle=300):
        self._act(f"release {button}", 2)
        self.wait(settle)

    def hold(self, button, ms):
        self.press(button)
        self.wait(ms)
        self.release(button)

    def combo(self, holder, action, settle=400):
        """Hold one button while doing something else, e.g. EDIT + SAVE."""
        self.press(holder)
        action()
        self.release(holder, settle)

    def turn(self, enc, n, gap=250, settle=150):
        for _ in range(abs(n)):
            self._act(f"turn {enc} {1 if n > 0 else -1} {gap}", gap)
            self.wait(settle)

    def master(self, value):
        self._act(f"master {value}", 40)
        self.wait(200)

    def note(self, key, ms=400):
        self._act(f"key {key} down 100", 2)
        self.wait(ms)
        self._act(f"key {key} up", 2)

    def notes(self, keys, ms=350, gap=60):
        for k in keys:
            self.note(k, ms)
            self.wait(gap)

    def chord(self, keys=TRIAD, ms=900):
        for k in keys:
            self._act(f"key {k} down 100", 2)
        self.wait(ms)
        for k in keys:
            self._act(f"key {k} up", 2)
        self.wait(200)

    def script(self):
        return "\n".join(["wait 7000", "wav %s.wav" % self.name, *self.lines, "wavstop", ""])


# ---------------------------------------------------------------------------------------------------------------
# Reusable demonstrations

def sequencer_basics(t, deep=False):
    t.scene("Sequencer: the editor", "Press SEQ. Five tracks: JUNO, PIANO, PRO-1, GUITAR and the LM-1 drums. One bar is shown at a time.")
    t.tap("SEQ")
    t.wait(1500)
    t.scene("Enter notes", "Piano keys play and insert a note at the cursor. ALGO moves the cursor along the steps.")
    for k in ("w0", "w2", "w4", "w2"):
        t.note(k, 300)
        t.turn("ALGO", 4)
    t.scene("Other tracks", "PRESET picks the track. SELECT sets the track's default sound for new notes.")
    t.turn("ALGO", -16, 60, 20)
    t.turn("PRESET", 1)
    for k in ("w4", "w5", "w4"):
        t.note(k, 300)
        t.turn("ALGO", 4)
    t.scene("Drums", "The fifth track is the LM-1 drum machine. SELECT chooses a sample, and each key inserts its own sample.")
    t.turn("ALGO", -16, 60, 20)
    t.turn("PRESET", 3)
    t.turn("SELECT", 1)
    for k in ("w0", "w2", "w1", "w2"):
        t.note(k, 250)
        t.turn("ALGO", 4)
    t.scene("Play it back", "PLAY starts and stops the working sequence while the cursor follows the music.", mute_bed=True)
    t.tap("PLAY")
    t.wait(4500)
    t.tap("PLAY")


def playback_basics(t, deep=False):
    t.scene("Playback: saved songs", "Press PLAY on the main screen. Three factory songs are preloaded: Escape From Firmware, Halloween and The FMog.", mute_bed=True)
    t.tap("PLAY")
    t.wait(1500)
    t.turn("PRESET", 1)
    t.wait(800)
    t.turn("PRESET", -1)
    t.scene("Play a song", "PRESET picks the song and PLAY starts it. Falling notes use each instrument's colour; PLAY again stops.", mute_bed=True)
    t.tap("PLAY")
    t.wait(11000 if deep else 8000)
    t.tap("PLAY")
    t.wait(500)


def groove_basics(t, deep=False):
    t.scene("Groovebox", "A short tap of EDIT starts the generated Action or Horror backing music. HOME or EDIT exits.", mute_bed=True)
    t.tap("EDIT")
    t.wait(5000)
    t.turn("PRESET", 1)
    t.wait(1200)
    t.scene("Groovebox controls", "PRESET: style. ALGO: energy. SELECT: live lead sound. Your piano keys still play over it.", mute_bed=True)
    t.turn("ALGO", 2)
    t.turn("SELECT", 1)
    t.chord(TRIAD, 1200)
    t.wait(1500)
    if deep:
        t.scene("More Groovebox controls", "K1 tempo, K2 swing, K3 transpose, SEL holds the variation, REC schedules a fill and FX queues a new variation.", mute_bed=True)
        t.turn("K1", 3)
        t.turn("K2", 2)
        t.turn("K3", 2)
        t.tap("SEL")
        t.wait(1500)
        t.tap("REC")
        t.wait(2500)
        t.scene("Mute the parts", "ENV, LFO and ARP mute the generated synth, bass and drums. GLO opens Groovebox help.", mute_bed=True)
        for b in ("ENV", "LFO", "ARP"):
            t.tap(b)
            t.wait(1000)
            t.tap(b)
        t.tap("GLO")
        t.wait(2500)
        t.tap("GLO")
    t.tap("HOME")
    t.wait(800)


def main_screen_scene(t):
    t.scene("Main screen: the bars", "The small bars beside each instrument name are activity meters. They fill as that instrument is played by songs, Groovebox or the sequencer.")
    t.wait(1200)
    t.scene("JC's face is the battery gauge", "JC dims as the battery drains: full brightness on USB or a full battery, then 70%, 45% and 25% for the last bars.",
            inset="battery")
    t.wait(1500)


def performance_scene(t, deep=False):
    t.scene("Performance Mode", "Hold EDIT for two seconds. Only the selected sound plays, and the screen shows peak CPU and XRUNs.")
    t.hold("EDIT", 2200)
    t.wait(800)
    t.chord(TRIAD, 900)
    t.scene("Locked while performing", "Turning SELECT, PRESET or ALGO flashes: instrument locked, exit P-Mode, Plissken.")
    t.turn("SELECT", 1)
    t.wait(2300)
    if deep:
        t.turn("PRESET", 1)
        t.wait(2300)
    t.scene("Leave Performance Mode", "Hold EDIT for two seconds again. Stopped playback does not resume.")
    t.hold("EDIT", 2200)
    t.wait(1000)


def loop_scene(t, deep=False):
    t.scene("Loop mode", "On the main screen tap REC. Play: the loop is 16 seconds long, and the counter replaces JC's face.")
    t.tap("REC")
    t.notes(["w0", "w2", "w4", "w2"], 450)
    t.wait(800)
    t.scene("Loop plays back", "Tap REC again to pause recording; the loop starts playing at once. Tap REC again to add more.")
    t.tap("REC")
    t.wait(4000)
    if deep:
        t.scene("Layers", "Each instrument gets its own layer (blue, green, pink, orange), up to four. Pick another instrument and record on top.")
        t.tap("REC")
        t.turn("SELECT", 1)
        t.notes(["w4", "w2", "w0"], 450)
        t.tap("REC")
        t.wait(3500)
        t.scene("Remove a layer", "EDIT + SEL asks to remove the selected instrument's layer. SEL confirms, HOME cancels.")
        t.combo("EDIT", lambda: t.tap("SEL"))
        t.wait(2500)
        t.tap("HOME")
        t.scene("Turn the loop into a song", "EDIT + SAVE converts the loop into a named user song that you can edit in the sequencer.")
        t.combo("EDIT", lambda: t.tap("SAVE"))
        t.wait(3000)
        t.tap("HOME")
        t.wait(600)
    t.scene("Stop and clear", "HOME stops the loop. EDIT + REC clears it. The loop lives in RAM and is lost on reboot.")
    t.tap("HOME")
    t.wait(1500)
    t.combo("EDIT", lambda: t.tap("REC"))
    t.wait(1000)


def variants_scene(t):
    t.scene("PRESET changes the variant", "On the main screen PRESET switches between sound variants within an instrument type. GUITAR has eight modes.")
    t.turn("SELECT", 3)
    for _ in range(3):
        t.turn("PRESET", 1)
        t.chord(TRIAD, 700)
    t.scene("More variants", "BASS cycles bass kits, CS-50/CS-80 cycles its patches, CHORD cycles chord voices. ALGO on PIANO swaps sample and synth.")
    t.turn("SELECT", 1)
    t.turn("PRESET", 1)
    t.chord(TRIAD, 700)
    t.turn("SELECT", 2)
    for _ in range(2):
        t.turn("PRESET", 1)
        t.chord(TRIAD, 700)
    t.turn("SELECT", -5)
    t.turn("ALGO", 1)
    t.chord(TRIAD, 800)


# ---------------------------------------------------------------------------------------------------------------

def intro():
    t = Tutorial("plissken_intro")
    t.scene("Plissken: quick start", "A seven-part instrument, sequencer and Groovebox for the FM-1. Everything here is the real firmware.")
    t.wait(1500)
    t.scene("Play", "Touch the keys to play the selected sound. OCT +/- shifts the pitch.")
    t.notes(C_MAJOR)
    t.scene("Choose an instrument", "Turn SELECT to step through JUNO, PIANO, PRO-1, GUITAR, BASS, LM-1 drums, CS-50/CS-80 and CHORD.")
    for _ in range(3):
        t.turn("SELECT", 1)
        t.chord(TRIAD, 700)
    t.turn("SELECT", -3)
    variants_scene(t)
    t.scene("Shape the sound", "K1 to K4 adjust the four controls shown beside the instrument list.")
    t.turn("K1", 2)
    t.turn("K2", 2)
    t.chord(TRIAD, 900)
    loop_scene(t)
    sequencer_basics(t)
    t.tap("HOME")
    t.wait(500)
    playback_basics(t)
    t.tap("HOME")
    t.wait(500)
    groove_basics(t)
    main_screen_scene(t)
    performance_scene(t)
    t.scene("That's the basics", "Press GLO on the main screen for help pages, and see the manual for everything else.")
    t.end()
    return t


def detailed():
    t = Tutorial("plissken_detailed")
    t.scene("Plissken: full walkthrough", "Seven instruments, a visual sequencer, saved-song Playback, a loop recorder, Groovebox and Performance Mode.")
    t.wait(2000)
    t.scene("1. The main screen", "Top: name, BPM and JC's face. Left: the instruments, with the selected one in cyan. Right: the four sound controls.")
    t.wait(1500)
    t.scene("2. Playing", "Touch keys to play the selected sound. Hold several for chords.")
    t.notes(C_MAJOR)
    t.chord(TRIAD, 1200)
    t.scene("3. Octave", "OCT+ and OCT- shift pitched sounds by octaves, up to two each way. Each sound remembers its own octave.")
    t.tap("OCT+")
    t.notes(TRIAD)
    t.tap("OCT-")
    t.tap("OCT-")
    t.notes(TRIAD)
    t.tap("OCT+")
    t.scene("4. Choosing instruments", "Turn SELECT. JUNO, PIANO and PRO-1 are synths and piano; GUITAR and BASS are sampled and modelled; LM-1 is drums.")
    for _ in range(7):
        t.turn("SELECT", 1)
        t.chord(TRIAD, 600)
    t.scene("LM-1 drums", "On the LM-1, each key plays one of 13 drum samples, and K1 to K4 set chorus, reverb, compression and bass boost.")
    t.turn("SELECT", -2)
    t.notes(["w0", "w1", "w2", "w3", "w2", "w1"], 150, 90)
    t.turn("K2", 2)
    t.turn("K4", 3)
    t.notes(["w0", "w1", "w2", "w3"], 150, 90)
    t.turn("SELECT", 2)
    t.scene("CHORD", "CHORD plays a whole chord per key. K1 sets the chord type, ALGO the 1 KEY or SPLIT layout, PRESET the voice.")
    t.turn("K1", 2)
    t.chord(["w0"], 900)
    t.turn("ALGO", 1)
    t.chord(["w0"], 900)
    t.turn("SELECT", -7)
    t.scene("5. Sound controls", "K1 to K4 are shown beside the list. 0 leaves the base sound; 1 to 3 are presets of increasing strength.")
    for k in ("K1", "K2", "K3", "K4"):
        t.turn(k, 2)
        t.chord(TRIAD, 700)
    variants_scene(t)
    t.scene("7. FX and SEL", "FX cycles the selected sound's effect setting, and SEL steps through the variants of guitar, bass, CS-80 and CHORD.")
    t.turn("SELECT", 3)
    t.tap("SEL")
    t.chord(TRIAD, 800)
    t.tap("SEL")
    t.chord(TRIAD, 800)
    t.turn("SELECT", -3)
    t.scene("8. Arpeggiator", "ARP turns the arpeggiator on: hold keys and it plays them in turn. Press ARP again to stop.")
    t.tap("ARP")
    t.chord(TRIAD, 2500)
    t.tap("ARP")
    t.scene("9. Tempo", "Hold EDIT and turn K1 to change the BPM from 70 to 140. SAVE keeps it across reboot.")
    t.combo("EDIT", lambda: t.turn("K1", 5, 150), 1200)
    t.scene("10. Help", "GLO opens the help pages. Turn any knob to change page, and press GLO to close.")
    t.tap("GLO")
    t.wait(1500)
    for _ in range(6):
        t.turn("SELECT", 1)
        t.wait(1200)
    t.tap("GLO")
    t.wait(800)
    loop_scene(t, deep=True)
    sequencer_basics(t)
    t.scene("Bar length", "MASTER sets the length of the selected note, from sixteenth notes up. Drum lengths follow the sample.")
    t.turn("ALGO", -16, 60, 20)
    t.turn("PRESET", -4, 100, 50)
    t.master(200)
    t.master(900)
    t.scene("Navigate bars", "The editor shows one bar at a time. Hold EDIT and turn ALGO to jump to another bar; songs grow up to 128 bars.")
    t.combo("EDIT", lambda: t.turn("ALGO", 1), 800)
    t.combo("EDIT", lambda: t.turn("ALGO", -1), 800)
    t.scene("Sound per note", "Each note remembers its own instrument. Hold EDIT and turn SELECT to change only the selected note.")
    t.combo("EDIT", lambda: t.turn("SELECT", 1), 1200)
    t.scene("Time signature", "SEL cycles the meter: 4/4, 8/4, 8/8, 16/16 and 5/4. The grid is sixteenth notes, so the tempo is unchanged.")
    t.tap("SEL")
    t.wait(1500)
    t.tap("SEL")
    t.tap("SEL")
    t.tap("SEL")
    t.tap("SEL")
    t.scene("Copy and paste bars", "EDIT + REC copies the current bar of the track; go to another bar and press EDIT + SEL to paste.")
    t.combo("EDIT", lambda: t.tap("REC"), 800)
    t.combo("EDIT", lambda: t.turn("ALGO", 1), 600)
    t.combo("EDIT", lambda: t.tap("SEL"), 1500)
    t.scene("Song tempo", "EDIT + K1 sets the working song's tempo, shown at the bottom right. SAVE stores it with the song.")
    t.combo("EDIT", lambda: t.turn("K1", 3, 150), 1500)
    t.scene("Save your song", "SAVE asks for a name: PRESET picks the letter, ALGO moves the cursor, SEL deletes. SAVE stores it; HOME cancels.")
    t.tap("SAVE")
    t.turn("PRESET", 3)
    t.turn("ALGO", 1)
    t.turn("PRESET", 5)
    t.wait(1500)
    t.tap("SAVE")
    t.wait(1500)
    t.scene("Clear and the editor help", "EDIT + HOME offers to clear the working song. GLO shows the larger-text help with every control.")
    t.tap("GLO")
    t.wait(1500)
    for _ in range(3):
        t.turn("SELECT", 1)
        t.wait(1200)
    t.tap("GLO")
    t.tap("HOME")
    t.wait(500)
    playback_basics(t, deep=True)
    t.scene("Your songs appear in the list", "Up to 16 saved songs sit below the three factory tracks. PRESET scrolls, PLAY starts, and the Playback screen shows peak CPU and XRUNs.", mute_bed=True)
    t.tap("PLAY")
    t.turn("PRESET", 3)
    t.wait(2000)
    t.scene("Delete a song", "REC asks to delete the selected song. REC again confirms; HOME or SEQ cancels. The factory songs come back after a delete.", mute_bed=True)
    t.tap("REC")
    t.wait(2500)
    t.tap("HOME")
    t.scene("Edit a song", "SEQ, EDIT or any piano key opens the selected song in the sequencer. The first key press is navigation only.", mute_bed=True)
    t.tap("SEQ")
    t.wait(2500)
    t.tap("HOME")
    t.tap("HOME")
    t.wait(500)
    groove_basics(t, deep=True)
    main_screen_scene(t)
    performance_scene(t, deep=True)
    t.scene("Thanks for watching", "Credits and licences are in the README. Keep playing, Plissken.")
    t.end()
    return t


# ---------------------------------------------------------------------------------------------------------------

def font(size, bold=False):
    for name in ("arialbd.ttf" if bold else "arial.ttf", "segoeuib.ttf" if bold else "segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def wrap(draw, text, fnt, width):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def dimmed(face, percent):
    return face.point(lambda v: v * percent // 100)


def compose(shot, title, text, inset, cache={}):
    key = (shot, title, text, inset)
    if key in cache:
        return cache[key]
    img = Image.new("RGB", (W, H), BG)
    frame = Image.open(HOST / shot).convert("RGB")
    img.paste(frame.resize((720, 720), Image.NEAREST), (30, 0))
    d = ImageDraw.Draw(img)
    x, width = 790, W - 790 - 40
    y = 110
    head = font(38, True)
    for line in wrap(d, title, head, width):
        d.text((x, y), line, font=head, fill=ACCENT)
        y += 48
    y += 24
    body = font(32)
    for line in wrap(d, text, body, width):
        d.text((x, y), line, font=body, fill=(235, 235, 235))
        y += 44
    if inset == "battery":
        face = frame.crop((100, 0, 140, 50)).resize((120, 150), Image.NEAREST)
        label = font(22)
        for i, (name, percent) in enumerate(BATTERY_LEVELS):
            px = x + i * 120
            img.paste(dimmed(face, percent), (px, H - 260))
            d.text((px, H - 100), name, font=label, fill=(200, 200, 205))
            d.text((px, H - 72), f"{percent}%", font=label, fill=ACCENT)
    d.text((x, H - 40), "PLISSKEN  |  FM-1 firmware", font=font(20), fill=(130, 130, 140))
    raw = img.tobytes()
    cache[key] = raw
    return raw


def run_host(script_name, text):
    script = HOST / script_name
    script.write_text(text)
    r = subprocess.run([str(HOST / "plissken_host.exe"), str(script), str(HOST)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"simulator failed:\n{r.stdout[-1500:]}")


def escape_bed():
    wav = HOST / "escape_bed.wav"
    if not wav.exists():
        run_host("escape_bed.txt", "wait 7000\nwav escape_bed.wav\ntap PLAY\ntap PLAY\nwait 200000\nwavstop\n")
    return wav


def render(t):
    OUT.mkdir(parents=True, exist_ok=True)
    run_host(f"{t.name}.txt", t.script())
    wav = HOST / f"{t.name}.wav"
    bed = escape_bed()
    mp4 = OUT / f"{t.name}.mp4"
    end_s = t.t / 1000
    gates = []
    for i, (start, _, _, mute, _) in enumerate(t.scenes):
        if mute:
            stop = t.scenes[i + 1][0] if i + 1 < len(t.scenes) else t.t
            gates.append(f"between(t,{start / 1000:.2f},{stop / 1000:.2f})")
    gate = "+".join(gates) or "0"
    graph = (f"[1:a]volume=10dB[a];[2:a]volume={BED_VOLUME},volume=enable='{gate}':volume=0[b];"
             "[a][b]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.9[m]")
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    p = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-i", str(wav), "-stream_loop", "-1", "-i", str(bed),
                          "-filter_complex", graph, "-map", "0:v", "-map", "[m]", "-c:v", "libx264",
                          "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                          "-t", f"{end_s:.2f}", str(mp4)], stdin=subprocess.PIPE)
    si = sc = 0
    for n in range(int(end_s * FPS)):
        ms = n * 1000 // FPS
        while si + 1 < len(t.shots) and t.shots[si + 1][0] <= ms:
            si += 1
        while sc + 1 < len(t.scenes) and t.scenes[sc + 1][0] <= ms:
            sc += 1
        _, title, text, _, inset = t.scenes[sc]
        p.stdin.write(compose(t.shots[si][1], title, text, inset))
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    print(f"{mp4}  {end_s:.0f} s")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name, build in (("intro", intro), ("detailed", detailed)):
        if which in (name, "all"):
            render(build())
