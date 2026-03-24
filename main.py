# main.py
import os
import json
import random
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import *
from config import ELEVENLABS_API_KEY, VOICE_ID
from elevenlabs.client import ElevenLabs
from gtts import gTTS

# --- Cấu hình ---
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)
MUSIC_PATH = "music/background_ms.mp3"
JSON_PATH = "data/products.json"
MALE_VOICE_ID = VOICE_ID # Dùng VOICE_ID từ config.py

client = ElevenLabs(api_key=ELEVENLABS_API_KEY)

def generate_voiceover(text, output_path):
    """Tạo giọng đọc từ văn bản"""
    if not text: return False
    try:
        audio = client.generate(
            text=text,
            voice=MALE_VOICE_ID,
            model="eleven_multilingual_v2",
            voice_settings={"stability": 0.4, "similarity_boost": 0.8}
        )
        with open(output_path, "wb") as f:
            for chunk in audio: f.write(chunk)
        return True
    except Exception as e:
        print(f"Lỗi ElevenLabs. Dùng gTTS thay thế...")
        try:
            gTTS(text=text, lang='vi').save(output_path)
            return True
        except: return False

def create_styled_clip(video_path=None, duration=5):
    """Tạo clip từ video. Nếu không có video, trả về nền tối."""
    if video_path and os.path.exists(video_path):
        try:
            clip = VideoFileClip(video_path).without_audio()
            # Resize/Crop về 9:16
            w, h = clip.size
            if w/h > 1080/1920:
                clip = clip.resize(height=1920).crop(x_center=clip.w/2, width=1080)
            else:
                clip = clip.resize(width=1080).crop(y_center=clip.h/2, height=1920)
            return clip.set_duration(duration)
        except:
            pass
    
    return ColorClip(size=(1080, 1920), color=(20, 20, 20)).set_duration(duration)

def create_overlay_text(text, fontsize=70, color='white', bgcolor=(0,0,0,0), pos=('center', 'center'), duration=5, stroke_width=7, stroke_fill="#630832"):
    """Tạo text overlay với font đẹp, chữ in hoa và viền vàng"""
    if not text: return None
    text = text.strip() # Chuyển thành chữ in hoa
    img = Image.new('RGBA', (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # Thử các font phổ biến trên Windows
    font_paths = [
        "C:\\Windows\\Fonts\\segoeuib.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
        "C:\\Windows\\Fonts\\tahoma.ttf"
    ]
    font = None
    for path in font_paths:
        if os.path.exists(path):
            font = ImageFont.truetype(path, fontsize)
            break
    if not font:
        font = ImageFont.load_default()

    # Xử lý xuống dòng
    words = text.split()
    lines = []
    curr = []
    for w in words:
        curr.append(w)
        bbox = draw.textbbox((0,0), " ".join(curr), font=font)
        if (bbox[2] - bbox[0]) > 900:
            curr.pop()
            lines.append(" ".join(curr))
            curr = [w]
    lines.append(" ".join(curr))
    
    # Vẽ chữ
    line_h = draw.textbbox((0,0), "Ag", font=font)[3] + 10
    total_h = line_h * len(lines)
    y_start = pos[1] if isinstance(pos[1], int) else (1920 - total_h) / 2
    
    # Nếu có background thì vẽ
    if bgcolor and bgcolor[3] > 0:
        pad = 5 # Padding dọc giảm xuống 5
        draw.rectangle([80, y_start - pad, 1000, y_start + total_h + pad], fill=bgcolor)
    
    for i, line in enumerate(lines):
        w = draw.textbbox((0,0), line, font=font)[2]
        # Vẽ chữ với viền (stroke)
        draw.text(((1080-w)/2, y_start + i*line_h), line, font=font, fill=color, 
                  stroke_width=stroke_width, stroke_fill=stroke_fill)
        
    return ImageClip(np.array(img)).set_duration(duration)

def process_item(row):
    ten = str(row.get('ten_san_pham') or "Untitled").strip()
    hook = str(row.get('hook') or "").strip()
    script = str(row.get('script') or "").strip() or hook
    status = str(row.get('status') or "").strip().lower()
    
    if status != 'active': return

    print(f"\n🚀 Đang xử lý: {ten} (Speed 1.40x)")
    voice_path = f"temp_{random.randint(100,999)}.mp3"
    
    try:
        # 1. Âm thanh + Tăng tốc 1.40x
        if not generate_voiceover(script, voice_path): return
        audio_voice = AudioFileClip(voice_path).fx(vfx.speedx, 1.35)
        total_duration = audio_voice.duration
        
        # 2. Đoạn Hook (4s)
        vid1 = str(row.get('video1') or "").strip()
        clip1 = create_styled_clip(vid1 if os.path.exists(vid1) else None, duration=4)
        txt_hook = create_overlay_text(hook, fontsize=95, color='white', bgcolor=(0,0,0,180), 
                                     stroke_width=0, pos=('center', 750), duration=4)
        clip1 = CompositeVideoClip([clip1, txt_hook] if txt_hook else [clip1])

        # 3. Đoạn Nội dung (Phụ đề đơn giản có nền đen)
        vid2 = str(row.get('video2') or "").strip()
        clip2 = create_styled_clip(vid2 if os.path.exists(vid2) else None, duration=total_duration)
        
        words = script.split()
        subs = []
        if words:
            # Tính toán chính xác thời gian dựa trên tổng duration sau khi tăng tốc
            duration_per_word = total_duration / len(words)
            current_start = 0
            
            # 4-5 từ mỗi dòng
            words_per_line = 5
            for i in range(0, len(words), words_per_line):
                line_words = words[i : i + words_per_line]
                line_text = " ".join(line_words)
                
                # Tính duration cho dòng này, đảm bảo không vượt quá tổng thời gian
                line_dur = len(line_words) * duration_per_word
                if current_start + line_dur > total_duration:
                    line_dur = total_duration - current_start
                
                if line_dur > 0:
                    s = create_overlay_text(line_text, fontsize=70, color='white', 
                                          bgcolor=(0,0,0,180), stroke_width=2,
                                          pos=('center', 1450), duration=line_dur)
                    if s:
                        subs.append(s.set_start(current_start))
                current_start += line_dur
        
        clip2 = CompositeVideoClip([clip2] + subs).set_audio(audio_voice)

        # 4. Xuất file
        final = concatenate_videoclips([clip1, clip2], method="compose")
        if os.path.exists(MUSIC_PATH):
            from moviepy.audio.fx.all import audio_loop
            bg = AudioFileClip(MUSIC_PATH).volumex(0.12)
            # Lặp lại nhạc nền nếu video dài hơn nhạc
            if bg.duration < final.duration:
                bg = audio_loop(bg, duration=final.duration)
            else:
                bg = bg.set_duration(final.duration)
            
            final.audio = CompositeAudioClip([final.audio, bg])

        filename = "".join(x for x in ten[:20] if x.isalnum() or x==' ').strip().replace(' ', '_') + ".mp4"
        final.write_videofile(str(OUTPUT_DIR / filename), fps=24, threads=4, codec="libx264")
        
        # Đóng các clip để giải phóng file
        final.close()
        audio_voice.close()
        if os.path.exists(MUSIC_PATH): bg.close()
        return True
        
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        return False
    finally:
        try:
            if os.path.exists(voice_path): 
                os.remove(voice_path)
        except Exception as e:
            print(f"⚠️ Cảnh báo: Không thể xóa file tạm {voice_path}: {e}")

if __name__ == "__main__":
    with open(JSON_PATH, encoding='utf-8') as f:
        data = json.load(f)
    
    for row in data:
        if row and row.get('status', '').lower() == 'active':
            if process_item(row):
                row['status'] = 'done'
                # Lưu lại file JSON sau mỗi lần thành công để tránh mất dấu
                with open(JSON_PATH, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=4)
                    
    print("\n✅ HOÀN TẤT! Kiểm tra folder output/")
