import os
import time
import threading
import json
import urllib.request
import tkinter as tk
from tkinter import filedialog, messagebox

try:
    import vlc
    HAS_VLC = True
except ImportError:
    HAS_VLC = False

try:
    import yt_dlp
    HAS_YTDLP = True
except ImportError:
    HAS_YTDLP = False

try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass

TEMP_DIR = os.path.join(os.environ.get('TEMP', 'C:\\'), 'KGe_Temp_Songs')
os.makedirs(TEMP_DIR, exist_ok=True)

SUPPORTED_EXTS = (".mp4", ".mp3", ".wav", ".flac", ".m4a", ".mkv", ".avi", ".mov")

class KaraokeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🎤 K哥點唱機 - 獨立執行緒點歌完美版")
        self.root.geometry("520x850") 
        self.root.configure(bg="#2c3e50")
        
        if not HAS_VLC:
            messagebox.showerror("錯誤", "偵測到尚未安裝 VLC 模組！")
        
        self.queue = []            
        self.played_history = []   
        self.is_playing = False
        self.stop_event = threading.Event()
        
        # 全域參數：強制使用 GDI 避開 Direct3D 錯誤
        self.vlc_args = [
            "--no-xlib",
            "--vout=gdi",              
            "--avcodec-hw=none",       
            "--no-video-title-show",   
            "--no-media-library",
            "--no-stats"
        ]
        self.vlc_instance = vlc.Instance(self.vlc_args) if HAS_VLC else None
        self.player = None           
        
        self.current_pitch = 0      
        self.current_speed = 1.0    
        self.current_song_path = ""
        self.current_song_name = ""
        
        self.setup_ui()
        self.setup_video_window()
        
        self.check_queue_loop()
        self.update_lyrics_loop()

    def setup_ui(self):
        title_lbl = tk.Label(self.root, text="🎤 K哥點唱控制台 (無誤多選版)", font=("Microsoft JhengHei", 16, "bold"), fg="#ecf0f1", bg="#2c3e50")
        title_lbl.pack(pady=4)
        
        # --- 1. 播放狀態 ---
        ctrl_frame = tk.Frame(self.root, bg="#34495e", bd=2, relief=tk.RIDGE)
        ctrl_frame.pack(fill=tk.X, padx=15, pady=2)
        
        self.status_lbl = tk.Label(ctrl_frame, text="🎵 當前播放：暫無歌曲", font=("Microsoft JhengHei", 11, "bold"), fg="#2ecc71", bg="#34495e", wraplength=460)
        self.status_lbl.pack(pady=4)
        
        btn_frame = tk.Frame(ctrl_frame, bg="#34495e")
        btn_frame.pack(pady=2)
        skip_btn = tk.Button(btn_frame, text="⏭️ 切歌跳過 / 自動下一首", font=("Microsoft JhengHei", 9, "bold"), bg="#e74c3c", fg="white", command=self.skip_song)
        skip_btn.pack(side=tk.LEFT, padx=4)
        kill_btn = tk.Button(btn_frame, text="🛑 強制重置", font=("Microsoft JhengHei", 9), bg="#7f8c8d", fg="white", command=self.kill_player)
        kill_btn.pack(side=tk.LEFT, padx=4)

        # --- 🎛️ 2. 升降調面板 ---
        pitch_frame = tk.Frame(self.root, bg="#2c3e50", bd=1, relief=tk.SOLID)
        pitch_frame.pack(fill=tk.X, padx=15, pady=2)
        
        pitch_title = tk.Label(pitch_frame, text="🎛️ 預設音高控制（請在「點歌播歌前」設定好）", font=("Microsoft JhengHei", 9, "bold"), fg="#e67e22", bg="#2c3e50")
        pitch_title.pack(anchor=tk.W, padx=5, pady=2)
        
        p_btn_frame = tk.Frame(pitch_frame, bg="#2c3e50")
        p_btn_frame.pack(fill=tk.X, pady=1)
        
        pitch_down_btn = tk.Button(p_btn_frame, text="降調 b", font=("Microsoft JhengHei", 9, "bold"), bg="#34495e", fg="#3498db", width=7, command=self.pitch_down)
        pitch_down_btn.pack(side=tk.LEFT, padx=4, expand=True)
        
        self.pitch_val_lbl = tk.Label(p_btn_frame, text="原調 ±0", font=("Microsoft JhengHei", 10, "bold"), fg="#ffffff", bg="#2c3e50", width=10)
        self.pitch_val_lbl.pack(side=tk.LEFT, padx=2)
        
        pitch_up_btn = tk.Button(p_btn_frame, text="升調 #", font=("Microsoft JhengHei", 9, "bold"), bg="#34495e", fg="#e74c3c", width=7, command=self.pitch_up)
        pitch_up_btn.pack(side=tk.LEFT, padx=4, expand=True)
        
        key_frame = tk.Frame(pitch_frame, bg="#2c3e50")
        key_frame.pack(fill=tk.X, pady=2)
        male_btn = tk.Button(key_frame, text="👨 男調 (+4)", font=("Microsoft JhengHei", 9), bg="#2980b9", fg="white", command=self.set_male_key)
        male_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=4)
        female_btn = tk.Button(key_frame, text="👩 女調 (-4)", font=("Microsoft JhengHei", 9), bg="#9b59b6", fg="white", command=self.set_female_key)
        female_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=4)

        # --- 🚀 3. 播放速度面板 ---
        speed_frame = tk.Frame(self.root, bg="#2c3e50", bd=1, relief=tk.SOLID)
        speed_frame.pack(fill=tk.X, padx=15, pady=2)
        
        speed_title = tk.Label(speed_frame, text="🚀 播放速度控制 (播放中可即時微調)", font=("Microsoft JhengHei", 9, "bold"), fg="#1abc9c", bg="#2c3e50")
        speed_title.pack(anchor=tk.W, padx=5, pady=2)
        
        s_btn_frame = tk.Frame(speed_frame, bg="#2c3e50")
        s_btn_frame.pack(fill=tk.X, pady=1)
        
        speed_down_btn = tk.Button(s_btn_frame, text="慢速 -", font=("Microsoft JhengHei", 9, "bold"), bg="#34495e", fg="#2ecc71", width=7, command=self.speed_down)
        speed_down_btn.pack(side=tk.LEFT, padx=4, expand=True)
        
        self.speed_val_lbl = tk.Label(s_btn_frame, text="速度 1.0x", font=("Microsoft JhengHei", 10, "bold"), fg="#ffffff", bg="#2c3e50", width=10)
        self.speed_val_lbl.pack(side=tk.LEFT, padx=2)
        
        speed_up_btn = tk.Button(s_btn_frame, text="快速 +", font=("Microsoft JhengHei", 9, "bold"), bg="#34495e", fg="#e67e22", width=7, command=self.speed_up)
        speed_up_btn.pack(side=tk.LEFT, padx=4, expand=True)

        # --- 4. 輸入區 ---
        input_frame = tk.Frame(self.root, bg="#2c3e50")
        input_frame.pack(fill=tk.X, padx=15, pady=2)
        
        file_btn_frame = tk.Frame(input_frame, bg="#2c3e50")
        file_btn_frame.pack(fill=tk.X, pady=2)
        
        # 🔥 修改點：觸發非阻塞執行緒開啟對話框，避免主執行緒卡死或漏歌
        local_btn = tk.Button(file_btn_frame, text="📁 選取本地影音檔(可多選)", font=("Microsoft JhengHei", 9, "bold"), bg="#3498db", fg="white", command=self.add_local_song_async)
        local_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        
        folder_btn = tk.Button(file_btn_frame, text="📂 匯入整夾歌曲", font=("Microsoft JhengHei", 9, "bold"), bg="#f39c12", fg="white", command=self.add_local_folder_async)
        folder_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        
        self.net_entry = tk.Entry(input_frame, font=("Helvetica", 10))
        self.net_entry.pack(fill=tk.X, pady=1)
        net_btn = tk.Button(input_frame, text="🔗 加入網路/YT點播序列", font=("Microsoft JhengHei", 9, "bold"), bg="#1abc9c", fg="white", command=self.add_network_song)
        net_btn.pack(fill=tk.X, pady=2)

        # --- 5. 歌單序列 ---
        q_frame = tk.Frame(self.root, bg="#34495e", bd=2, relief=tk.RIDGE)
        q_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=2)
        
        self.queue_box = tk.Listbox(q_frame, font=("Microsoft JhengHei", 10), bg="#2c3e50", fg="#ecf0f1", selectbackground="#e67e22")
        self.queue_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=2)

        # --- 6. 狀態面板 ---
        lrc_frame = tk.Frame(self.root, bg="#16a085", bd=2, relief=tk.GROOVE)
        lrc_frame.pack(fill=tk.X, padx=15, pady=4)
        self.lrc_now_lbl = tk.Label(lrc_frame, text="🎤 K哥點唱機 - 準備就緒", font=("Microsoft JhengHei", 11, "bold"), fg="#ffffff", bg="#16a085")
        self.lrc_now_lbl.pack(pady=1)

    def setup_video_window(self):
        self.video_win = tk.Toplevel(self.root)
        self.video_win.title("🎬 K哥 KTV 影片導唱大視窗")
        self.video_win.geometry("640x360+540+180")
        self.video_win.configure(bg="black")
        self.video_frame = tk.Frame(self.video_win, bg="black")
        self.video_frame.pack(fill=tk.BOTH, expand=True)
        self.video_win.protocol("WM_DELETE_WINDOW", lambda: self.video_win.withdraw())

    def update_audio_effects(self):
        if self.current_pitch == 0: self.pitch_val_lbl.config(text="原調 ±0", fg="#ffffff")
        elif self.current_pitch > 0: self.pitch_val_lbl.config(text=f"升調 #{self.current_pitch}", fg="#e74c3c")
        else: self.pitch_val_lbl.config(text=f"降調 b{abs(self.current_pitch)}", fg="#3498db")
        self.speed_val_lbl.config(text=f"速度 {self.current_speed:.1f}x")
        
        if self.player and self.is_playing:
            try: self.player.set_rate(self.current_speed)
            except Exception: pass

    def pitch_up(self):
        if self.current_pitch < 6: self.current_pitch += 1; self.update_audio_effects()
    def pitch_down(self):
        if self.current_pitch > -6: self.current_pitch -= 1; self.update_audio_effects()
    def speed_up(self):
        if self.current_speed < 2.0: self.current_speed += 0.1; self.update_audio_effects()
    def speed_down(self):
        if self.current_speed > 0.5: self.current_speed -= 0.1; self.update_audio_effects()
    def set_male_key(self): self.current_pitch = 4; self.update_audio_effects()
    def set_female_key(self): self.current_pitch = -4; self.update_audio_effects()

    def update_queue_ui(self):
        self.queue_box.delete(0, tk.END)
        all_songs = self.played_history + self.queue
        for idx, (name, path) in enumerate(all_songs):
            if self.is_playing and path == self.current_song_path and name == self.current_song_name:
                self.queue_box.insert(tk.END, f"▶️ [正播放] {name}")
                self.queue_box.itemconfig(idx, {'bg': '#f1c40f', 'fg': '#2c3e50'})
            else:
                self.queue_box.insert(tk.END, f"🎵 {name}")

    # 🔥 核心修正：將多選對話框丟入非同步線路處理，避開與主 UI 和 VLC 衝突
    def add_local_song_async(self):
        threading.Thread(target=self._add_local_song_worker, daemon=True).start()

    def _add_local_song_worker(self):
        file_paths = filedialog.askopenfilenames(
            title="請選擇影音檔案 (可按住 Ctrl 複選大量歌曲)",
            filetypes=[("影音檔案", "*.mp4 *.mp3 *.wav *.flac *.m4a *.mkv *.avi *.mov")]
        )
        if file_paths:
            for path in file_paths:
                if path and os.path.exists(path):
                    self.queue.append((os.path.basename(path), path))
            # 切回主執行緒更新 UI
            self.root.after(0, self.update_queue_ui)

    # 🔥 同理，資料夾點選也改為非同步執行緒
    def add_local_folder_async(self):
        threading.Thread(target=self._add_local_folder_worker, daemon=True).start()

    def _add_local_folder_worker(self):
        folder_path = filedialog.askdirectory(title="請選擇包含歌曲的資料夾")
        if folder_path and os.path.exists(folder_path):
            added_count = 0
            for entry in sorted(os.scandir(folder_path), key=lambda e: e.name):
                if entry.is_file() and entry.name.lower().endswith(SUPPORTED_EXTS):
                    self.queue.append((entry.name, entry.path))
                    added_count += 1
            if added_count > 0:
                self.root.after(0, self.update_queue_ui)
                self.root.after(0, lambda: messagebox.showinfo("成功", f"已成功掃描並匯入 {added_count} 首歌曲！"))

    def add_network_song(self):
        url = self.net_entry.get().strip()
        if url:
            if "youtube.com" in url or "youtu.be" in url:
                self.queue.append(("YT網路影音: 準備解碼...", url))
            else:
                self.queue.append(("網路音檔: " + url.split("/")[-1][:15], url))
            self.update_queue_ui(); self.net_entry.delete(0, tk.END)

    def skip_song(self): 
        self.stop_event.set()
        if self.player: 
            try: self.player.stop()
            except Exception: pass
        time.sleep(0.4) 

    def kill_player(self): 
        self.stop_event.set()
        if self.player: 
            try: self.player.stop()
            except Exception: pass
        self.played_history.clear()
        self.queue.clear()
        self.update_queue_ui()

    def check_queue_loop(self):
        if not self.is_playing and self.queue:
            name, path = self.queue.pop(0)
            self.current_song_name = name
            self.current_song_path = path
            self.played_history.append((name, path)) 
            self.root.after(0, self.update_queue_ui)
            
            self.stop_event.clear()
            self.is_playing = True 
            t = threading.Thread(target=self.play_worker, args=(name, path), daemon=True)
            t.start()
        self.root.after(1000, self.check_queue_loop)

    def play_worker(self, name, path):
        real_path = path
        display_name = name
        
        if path.startswith("http://") or path.startswith("https://"):
            self.root.after(0, lambda: self.status_lbl.config(text="⏳ 正在預載與緩衝網路影音..."))
            
            if ("youtube.com" in path or "youtu.be" in path) and HAS_YTDLP:
                try:
                    local_filename = f"yt_{int(time.time())}.mp4"
                    temp_path = os.path.join(TEMP_DIR, local_filename)
                    
                    ydl_opts = {
                        'format': 'b[ext=mp4][height<=480]/best[ext=mp4]', 
                        'outtmpl': temp_path, 
                        'quiet': True,
                        'nocheckcertificate': True,
                        'extract_flat': False
                    }
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info = ydl.extract_info(path, download=True)
                        display_name = info.get('title', 'YouTube 影音')[:20]
                    real_path = temp_path
                except Exception as e:
                    print(f"下載失敗: {e}")
                    self.is_playing = False
                    return
            else:
                try:
                    local_filename = f"net_{int(time.time())}.mp3"
                    temp_path = os.path.join(TEMP_DIR, local_filename)
                    req = urllib.request.Request(path, headers={'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req) as response, open(temp_path, 'wb') as out_file:
                        out_file.write(response.read())
                    real_path = temp_path
                except Exception:
                    self.is_playing = False
                    return

        self.current_song_name = display_name
        self.root.after(0, lambda: self.status_lbl.config(text=f"🎵 正在播放(MV模式)：\n【 {display_name} 】"))
        self.root.after(0, self.video_win.deiconify)

        media = None
        try:
            if self.player:
                try: self.player.stop()
                except Exception: pass
                self.player = None
                time.sleep(0.2)
                
            self.player = self.vlc_instance.media_player_new()
            media = self.vlc_instance.media_new(real_path)
            
            media.add_option(":audio-filter=scaletempo")
            if self.current_pitch != 0:
                media.add_option(f":scaletempo-pitch-shift={self.current_pitch}")
            
            self.player.set_media(media)
            
            try: self.player.set_hwnd(self.video_frame.winfo_id())
            except Exception: pass
            
            self.player.play()
            
            time.sleep(0.5)
            try: self.player.set_rate(self.current_speed)
            except Exception: pass

            while not self.stop_event.is_set():
                state = self.player.get_state()
                if state in [vlc.State.Ended, vlc.State.Error, vlc.State.Stopped]:
                    break
                time.sleep(0.2)
                    
        except Exception as e:
            print(f"VLC 運行狀態異常: {e}")
        finally:
            if self.player: 
                try:
                    self.player.stop()
                    self.player.set_media(None)
                except Exception: pass
                self.player = None  
            
            if media:
                try: media.release()
                except Exception: pass
            
            time.sleep(0.5) 
            
            if real_path != path and os.path.exists(real_path):
                try: os.remove(real_path)
                except Exception as e: print(f"暫存移除提示: {e}")
                
            self.is_playing = False
            self.root.after(0, self.update_queue_ui)
            self.root.after(0, lambda: self.status_lbl.config(text="🎵 當前播放：暫無歌曲"))

    def update_lyrics_loop(self):
        if self.is_playing:
            self.lrc_now_lbl.config(text=f"👉 速度: {self.current_speed:.1f}x | 音高: {self.current_pitch:+} 👈")
        else:
            self.lrc_now_lbl.config(text="🎤 K哥點唱機 - 準備就緒")
        self.root.after(500, self.update_lyrics_loop)

if __name__ == "__main__":
    root = tk.Tk()
    app = KaraokeApp(root)
    root.mainloop()