# Website Muat Turun YouTube (yt-dlp)

## Keperluan
- Python 3.9+ (https://www.python.org/downloads/)
- ffmpeg (https://ffmpeg.org/download.html) — pastikan `ffmpeg` ada dalam PATH
- Internet

## Cara jalankan (komputer baharu)

1. Buka terminal (Command Prompt / PowerShell) di folder projek ini.
2. Pasang dependensi:
   ```
   pip install -r requirements.txt
   ```
3. Jalankan:
   ```
   python app.py
   ```
4. Di komputer yang sama, buka: http://127.0.0.1:5000

## Guna di device lain (rangkaian sama)
Server berjalan pada `0.0.0.0:5000`, jadi peranti lain dalam WiFi yang sama boleh buka:

1. Cari alamat IP komputer hos (contoh `ipconfig` di Windows, lihat `IPv4 Address`, contoh `192.168.1.20`).
2. Di browser peranti lain, buka: `http://192.168.1.20:5000`
3. Jika tidak boleh akses, benarkan `python.exe` melalui Windows Firewall untuk port 5000.

## Fungsi
- Semak maklumat video YouTube (tajuk, thumbnail, tempoh)
- Pilih format/kualiti (grid multi-column)
- Pilih bahagian video dengan timeline selector atau kotak teks masa mula/tamu
- Papar durasi bahagian yang dipilih
- Muat turun video penuh atau sebahagian sahaja
- Popup loading semasa memuat turun
- Fail disimpan di folder `downloads/`

## Nota
- Jika muat turun gagal/rosak, kemas kini yt-dlp: `pip install -U yt-dlp`
- Muat turun hanya kandungan yang anda ada hak/izin untuk muat turun.
