# Website Muat Turun YouTube (yt-dlp)

## Cara jalankan

1. Buka terminal di folder ini
2. Pasang dependensi:
   ```
   pip install -r requirements.txt
   ```
3. Pastikan **ffmpeg** dipasang dan ada di PATH (sudah ada di komputer anda).
4. Jalankan:
   ```
   python app.py
   ```
5. Buka http://127.0.0.1:5000 dalam browser.

## Fungsi
- Masukkan URL YouTube
- Lihat maklumat video (tajuk, imej, tempoh)
- Pilih format/kualiti
- Muat turun video penuh atau bahagian sahaja dari masa mula ke masa tamu (MM:SS atau HH:MM:SS)
- Fail muatan turun disimpan di folder `downloads/`

## Muat turun bahagian video
Isikan "Masa mula" dan "Masa tamu" untuk muat turun segmen video sahaja. Biarkan kosong untuk muat turun video penuh.
