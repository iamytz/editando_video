import os
import subprocess
import yt_dlp
import imageio_ffmpeg

url = input("Digite o link do video: ")

pasta_video = r"F:\Projetos\editor_videos_ia\trabalho\video"
pasta_audio = r"F:\Projetos\editor_videos_ia\trabalho\audio"

os.makedirs(pasta_video, exist_ok=True)
os.makedirs(pasta_audio, exist_ok=True)

caminho_video = os.path.join(pasta_video, "video.mp4")
caminho_audio = os.path.join(pasta_audio, "audio.mp3")

if os.path.exists(caminho_video):
    os.remove(caminho_video)

# Pega o caminho do FFmpeg embutido
ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

opcoes = {
    "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
    "outtmpl": caminho_video,
    "merge_output_format": "mp4",
    "ffmpeg_location": ffmpeg_exe, # O yt-dlp também usa esse FFmpeg para juntar vídeo e áudio!
}

print("Baixando o vídeo...")
with yt_dlp.YoutubeDL(opcoes) as ydl:
    ydl.download([url])

print("Extraindo o áudio...")
comando = [
    ffmpeg_exe,
    "-i", caminho_video,
    "-vn",
    "-acodec", "libmp3lame",
    "-q:a", "2",
    "-y",
    caminho_audio
]
subprocess.run(comando, check=True)

print("Concluído com sucesso!")
