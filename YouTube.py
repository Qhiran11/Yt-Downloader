import yt_dlp
import sys
import os

# 1. Perbaikan Path & SyntaxWarning (Gunakan raw string r'')
new_folder = r"\album 3"
path_audio = r"D:\Downloads\Music" + new_folder

if not os.path.exists(path_audio):
    os.makedirs(path_audio)
    print(f"Folder dibuat di: {path_audio}")
else:
    print(f"Folder{new_folder} sudah ada.")

arr_url = []

# 2. Konfigurasi Audio yang diperbarui
audio_opts = {
    'format': 'bestaudio/best',
    'outtmpl': path_audio + r'/%(title)s.%(ext)s', # Gunakan r'/' untuk amannya
    'noplaylist': True,
    
    # SOLUSI UTAMA: Menggunakan client android agar tidak 'fragment not found'
    'extractor_args': {
        'youtube': {
            'player_client': ['android'],
        }
    },
    
    'postprocessors': [{
        'key': 'FFmpegExtractAudio',
        'preferredcodec': 'mp3',
        'preferredquality': '192',
    }],
    
    # Tambahan agar lebih tangguh
    'retries': 10,
    'fragment_retries': 10,
}

def download_banyak(arr_url, opts):
    link_url = input("Masukkan link Yt : ")
    while True:
        if link_url.lower() == 'selesai':
            break
        if link_url.strip(): # Pastikan tidak memasukkan string kosong
            arr_url.append(link_url.strip())
        link_url = input("Masukkan link Yt (ketik 'selesai' untuk berhenti): ")

    # Inisialisasi YoutubeDL di dalam loop atau sekali saja
    with yt_dlp.YoutubeDL(opts) as ydl:
        for i, link in enumerate(arr_url):
            try:
                print(f"\n--- Mencoba mengunduh ke-{i+1}: {link} ---")
                ydl.download([link])
                print(f"Berhasil mengunduh URL ke-{i+1}")
            except Exception as e:
                print(f"Gagal di URL ke-{i+1}: {e}")
                
    print("\nSemua proses selesai!")

if __name__ == "__main__":
    print("Memulai proses unduh...") 
    download_banyak(arr_url, audio_opts)