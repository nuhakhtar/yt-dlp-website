# Website Muat Turun YouTube (yt-dlp)

Flask + yt-dlp + ffmpeg. Boleh jalan secara local atau deploy percuma ke Render.

## Keperluan (local)
- Python 3.9+
- ffmpeg (dalam PATH)
- Internet

## Jalankan secara local
```
pip install -r requirements.txt
python app.py
```
Buka http://127.0.0.1:5000

Server guna `waitress` bila ada, dan mengikut env `PORT` (default 5000).

## Deploy ke Render (percuma)

### Cara A — Blueprint (disyorkan)
1. Push folder ini ke repositori GitHub anda.
2. Di Render: **New + → Blueprint**, pilih repo.
3. Render akan baca `render.yaml` — klik Apply.
4. Selesai: Render bagi URL `https://<nama>.onrender.com`.

### Cara B — Manual
1. Push folder ini ke GitHub.
2. Render: **New + → Web Service** → sambung repo.
3. Tetapan:
   - Runtime: Python
   - Build Command: `bash build.sh`
   - Start Command: `python app.py`
   - Instance Type: Free
4. Tambah env var (optional) seperti dalam `render.yaml`.
5. Deploy.

`build.sh` akan pasang dependensi dan muat turun binary ffmpeg statik ke `.bin/` (app akan tambah `.bin` ke PATH secara automatik).

### Had versi percuma Render
- Service **tidur** selepas 15 min tiada trafik; permintaan pertama akan lambat (~30-60 saat)
- Disk **ephemeral**: fail dalam `/tmp` hilang bila service restart/redeploy
- Fail lama dihapus automatik (`FILE_TTL_SECONDS`, default 1 jam)

## Environment variables
| Var | Default | Maksud |
|---|---|---|
| `PORT` | 5000 | Port server |
| `DOWNLOAD_DIR` | `/tmp/yt-dlp-downloads` di Render; `downloads/` di local | Folder simpan fail |
| `MAX_DURATION_SECONDS` | 3600 | Had tempoh video (saat) |
| `FILE_TTL_SECONDS` | 3600 | Fail lama dihapus selepas (saat) |
| `DOWNLOAD_LIMIT_PER_HOUR` | 10 | Had muat turun setiap IP/jam |
| `INFO_LIMIT_PER_HOUR` | 60 | Had semakan info setiap IP/jam |
| `MAX_CONCURRENT_DOWNLOADS` | 2 | Had muat turun serentak |

## Fungsi
- Semak maklumat video (tajuk, thumbnail, tempoh)
- Pilih format (grid multi-column)
- Pilih bahagian video: timeline selector + kotak teks masa mula/tamu
- Papar durasi bahagian dipilih
- Popup loading semasa memuat turun
- Link muat turun muncul di card format yang dipilih
- `/health` untuk health check

## Nota
- Kemas kini yt-dlp jika muat turun rosak: `pip install -U yt-dlp`
- Muat turun hanya kandungan yang anda ada hak/izin. Baca ToS YouTube.
